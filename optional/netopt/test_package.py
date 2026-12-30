"""Offline tests for netopt.sh with a fake router tree and nft. TEST_SH selects the shell."""
import json, os, shutil, subprocess, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SH = os.environ.get("TEST_SH") or shutil.which("sh")
NFT = r'''#!/bin/sh
t=$NETOPT_ROOT/tables; c=$NETOPT_ROOT/rules
case "$*" in
  "-f -") cat >"$NETOPT_ROOT/last"; grep -q ft_r7000 "$t" || echo 'flowtable ft_r7000 {' >>"$t"; echo 'flow add @ft_r7000 comment "r7000-netopt" # handle 7' >>"$c";;
  *"list chain"*) cat "$c";;
  *"list table"*) cat "$t" "$c";;
  "delete rule"*" 7") : >"$c";;
  "delete flowtable"*) [ ! -s "$c" ] || exit 1; grep -v ft_r7000 "$t" >"$t.n"; mv "$t.n" "$t";;
  *) exit 1;;
esac
'''


class Netopt(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.r = Path(self.t.name)
        for f, v in {"sys/class/net/wan/queues/rx-0/rps_cpus": "0", "sys/class/net/eth4/x": "",
                     "tables": "", "rules": "", "tmp/radio/ready": "",
                     "opt/r7000/x": "", "bin/nft": NFT, "uci": "0",
                     "bin/uci": '#!/bin/sh\ncat "$NETOPT_ROOT/uci"\n',
                     "bin/fw4": '#!/bin/sh\necho "$*" >>"$NETOPT_ROOT/fw4"\n'}.items():
            p = self.r / f
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(v + ("\n" if v else ""), newline="\n")

    def tearDown(self):
        self.t.cleanup()

    def sh(self, *cmds):
        root = self.r.as_posix()
        body = "; ".join(f'sh "{(HERE / "netopt.sh").as_posix()}" {c}' for c in cmds)
        r = subprocess.run([SH, "-c", f'export NETOPT_ROOT="{root}"; r=$(cygpath -u "{root}" 2>/dev/null || '
                            f'echo "{root}"); chmod +x "$r"/bin/*; PATH="$r/bin:$PATH"; {body}'],
                           capture_output=True, text=True, timeout=40)
        return r.returncode, r.stdout

    def put(self, f, v):
        (self.r / f).write_text(v + "\n", newline="\n")

    def st(self):
        s = json.loads(self.sh("status")[1])
        return s["mode"], s["active"], s["wan_rps"]

    OFF = ("off", False, "0")

    def test_on_survives_restart_and_off(self):
        self.sh("set balanced", "once")
        self.assertEqual(self.st(), ("balanced", True, "2"))
        shutil.rmtree(self.r / "tmp/r7000-netopt")               # reboot clears /tmp and nft
        for f in ("tables", "rules"):
            (self.r / f).write_text("")
        self.put("sys/class/net/wan/queues/rx-0/rps_cpus", "0")
        self.sh("once")
        self.assertEqual(self.st(), ("balanced", True, "2"))
        self.sh("set off", "once")
        self.assertEqual(self.st(), self.OFF)
        self.assertNotIn("ft_r7000", (self.r / "tables").read_text())

    def test_repairs_after_reload_and_steering(self):
        self.sh("set balanced", "once")
        (self.r / "rules").write_text("")                       # fw4 flushes the rules
        self.put("sys/class/net/wan/queues/rx-0/rps_cpus", "1")
        self.sh("once")
        self.assertEqual(self.st(), ("balanced", True, "2"))
        self.sh("stop")
        self.assertEqual(self.st()[2], "0")                     # the first value comes back

    def test_waits_for_radios_and_avoids_luci_offload(self):
        (self.r / "tmp/radio/ready").unlink()
        self.sh("set balanced", "once")
        self.assertEqual(self.st()[1:3], (False, "0"))
        (self.r / "tmp/radio/ready").write_text("")
        self.put("tables", "flowtable ft {")
        self.sh("once")
        self.assertEqual(self.st()[1:3], (False, "0"))
        self.put("tables", "")
        self.sh("once")
        self.assertTrue(self.st()[1])
        self.assertIn("devices = { eth4, wan }", (self.r / "last").read_text())

    def test_luci_offload_enabled_later(self):
        self.sh("set balanced", "once")
        self.put("uci", "1")
        self.sh("once", "once")
        self.assertEqual(self.st()[1:3], (False, "0"))
        self.assertEqual((self.r / "fw4").read_text().split(), ["-q", "reload"])  # once only

    def test_bad_input_and_default(self):
        for c in ("set 'balanced; x'", "confirm"):
            self.assertEqual(self.sh(c)[0], 2)
        self.sh("once")
        self.assertEqual(self.st(), self.OFF)


if __name__ == "__main__":
    unittest.main()
