'use strict';
'require view';
'require rpc';
'require ui';
'require poll';
'require dom';

const callStatus = rpc.declare({ object: 'r7000.wifi', method: 'status' });
const callKey = rpc.declare({ object: 'r7000.wifi', method: 'get_key', params: ['band24'] });
const callSave = rpc.declare({
	object: 'r7000.wifi', method: 'save',
	params: [ 'ssid', 'key', 'on24', 'on5', 'channel24', 'channel5', 'version', 'syncBands', 'ssid24', 'key24', 'width24', 'width5', 'power24', 'power5', 'tid24', 'tid5' ]
});
const callRestart = rpc.declare({ object: 'r7000.wifi', method: 'restart' });

const LOCKED = {
	loader: 'View only: the part that applies changes is not installed yet.',
	ramtest: 'View only: a test driver is running from memory.',
	failed: 'View only: the last Wi-Fi start did not finish. Check /tmp/r7000-ro4.log.',
	disabled: 'View only: the Wi-Fi start service is switched off.'
};
const ERRORS = Object.assign({
	ssid: 'The name must have 1 to 32 plain characters, without a space or "-" at the start.',
	key: 'The password must have 8 to 63 plain characters.',
	reload: 'Reload this page before saving.',
    both: 'Leave at least one band enabled to keep wireless access.',
    conflict: 'Use different network names for different passwords.',
    ssid24: 'Check the 2.4 GHz name (1â€“32 printable ASCII characters).',
    key24: 'The 2.4 GHz password must have 8â€“63 printable ASCII characters.',
    width: 'Unsupported channel width.',
    power: 'Choose a transmit power between 5 and 10 dBm.',
    radio: 'Wrong on/off value.',
	channel24: 'Wrong 2.4 GHz channel.',
	channel5: 'Wrong 5 GHz channel.',
	write: 'The router could not write the settings.',
	nothing: 'There is no saved change to apply.'
}, LOCKED);

function row(label, field, help) {
	return E('div', { 'class': 'cbi-value' }, [
		E('label', { 'class': 'cbi-value-title' }, label),
		E('div', { 'class': 'cbi-value-field' }, [ field, help ? E('div', { 'class': 'cbi-value-description' }, help) : '' ])
	]);
}

function radioText(r) {
	return r.up ? 'On, channel %s, clients: %d'.format(r.channel, r.clients.length) : 'Off';
}

function fail(code) {
	ui.addNotification(null, E('p', ERRORS[code] || 'Error: %s'.format(code)), 'danger');
}

return view.extend({
	handleSave: null,
	handleSaveApply: null,
	handleReset: null,

	load() {
		return callStatus();
	},

	showLive(st) {
		dom.content(this.state24, radioText(st.radio24));
		dom.content(this.state5, radioText(st.radio5));
		const rows = [];
		for (const [ band, r ] of [ [ '2.4 GHz', st.radio24 ], [ '5 GHz', st.radio5 ] ])
			for (const c of r.clients)
				rows.push([ c.name || '-', c.ip || '-', c.mac, band, c.signal ? c.signal + ' dBm' : '-' ]);
		cbi_update_table(this.table, rows, E('em', 'No clients'));
	},

	showNotes(st) {
		const notes = [];
		if (st.locked)
			notes.push(LOCKED[st.locked] || st.locked);
		if (st.restored)
			notes.push('The last change did not start, so the previous settings were put back.');
		if (st.pending)
			notes.push('There are saved changes. They are used after the router restarts.');
		dom.content(this.notes, notes.map(n => E('div', { 'class': 'alert-message warning' }, n)));
		this.restartButton.style.display = (st.pending && !st.locked) ? '' : 'none';
	},

	values() {
		return [
			this.ssid.value, this.key.value, this.on24.checked, this.on5.checked,
			+this.channel24.value, +this.channel5.value, 2, this.syncBands.checked,
            this.ssid24.value, this.key24.value, +this.width24.value, +this.width5.value,
            +this.power24.value, +this.power5.value, this.tid24.checked, this.tid5.checked
		];
	},

	save(apply) {
		return callSave(...this.values()).then(res => {
			if (!res || !res.ok)
				return fail(res ? res.error : 'write');
			this.key.value = this.key24.value = '';
            this.key.type = this.key24.type = 'password';
            this.buttons.forEach(b => b.textContent = 'Show');
			return callStatus().then(st => {
				this.showNotes(st);
				this.ssid24.value = st.ssid24;
                if (apply) this.askRestart();
			});
		});
	},

	askRestart() {
		const off = !this.on24.checked && !this.on5.checked;
		ui.showModal('Restart the router?', [
			E('p', 'The changes are used after a restart. Wi-Fi, cable network and internet stop for about a minute.'),
			E('p', 'If the new settings do not start, the router restarts once more with the previous ones.'),
			off ? E('p', { 'class': 'alert-message warning' }, 'Both bands will be off. You will need a cable to come back here.') : '',
			E('div', { 'class': 'right' }, [
				E('button', { 'class': 'btn', 'click': ui.hideModal }, 'Later'), ' ',
				E('button', { 'class': 'btn cbi-button-negative', 'click': ui.createHandlerFn(this, 'restart') }, 'Restart now')
			])
		]);
	},

	restart() {
		return callRestart().then(res => {
			if (!res || !res.ok) {
				ui.hideModal();
				return fail(res ? res.error : 'write');
			}
			poll.stop();
			ui.showModal('Restarting', [ E('p', { 'class': 'spinning' }, 'Wait about a minute, then reload this page.') ]);
		});
	},

	password(input, band24, dis) {
        const button = E('button', { 'class': 'btn', 'disabled': dis, 'type': 'button' }, 'Show');
        this.buttons.push(button);
        button.onclick = async () => {
            if (input.type === 'text') {
                input.type = 'password';
                button.textContent = 'Show';
                return;
            }
            if (!input.value) {
                const response = await callKey(band24);
                if (!input.value) input.value = response.key;
            }
            input.type = 'text';
            button.textContent = 'Hide';
        };
        return E('span', {}, [input, ' ', button]);
    },

    render(st) {
		const dis = st.locked ? '' : null;
		const option = (value, current) => E('option', { value, 'selected': value == current ? '' : null }, String(value));
		const select = (list, current) => E('select', { 'class': 'cbi-input-select', 'disabled': dis }, list.map(v => option(v, current)));
		const check = on => E('input', { 'type': 'checkbox', 'checked': on ? '' : null, 'disabled': dis });

		this.notes = E('div');
		this.state24 = E('span');
		this.state5 = E('span');
		this.ssid = E('input', { 'type': 'text', 'class': 'cbi-input-text', 'maxlength': 32, 'value': st.ssid, 'disabled': dis });
		this.key = E('input', { 'type': 'password', 'class': 'cbi-input-text', 'maxlength': 63, 'placeholder': 'unchanged', 'autocomplete': 'new-password', 'readonly': dis });
		this.buttons = [];
        this.syncBands = check(st.same);
        this.ssid24 = this.ssid.cloneNode(false);
        this.ssid24.value = st.ssid24;
        this.key24 = this.key.cloneNode(false);
        this.width24 = select([20,40], st.width24);
        this.width5 = select([20,40,80], st.width5);
        this.power24 = select([5,6,7,8,9,10], st.power24);
        this.power5 = select([5,6,7,8,9,10], st.power5);
        this.tid24 = check(st.tid24);
        this.tid5 = check(st.tid5);
        this.on24 = check(st.on24);
		this.on5 = check(st.on5);
		this.channel24 = select([ 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13 ], st.channel24);
		this.channel5 = select([ 36, 40, 44, 48 ], st.channel5);
		this.restartButton = E('button', { 'class': 'btn cbi-button-negative', 'click': () => this.askRestart() }, 'Restart to apply');
		this.table = E('table', { 'class': 'table' }, [
			E('tr', { 'class': 'tr table-titles' }, [ 'Name', 'IP address', 'MAC address', 'Band', 'Signal' ].map(t => E('th', { 'class': 'th' }, t)))
		]);

		const profile24 = E('div', {}, [
            row('Name (SSID)', this.ssid24),
            row('Password', this.password(this.key24, true, dis), 'Leave blank to keep the 2.4 GHz password.')
        ]);
        const heading = E('h3');
        const refresh = () => {
            profile24.style.display = this.syncBands.checked ? 'none' : '';
            heading.textContent = this.syncBands.checked ? 'Both bands' : '5 GHz network';
        };
        this.syncBands.onchange = refresh;
        refresh();
        this.showNotes(st);
        this.showLive(st);
		poll.add(() => callStatus().then(s => this.showLive(s)), 10);

		return E('div', {}, [
			E('h2', 'Wireless'),
			this.notes,
			E('div', { 'class': 'cbi-section' }, [
				row('Sync both bands', this.syncBands, 'Use the 5 GHz name and password on both bands. Saving replaces the 2.4 GHz credentials.'),
                heading,
                row('Name (SSID)', this.ssid),
                row('Password', this.password(this.key, false, dis), 'WPA2-Personal. Leave blank to keep the saved 5 GHz password.')
            ]),
			E('div', { 'class': 'cbi-section' }, [
				E('h3', '2.4 GHz'),
				row('Now', this.state24), profile24,
				row('Enabled', this.on24),
				row('Channel', this.channel24), row('Width (MHz)', this.width24),
                row('Power (dBm)', this.power24), row('AMPDU TID 6', this.tid24)
			]),
			E('div', { 'class': 'cbi-section' }, [
				E('h3', '5 GHz'),
				row('Now', this.state5),
				row('Enabled', this.on5),
				row('Main channel', this.channel5), row('Width (MHz)', this.width5),
                row('Power (dBm)', this.power5), row('AMPDU TID 6', this.tid5, 'Recommended for SSH on this router. TID 7 is unchanged.')
			]),
			E('div', { 'class': 'cbi-page-actions' }, [
				this.restartButton, ' ',
				E('button', { 'class':'btn', 'disabled':dis, 'click': () => {
                    this.channel24.value=6; this.channel5.value=36;
                    this.width24.value=20; this.width5.value=80;
                    this.power24.value=this.power5.value=10;
                    this.on24.checked=this.on5.checked=this.tid5.checked=true;
                    this.tid24.checked=false;
                } }, 'Reset radio defaults'), ' ',
                E('button', { 'class':'btn cbi-button-save', 'disabled':dis, 'click':ui.createHandlerFn(this,'save',false) }, 'Save'), ' ',
                E('button', { 'class':'btn cbi-button-apply', 'disabled':dis, 'click':ui.createHandlerFn(this,'save',true) }, 'Save & reboot')
			]),
			E('div', { 'class': 'cbi-section' }, [ E('h3', 'Clients'), this.table ])
		]);
	}
});
