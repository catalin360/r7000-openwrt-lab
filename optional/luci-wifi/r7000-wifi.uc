// rpcd backend of the R7000 Wi-Fi page. It edits the settings files of the
// r7000-ro4 loader. It never talks to netifd and changes nothing on the running
// radios: saved settings are used at the next start of the router.
'use strict';

import { open, readfile, rename, unlink, access, mkdir, popen } from 'fs';

const BUNDLE = '/opt/r7000/ro4';
const LOADER = '/usr/lib/broadcom-wl/r7000-ro4';
const RUNTIME = '/tmp/radio';
const RAMTEST = '/tmp/qbundle';
const RESTORED = '/tmp/r7000-wifi.restored';
const LEASES = '/tmp/dhcp.leases';
const FILES = [ 'ssid', 'psk', 'ssid24', 'psk24', 'dual', 'no5', 'channel24', 'channel5', 'width24', 'width5', 'power24', 'power5', 'tid24', 'tid5', 'separate' ];

function exists(name) {
	return access(`${BUNDLE}/${name}`, 'f') == true;
}

function get(name) {
	return readfile(`${BUNDLE}/${name}`);
}

// Private file, replaced in one step.
function put(path, value) {
	let f = open(`${path}.new`, 'w', 0600);
	if (!f)
		return false;
	let done = (value == '') || f.write(value) == length(value);
	f.close();
	return done && rename(`${path}.new`, path) == true;
}

function remove(path) {
	return access(path, 'f') != true || unlink(path) == true;
}

function run(cmd) {
	let p = popen(cmd, 'r');
	if (!p)
		return '';
	let out = p.read('all');
	p.close();
	return out ?? '';
}

function wl(iface, args) {
	return run(`cd ${RUNTIME} 2>/dev/null && LD_LIBRARY_PATH=${RUNTIME}/userspace/uclibc-compat:${RUNTIME}/vendor/libshared:${RUNTIME}/vendor/libnvram /lib/ld-musl-arm.so.1 userspace/uclibc-compat/wl -i ${iface} ${args} 2>/dev/null`);
}

function leases() {
	let hosts = {};
	for (let line in split(readfile(LEASES) ?? '', '\n')) {
		let f = split(line, ' ');
		if (length(f) >= 4)
			hosts[uc(f[1])] = { ip: f[2], name: f[3] == '*' ? '' : f[3] };
	}
	return hosts;
}

function radio(iface, ready, hosts) {
	let r = { up: false, channel: '', clients: [] };
	if (!ready || access(`${RUNTIME}/${iface}.owned`, 'f') != true)
		return r;
	r.up = trim(wl(iface, 'bss')) == 'up';
	r.channel = split(trim(wl(iface, 'chanspec')), ' ')[0] ?? '';
	for (let line in split(wl(iface, 'assoclist'), '\n')) {
		let m = match(line, /^assoclist +([0-9A-Fa-f:]{17})/);
		if (!m)
			continue;
		let mac = uc(m[1]);
		push(r.clients, {
			mac,
			name: hosts[mac]?.name ?? '',
			ip: hosts[mac]?.ip ?? '',
			signal: trim(wl(iface, `rssi ${mac}`))
		});
	}
	return r;
}

// Why saving is not possible now, or '' when it is.
function locked() {
	if (index(readfile(LOADER) ?? '', 'check_trial') < 0)
		return 'loader';
	if (access(RAMTEST, 'f') == true)
		return 'ramtest';
	if (exists('starting'))
		return 'failed';
	if (!exists('enabled'))
		return 'disabled';
	return '';
}

// Returns "" or the name of the wrong field. The s flag matters: without it
// ucode lets ^ and $ match at line breaks, so "a\nb" would pass.
function invalid(a) {
    if (a.version != 2 || type(a.syncBands) != 'bool')
        return 'reload';
    if (!a.on24 && !a.on5)
        return 'both';
    if (!a.syncBands) {
        if (type(a.ssid24) != 'string' || !match(a.ssid24, /^[!-~]([ -~]{0,30}[!-~])?$/s) || substr(a.ssid24, 0, 1) == '-')
            return 'ssid24';
        if (type(a.key24) != 'string' || (a.key24 != '' && !match(a.key24, /^[ -~]{8,63}$/s)))
            return 'key24';
    }
    if ((a.width24 != 20 && a.width24 != 40) || (a.width5 != 20 && a.width5 != 40 && a.width5 != 80))
        return 'width';
    if (type(a.power24) != 'int' || type(a.power5) != 'int' || a.power24 < 5 || a.power24 > 10 || a.power5 < 5 || a.power5 > 10)
        return 'power';
    if (type(a.tid24) != 'bool' || type(a.tid5) != 'bool')
        return 'radio';
	if (type(a.ssid) != 'string' || !match(a.ssid, /^[!-~]([ -~]{0,30}[!-~])?$/s) || substr(a.ssid, 0, 1) == '-')
		return 'ssid';
	if (type(a.key) != 'string' || (a.key != '' && !match(a.key, /^[ -~]{8,63}$/s)))
		return 'key';
	if (type(a.on24) != 'bool' || type(a.on5) != 'bool')
		return 'radio';
	if (type(a.channel24) != 'int' || a.channel24 < 1 || a.channel24 > 13)
		return 'channel24';
	if (!(a.channel5 in [ 36, 40, 44, 48 ]))
		return 'channel5';
	return '';
}

const methods = {
	status: {
		call: function() {
			let ready = access(`${RUNTIME}/ready`, 'f') == true;
			let hosts = leases();
			return {
				locked: locked(),
				pending: exists('trial'),
				restored: access(RESTORED, 'f') == true,
				ready,
				ssid24: get('ssid24') ?? '',
                width24: int(get('width24') ?? '20'), width5: int(get('width5') ?? '80'),
                power24: int(get('power24') ?? '10'), power5: int(get('power5') ?? '10'),
                tid24: get('tid24') == '1', tid5: get('tid5') != '0',
                ssid: get('ssid') ?? '',
				same: !exists('separate') && get('ssid') == get('ssid24') && get('psk') == get('psk24'),
				on24: exists('dual'),
				on5: !exists('no5'),
				channel24: int(get('channel24') ?? '6'),
				channel5: int(get('channel5') ?? '36'),
				radio24: radio('eth3', ready, hosts),
				radio5: radio('eth4', ready, hosts)
			};
		}
	},

	get_key: {
        args: { band24: false },
        call: function(request) {
            return { key: get(request.args.band24 ? 'psk24' : 'psk') ?? '' };
		}
	},

	save: {
		args: { version: 0, syncBands: true, ssid24: '', key24: '', width24: 20, width5: 80,
            power24: 10, power5: 10, tid24: false, tid5: true, ssid: '', key: '', on24: true, on5: true, channel24: 6, channel5: 36 },
		call: function(request) {
			let a = request.args;
			let why = locked();
			if (why != '')
				return { error: why };
			why = invalid(a);
			if (why != '')
				return { error: why };
			let key = a.key == '' ? get('psk') : a.key;
            let name24 = a.syncBands ? a.ssid : a.ssid24;
            let key24 = a.syncBands ? key : (a.key24 == '' ? get('psk24') : a.key24);
            if (!key || length(key) < 8 || length(key) > 63) return { error: 'key' };
            if (!key24 || length(key24) < 8 || length(key24) > 63) return { error: 'key24' };
            if (name24 == a.ssid && key != key24) return { error: 'conflict' };

            // Keep the last settings that worked, not ones saved but never tried.
			if (!exists('trial')) {
				mkdir(`${BUNDLE}/prev`, 0700);
				for (let name in FILES) {
					let path = `${BUNDLE}/prev/${name}`;
					if (exists(name) ? !put(path, get(name)) : !remove(path))
						return { error: 'write' };
				}
			}
			if (!put(`${BUNDLE}/trial`, 'started'))
				return { error: 'write' };

			run('sync');
			let ok = put(`${BUNDLE}/ssid`, a.ssid) && put(`${BUNDLE}/ssid24`, name24) &&
				put(`${BUNDLE}/psk`, key) && put(`${BUNDLE}/psk24`, key24) &&
				(a.syncBands ? remove(BUNDLE+'/separate') : put(BUNDLE+'/separate', '')) &&
                put(BUNDLE+'/width24', ''+a.width24) && put(BUNDLE+'/width5', ''+a.width5) &&
                put(BUNDLE+'/power24', ''+a.power24) && put(BUNDLE+'/power5', ''+a.power5) &&
                put(BUNDLE+'/tid24', a.tid24 ? '1' : '0') && put(BUNDLE+'/tid5', a.tid5 ? '1' : '0') &&
                put(`${BUNDLE}/channel24`, `${a.channel24}`) && put(`${BUNDLE}/channel5`, `${a.channel5}`) &&
				(a.on24 ? put(`${BUNDLE}/dual`, '') : remove(`${BUNDLE}/dual`)) &&
				(a.on5 ? remove(`${BUNDLE}/no5`) : put(`${BUNDLE}/no5`, ''));
			run('sync');
			if (ok) ok = put(BUNDLE+'/trial', 'new');
            run('sync');
            return ok ? { ok: true } : { error: 'write' };
		}
	},

	restart: {
		call: function() {
			if (locked() != '') return { error: locked() };
            if (get('trial') != 'new')
                return { error: 'nothing' };
			// Answer first, then restart.
			system('(sleep 2; reboot) >/dev/null 2>&1 </dev/null &');
			return { ok: true };
		}
	}
};

return { 'r7000.wifi': methods };
