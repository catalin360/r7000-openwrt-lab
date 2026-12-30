"""Interleaved routed iPerf3 comparison for the R7000. Run on the Wi-Fi client.

Needs an iPerf3 server already listening. Every trial reverts itself on the router.
  python bench.py --profiles base,flow-rps --rounds 3 [--rate 75M]
"""
import ipaddress, argparse, json, re, statistics as st, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SSH = ["ssh", "-oBatchMode=yes", "-oConnectTimeout=8", "-oStrictHostKeyChecking=yes"]
MSS = 1448


class ClientError(Exception):
    pass


def parse_iperf(text):
    end = json.loads(text)["end"]
    sent, got = end["sum_sent"], end["sum_received"]
    rtx = sent.get("retransmits")
    return {"mbps": got["bits_per_second"] / 1e6, "rtx": rtx,
            "rtx_pct": None if rtx is None else 100 * rtx * MSS / max(sent["bytes"], 1)}


def parse_samples(text):
    """Busy CPU, softnet drops per CPU and switch counters over the loaded interval."""
    rows, hw = [], {"before": {}, "after": {}}
    for line in text.splitlines():
        p = line.split()
        if p and p[0] in hw and len(p) == 3:
            hw[p[0]][p[1]] = int(p[2])
        elif len(p) == 16 and p[0] == "s":
            rows.append([float(x) for x in p[1:6]] + [int(x, 16) for x in p[6:8]]
                        + [int(x) for x in p[8:]])
    if len(rows) < 3 or not hw["after"]:
        raise ValueError("incomplete samples")
    busy = [[], []]
    for a, b in zip(rows, rows[1:]):
        mbit = max(b[i] - a[i] for i in (7, 9, 11, 13)) * 8e-6 / (b[0] - a[0])
        if mbit < 100:
            continue
        for c in (0, 1):
            total, idle = b[1 + 2*c] - a[1 + 2*c], b[2 + 2*c] - a[2 + 2*c]
            busy[c].append(100 * (1 - idle / total) if total else 0)
    return {"cpu": [st.mean(x) if x else None for x in busy],
            "drops": [rows[-1][5 + c] - rows[0][5 + c] for c in (0, 1)],
            "hw": {k: hw["after"][k] - v for k, v in hw["before"].items()}}


def parse_ping(text):
    """Windows ping, any language: times are the only 'number ms' values after '='or '<'."""
    ms = [int(x) for x in re.findall(r"[=<](\d+) ?ms TTL", text)]
    return {"ping_n": len(ms), "ping_med": st.median(ms) if ms else None,
            "ping_max": max(ms, default=None)}


def router(cmd, data=None, check=True):
    r = subprocess.run(SSH + [cmd], input=data, capture_output=True, timeout=30)
    if check and r.returncode:
        raise RuntimeError((r.stdout + r.stderr).decode(errors="replace"))
    return r.stdout.decode().strip()


def transfer(a, reverse):
    cmd = [a.iperf, "-c", a.server, "-P4", f"-t{a.time}", "-J"]
    cmd += ["-R"] * reverse + (["-b", a.rate] if a.rate else [])
    s = subprocess.Popen(SSH + [f"sh /tmp/net-opt/sample.sh {a.time + 1}"],
                         stdout=subprocess.PIPE, text=True)
    ping = subprocess.Popen(["ping", "-n", str(a.time - 4), a.server],
                            stdout=subprocess.PIPE, text=True)
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=a.time + 20)
        if r.returncode:       # for example another client holds the server
            raise ClientError(json.loads(r.stdout or "{}").get("error", r.stderr))
        out, _ = s.communicate(timeout=20)
        lat, _ = ping.communicate(timeout=10)
    finally:
        s.kill()
        ping.kill()
    return {**parse_iperf(r.stdout), **parse_samples(out), **parse_ping(lat)}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--profiles", default="base,flow-rps,flow-irq,flow-irq-rps5")
    p.add_argument("--rounds", type=int, default=3)
    p.add_argument("--time", type=int, default=30, choices=range(10, 61))
    p.add_argument("--rate", help="per-stream limit, for the loss check below saturation")
    p.add_argument("--server", required=True, type=lambda s: str(ipaddress.IPv4Address(s)))
    p.add_argument("--router", required=True, help="SSH alias with a verified host key")
    p.add_argument("--iperf", default="iperf3")
    a = p.parse_args()
    names = a.profiles.split(",")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", a.router) or not set(names) <= {"base","flow-rps","fw4-rps","flow-irq","flow-irq-rps5"} or a.rounds < 1:
        p.error("Invalid SSH alias, profile or round count")
    SSH.append(a.router)
    router("umask 077; mkdir -p /tmp/net-opt && test ! -L /tmp/net-opt && test ! -e /tmp/net-opt/saved && chmod 700 /tmp/net-opt")
    for f in ("trial.sh", "sample.sh"):
        router(f"cat > /tmp/net-opt/{f}", (HERE / f).read_bytes().replace(b"SERVER=192.0.2.1", b"SERVER=" + a.server.encode()).replace(b"\r", b""))
    log = HERE / time.strftime("bench-%Y%m%d-%H%M%S.jsonl")
    for n in range(a.rounds):
        for name in names[n % len(names):] + names[:n % len(names)]:   # rotate the order
            for attempt in range(4):
                router(f"sh /tmp/net-opt/trial.sh start {name} {2 * a.time + 60}")
                try:
                    pair = [{"round": n, "profile": name, "way": way,
                             **transfer(a, way == "down")} for way in ("down", "up")]
                    break
                except ClientError as e:
                    print("retry after client error:", e, flush=True)
                finally:
                    print(router("sh /tmp/net-opt/trial.sh revert && sh /tmp/net-opt/trial.sh status"))
                time.sleep(15)
            else:
                raise SystemExit("the server stayed unavailable")
            with log.open("a") as out:      # only complete pairs are kept
                for row in pair:
                    out.write(json.dumps(row) + "\n")
                    print(row, flush=True)
    rows = [json.loads(x) for x in log.read_text().splitlines()]
    for name in names:
        for way in ("down", "up"):
            v = [r["mbps"] for r in rows if (r["profile"], r["way"]) == (name, way)]
            print(f"{name:14} {way:4} median {st.median(v):.0f} range {min(v):.0f}-{max(v):.0f}")


if __name__ == "__main__":
    sys.exit(main())
