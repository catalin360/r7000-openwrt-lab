'use strict';
import { popen } from 'fs';

const TOOL = '/bin/sh /opt/r7000/netopt.sh ';

// Only fixed command words reach the shell.
function run(words) {
	let p = popen(TOOL + words + ' 2>/dev/null', 'r');
	if (!p)
		return { code: -1, out: '' };
	let out = p.read('all');
	return { code: p.close(), out: out };
}

const methods = {
	status: {
		call: function() {
			let r = run('status');
			return r.code == 0 ? json(r.out) : { error: 'tool' };
		}
	},
	set: {
		args: { mode: '' },
		call: function(request) {
			let mode = request.args.mode;
			if (mode != 'off' && mode != 'balanced')
				return { error: 'mode' };
			return run('set ' + mode).code == 0 ? { ok: true } : { error: 'write' };
		}
	}
};

return { 'r7000.netopt': methods };
