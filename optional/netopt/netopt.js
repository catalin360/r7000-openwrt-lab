'use strict';
'require view';
'require rpc';
'require ui';
'require poll';
'require dom';

const callStatus = rpc.declare({ object: 'r7000.netopt', method: 'status' });
const callSet = rpc.declare({ object: 'r7000.netopt', method: 'set', params: [ 'mode' ] });

const ERRORS = {
	tool: 'The performance service did not answer.',
	mode: 'Unknown mode.',
	write: 'The router could not write the setting.'
};

function text(s) {
	if (s.error)
		return ERRORS[s.error] || s.error;
	if (s.conflict)
		return 'Paused: turn off Software flow offloading in Network > Firewall first.';
	if (s.mode == 'balanced' && !s.ready)
		return 'Waiting for the radios.';
	if (s.mode == 'balanced')
		return s.active ? 'On' : 'Starting';
	return s.active ? 'Stopping' : 'Off';
}

return view.extend({
	handleSave: null,
	handleSaveApply: null,
	handleReset: null,

	load() {
		return callStatus();
	},

	update(s) {
		dom.content(this.state, text(s));
		this.onButton.disabled = !!s.error || s.conflict || s.mode == 'balanced';
		this.offButton.disabled = !!s.error || s.mode == 'off';
	},

	act(call, ...args) {
		return call(...args).then(r => {
			if (r.error)
				ui.addNotification(null, E('p', ERRORS[r.error] || r.error), 'danger');
			return callStatus().then(s => this.update(s));
		});
	},

	render(s) {
		this.state = E('strong');
		this.onButton = E('button', { 'class': 'btn cbi-button-apply',
			'click': ui.createHandlerFn(this, 'act', callSet, 'balanced') }, 'Turn on');
		this.offButton = E('button', { 'class': 'btn cbi-button-reset',
			'click': ui.createHandlerFn(this, 'act', callSet, 'off') }, 'Turn off');
		this.update(s);
		poll.add(() => callStatus().then(r => this.update(r)), 5);
		return E('div', { 'class': 'cbi-map' }, [
			E('h2', 'Performance'),
			E('div', { 'class': 'cbi-map-descr' },
				'Speeds up traffic between the internet and your network. Offloaded connections skip SQM and later firewall rules.'),
			E('div', { 'class': 'cbi-section' }, [ E('p', [ 'State: ', this.state ]) ]),
			E('div', { 'class': 'cbi-page-actions' }, [ this.offButton, ' ', this.onButton ])
		]);
	}
});
