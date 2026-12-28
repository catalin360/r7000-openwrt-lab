// Runs the rpcd backend in Node with stand-ins for the ucode functions it uses,
// on a temporary folder. Usage: node test_backend.mjs
// Syntax was checked separately with the router's own `ucode -c`.
import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path';
const here = import.meta.dirname, t = fs.mkdtempSync(path.join(os.tmpdir(), 'wifi-')).replaceAll('\\', '/');
const b = `${t}/ro4`;
let src = fs.readFileSync(`${here}/r7000-wifi.uc`, 'utf8')
	.replace(/^import .*$/m, '').replace(/'use strict';/, '').replace(/, 0(\d00)\)/g, ', 0o$1)')
	.replace("'/opt/r7000/ro4'", `'${b}'`).replace("'/usr/lib/broadcom-wl/r7000-ro4'", `'${t}/loader'`)
	.replace("'/tmp/radio'", `'${t}/radio'`).replace("'/tmp/qbundle'", `'${t}/qbundle'`)
	.replace("'/tmp/r7000-wifi.restored'", `'${t}/restored'`).replace("'/tmp/dhcp.leases'", `'${t}/leases'`)
	.replace(/!\(a\.channel5 in (\[.*?\])\)/, '!$1.includes(a.channel5)').replace(/for \(let (\w+) in /g, 'for (let $1 of ');
const t0 = f => { try { return f(); } catch { return null; } };
const env = {
	open: (p, m, mode) => t0(() => { const h = fs.openSync(p, m, mode); return { write: s => fs.writeSync(h, s), close: () => fs.closeSync(h) }; }),
	readfile: p => t0(() => fs.readFileSync(p, 'utf8')), rename: (a, c) => t0(() => (fs.renameSync(a, c), true)),
	unlink: p => t0(() => (fs.unlinkSync(p), true)), access: p => fs.existsSync(p) || null, mkdir: p => t0(() => (fs.mkdirSync(p), true)),
	popen: () => ({ read: () => '', close() {} }), system: c => { env.ran = c; },
	split: (s, d) => s.split(d), length: x => x.length, uc: s => s.toUpperCase(), trim: s => s.trim(), push: (a, x) => a.push(x),
	match: (s, r) => s.match(r), index: (s, x) => s.indexOf(x), substr: (s, a, n) => s.substr(a, n), int: x => parseInt(x),
	type: x => typeof x == 'boolean' ? 'bool' : typeof x == 'number' ? (Number.isInteger(x) ? 'int' : 'double') : x === null || x === undefined ? null : typeof x
};
const m = new Function(...Object.keys(env).filter(k => k != 'ran'), src)(...Object.entries(env).filter(([ k ]) => k != 'ran').map(e => e[1]))['r7000.wifi'];
let n = 0, bad = 0;
const ok = (name, got, want) => { n++; const g = JSON.stringify(got), w = JSON.stringify(want); if (g == w) console.log('ok  ', name); else { bad++; console.log('FAIL', name, g, w); } };
const fresh = () => { fs.rmSync(b, { recursive: true, force: true }); fs.mkdirSync(b); for (const [ f, v ] of Object.entries({ ssid: 'old', ssid24: 'old', psk: 'oldoldold', psk24: 'oldoldold', dual: '', enabled: '' })) fs.writeFileSync(`${b}/${f}`, v); };
const rd = f => env.readfile(`${b}/${f}`);
const good = { version:2, syncBands:true, width24:20,width5:80,power24:10,power5:10,tid24:false,tid5:true, ssid: 'My net', key: "p'a$`\"\\ ss1", on24: true, on5: false, channel24: 11, channel5: 44 };
const save = x => m.save.call({ args: { ...good, ...x } });

fresh(); ok('old loader: view only', save({}), { error: 'loader' }); ok('nothing written', rd('ssid'), 'old');
fs.writeFileSync(`${t}/loader`, 'check_trial');
for (const [ f, v ] of [ [ 'ssid', '' ], [ 'ssid', '-x' ], [ 'ssid', ' x' ], [ 'ssid', 'x ' ], [ 'ssid', 'x'.repeat(33) ], [ 'ssid', 'a\nb' ], [ 'ssid', 'Äƒ' ], [ 'ssid', null ],
	[ 'key', 'short12' ], [ 'key', 'x'.repeat(64) ], [ 'key', 'abcdefg\nh' ], [ 'key', null ], [ 'channel24', 14 ], [ 'channel24', 0 ], [ 'channel24', '6' ], [ 'channel5', 52 ], [ 'channel5', '36' ] ])
	ok(`refuses ${f} ${JSON.stringify(v)?.slice(0, 14)}`, save({ [f]: v }), { error: f });
ok('refuses a non-boolean switch', save({ on5: 1 }), { error: 'radio' });
ok('refusals write nothing', [ rd('ssid'), rd('trial'), fs.existsSync(`${b}/prev`) ], [ 'old', null, false ]);
ok('restart without a change refused', m.restart.call(), { error: 'nothing' });
ok('saves', save({}), { ok: true });
ok('same name on both bands', [ rd('ssid'), rd('ssid24') ], [ 'My net', 'My net' ]);
ok('same password on both, kept exactly', [ rd('psk'), rd('psk24') ], [ good.key, good.key ]);
ok('channels and switches', [ rd('channel24'), rd('channel5'), rd('dual'), rd('no5') ], [ '11', '44', '', '' ]);
ok('previous settings kept', [ rd('prev/ssid'), rd('prev/psk'), rd('prev/dual'), rd('prev/no5'), rd('prev/channel5'), rd('trial') ], [ 'old', 'oldoldold', '', null, null, 'new' ]);
save({ ssid: 'third', key: '' }); ok('second save keeps the working copy', [ rd('prev/ssid'), rd('ssid'), rd('psk') ], [ 'old', 'third', good.key ]);
ok('status shows it', (({ pending, ssid, same, on24, on5, channel24, channel5, locked }) => [ pending, ssid, same, on24, on5, channel24, channel5, locked ])(m.status.call()), [ true, 'third', true, true, false, 11, 44, '' ]);
ok('status has no password', JSON.stringify(m.status.call()).includes('ss1'), false);
ok('no temporary files left', fs.readdirSync(b).filter(f => f.endsWith('.new')), []);
ok('restart answers', m.restart.call(), { ok: true });
fresh();
ok('split',save({syncBands:false,ssid24:'second',key24:'second-secret'}),{ok:true});
ok('split status',m.status.call().same,false);
ok('keep both',save({syncBands:false,ssid24:'second',key24:'',key:''}),{ok:true});
ok('independent secrets',rd('psk24')==='second-secret' && rd('psk')===good.key,true);
ok('sync blank',save({key:''}),{ok:true});
ok('sync both',rd('psk24')===rd('psk') && rd('ssid')===rd('ssid24'),true);
ok('no lockout', save({on24:false,on5:false}), {error:'both'});
ok('no stale UI',save({version:0}),{error:'reload'});
ok('power',save({power5:11}),{error:'power'});
ok('width',save({width24:80}),{error:'width'});
ok('invalid second',save({syncBands:false,ssid24:'',key24:''}),{error:'ssid24'});
fresh(); fs.writeFileSync(`${b}/starting`, ''); ok('locked after a failed start', save({}), { error: 'failed' });
fresh(); fs.mkdirSync(`${t}/qbundle`); ok('locked during a RAM test', save({}), { error: 'ramtest' }); fs.rmdirSync(`${t}/qbundle`);
fresh(); fs.unlinkSync(`${b}/enabled`); ok('locked when the service is off', save({}), { error: 'disabled' });
fs.rmSync(t, { recursive: true, force: true });
console.log(`${n - bad}/${n} passed`); process.exit(bad ? 1 : 0);
