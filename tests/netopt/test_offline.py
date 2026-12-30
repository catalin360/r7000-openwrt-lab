"""Offline tests: trial.sh against a fake router tree, bench.py parsers. No network."""
import json, os, shutil, subprocess, tempfile, time, unittest
from pathlib import Path
import bench

HERE = Path(__file__).resolve().parent
SH = os.environ.get("TEST_SH") or shutil.which("sh")
NFT = r'''#!/bin/sh
s=$NETOPT_ROOT/nft.state
case "$*" in
  "-f -") [ ! -e "$NETOPT_ROOT/nft.fail" ] || exit 1; cat >/dev/null; echo 'flowtable ft_netopt' >"$s"; echo 'flow add @ft_netopt comment "netopt" # handle 181' >>"$s";;
  *"list table"*|*"list chain"*) cat "$s" 2>/dev/null; :;;
  "delete rule"*"handle 181") grep -v handle "$s" >"$s.n"; mv "$s.n" "$s";;
  "delete flowtable"*) if grep -q handle "$s"; then exit 1; fi; : >"$s";;
  *) exit 1;;
esac
'''


class Trial(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.r = Path(self.t.name)
        for f, v in {"sys/class/net/wan/queues/rx-0/rps_cpus": "0",
                     "sys/class/net/eth4/queues/rx-0/rps_cpus": "0",
                     "proc/irq/45/smp_affinity": "3", "proc/uptime": "10.5 1",
                     "proc/interrupts": " 45:  1 0 GIC-0 169 Level     eth4", "nft.state": "",
                     "bin/nft": NFT, "bin/setsid": '#!/bin/sh\nexec "$@"\n'}.items():
            p = self.r / f
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(v + "\n", newline="\n")
        (self.r / "tmp/net-opt").mkdir(parents=True)
        shutil.copy(HERE / "trial.sh", self.r / "tmp/net-opt/trial.sh")

    def tearDown(self):
        self.t.cleanup()

    def sh(self, args):
        root = self.r.as_posix()
        cmd = (f'export NETOPT_ROOT="{root}"; r=$(cygpath -u "{root}" 2>/dev/null || echo "{root}"); '
               f'chmod +x "$r"/bin/*; PATH="$r/bin:$PATH"; sh "{root}/tmp/net-opt/trial.sh" {args}')
        r = subprocess.run([SH, "-c", cmd], stdout=subprocess.PIPE, text=True, timeout=40)
        return r.returncode, r.stdout

    def state(self):
        g = lambda f: (self.r / f).read_text().strip()
        return (g("sys/class/net/wan/queues/rx-0/rps_cpus"),
                g("sys/class/net/eth4/queues/rx-0/rps_cpus"),
                g("proc/irq/45/smp_affinity"), g("nft.state"))

    def test_profiles_and_revert(self):
        for name, want in {"base": ("0", "0", "3"), "flow-rps": ("2", "0", "3"),
                           "fw4-rps": ("2", "0", "3"), "flow-irq": ("0", "0", "2"), "flow-irq-rps5": ("0", "1", "2")}.items():
            with self.subTest(name):
                self.assertEqual(self.sh(f"start {name} 60")[0], 0)
                self.assertEqual(self.state()[:3], want)
                self.assertEqual(bool(self.state()[3]), name != "base")
                self.assertEqual(self.sh("start base 60")[0], 1)      # no second trial
                self.assertEqual(self.sh("revert")[0], 0)
                self.assertEqual(self.state(), ("0", "0", "3", ""))

    def test_timer_reverts_alone(self):
        self.assertEqual(self.sh("start flow-irq-rps5 10")[0], 0)
        end = time.time() + 25
        while self.state() != ("0", "0", "3", "") and time.time() < end:
            time.sleep(0.5)
        self.assertEqual(self.state(), ("0", "0", "3", ""))

    def test_failed_rule_reverts(self):
        (self.r / "nft.fail").write_text("")
        self.assertEqual(self.sh("start flow-rps 60")[0], 1)
        self.assertEqual(self.state(), ("0", "0", "3", ""))

    def test_refuses_foreign_state_and_bad_input(self):
        (self.r / "nft.state").write_text("flowtable ft_r7bench\n")
        self.assertEqual(self.sh("start flow-rps 60")[0], 1)
        (self.r / "nft.state").write_text("")
        for bad in ("nope 60", "base 5", "base 9999", "base x"):
            self.assertEqual(self.sh("start " + bad)[0], 2)
        self.assertEqual(self.state(), ("0", "0", "3", ""))


class Parsers(unittest.TestCase):
    def test_iperf(self):
        text = json.dumps({"end": {"sum_sent": {"bytes": 1448000, "retransmits": 10},
                                   "sum_received": {"bits_per_second": 3e8}}})
        self.assertEqual(bench.parse_iperf(text), {"mbps": 300, "rtx": 10, "rtx_pct": 1})

    def test_ping(self):
        text = "Reply from 192.0.2.1: bytes=32 time=4ms TTL=63\nReply: time<1ms TTL=63\nMinimum = 1ms\n"
        self.assertEqual(bench.parse_ping(text), {"ping_n": 2, "ping_med": 2.5, "ping_max": 4})

    def test_samples(self):
        row = "s {t} {a} {b} {a} {a} 0000000{d} 00000010 {n} 1 0 0 0 0 {n} 1"
        rows = [row.format(t=i, a=100*i, b=25*i, d=i, n=40_000_000*i) for i in range(3)]
        out = bench.parse_samples("\n".join(["before wan_discard 5", *rows, "after wan_discard 9"]))
        self.assertEqual(out, {"cpu": [75, 0], "drops": [2, 0], "hw": {"wan_discard": 4}})
        with self.assertRaises(ValueError):
            bench.parse_samples("\n".join(rows))


if __name__ == "__main__":
    unittest.main()
