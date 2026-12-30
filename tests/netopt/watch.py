"""Read-only watch of the lab router. One SSH sample a minute until --until (local HH:MM).
Stops early, with the reason, when something needs attention. No wl calls. MACs are masked.
Usage: watch.py --until 20:00 [--out DIR]"""
import ipaddress, argparse, collections, ctypes, datetime as dt, json, re, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SSH = ["ssh", "-oBatchMode=yes", "-oConnectTimeout=8", "-oStrictHostKeyChecking=yes"]
REMOTE = r'''
echo up $(cut -d' ' -f1 /proc/uptime); echo load $(cut -d' ' -f1 /proc/loadavg)
awk '/^cpu[01] /{b=0;for(i=2;i<=9;i++)b+=$i;print $1,b,$5+$6}' /proc/stat
awk '/^MemAvailable/{print "mem",$2}' /proc/meminfo
awk '{print "soft"NR-1,$2,$3}' /proc/net/softnet_stat
awk '/^ *(wan|eth3|eth4|br-lan):/{sub(":"," ");print "if_"$1,$2,$3,$4,$5,$10,$11,$12,$13}' /proc/net/dev
ethtool -S wan | awk '/RxDiscarded/{print "wan_discard",$2}'
echo conn $(cat /proc/sys/net/netfilter/nf_conntrack_count) $(grep -c OFFLOAD /proc/net/nf_conntrack)
echo temp $(cat /sys/class/thermal/thermal_zone0/temp)
echo ready $([ -f /tmp/radio/ready ] && echo 1 || echo 0)
echo netopt $(sh /opt/r7000/netopt.sh status)
echo ping $(ping -c 5 -W 1 -q 1.1.1.1 | awk -F'[ /%]+' '/loss/{l=$7}/round/{m=$7}END{print l,m}')
dmesg | awk -v a=LAST -F'[][ ]+' '$2+0>a{print "K "$0}'
'''
MAC = re.compile(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}", re.I)
FAULT = re.compile(r"Oops|BUG:|Call trace|Unable to handle|Out of memory|page allocation failure|Internal error|watchdog: .*lockup", re.I)
RESET = re.compile(r"BIG-hammer")


def sample(last):
    r = subprocess.run(SSH + [REMOTE.replace("LAST", str(last))], capture_output=True, text=True,
                       timeout=45, encoding="utf-8", errors="replace")
    if r.returncode and "up " not in r.stdout:
        raise OSError("ssh")
    d, k = {}, []
    for line in r.stdout.splitlines():
        if line.startswith("K "):
            k.append(MAC.sub("MAC", line[2:]))
        elif line.startswith("netopt "):
            d["netopt"] = json.loads(line[7:])
        elif " " in line:
            n, *v = line.split()
            d[n] = [int(x, 16) for x in v] if n.startswith("soft") else [float(x) if re.fullmatch(r"[\d.]+", x) else None for x in v]
    d["up"][0]
    return d, k


def wifi_ping(host):
    r = subprocess.run(["ping", "-n", "8", "-w", "1000", host], capture_output=True, text=True, errors="replace")
    t = sorted(int(x) for x in re.findall(r"time[=<](\d+)ms", r.stdout))
    return {"lost": 8 - len(t), "med": t[len(t) // 2] if t else None, "max": t[-1] if t else None}


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--until", required=True)
    a.add_argument("--out", default=str(HERE / "watch"))
    a.add_argument("--record-only", action="store_true", help="note events, stop only when the router is gone for 30 min")
    a.add_argument("--resets", type=int, default=6)
    a.add_argument("--router", required=True)
    a.add_argument("--gateway", required=True, type=ipaddress.IPv4Address)
    a = a.parse_args()
    a.gateway = str(a.gateway)
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", a.router):
        raise SystemExit("Invalid SSH alias")
    SSH.append(a.router)
    now = dt.datetime.now()
    end = dt.datetime.combine(now.date(), dt.time.fromisoformat(a.until))
    out = Path(a.out)
    out.mkdir(exist_ok=True)
    data, kern = out / "samples.jsonl", out / "kernel.log"
    if hasattr(ctypes, "windll"):       # no idle sleep while this runs; ends with the process
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    rows = [json.loads(x) for x in data.read_text().splitlines()] if data.exists() else []
    last = rows[-1]["up"][0] if rows else 0
    prev_up, fails, off, resets = last, 0, 0, collections.deque()
    why = "end time reached"
    while dt.datetime.now() < end:
        t0 = time.time()
        try:
            d, k = sample(last)
        except (OSError, KeyError, ValueError, subprocess.TimeoutExpired) as e:
            fails += 1
            print(f"{dt.datetime.now():%H:%M} no answer ({type(e).__name__})", flush=True)
            if fails >= (30 if a.record_only else 10):
                why = f"router unreachable for {fails} tries"
                break
            time.sleep(max(0, 60 - (time.time() - t0)))
            continue
        fails = 0
        if d["up"][0] < last:
            try:
                d, k = sample(0)
            except (OSError, KeyError, ValueError, subprocess.TimeoutExpired):
                k = []
        d["t"], d["wifi"] = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}", wifi_ping(a.gateway)
        up = d["up"][0]
        d["resets"] = sum(bool(RESET.search(x)) for x in k)
        with data.open("a", encoding="utf-8") as f:
            f.write(json.dumps(d) + "\n")
        with kern.open("a", encoding="utf-8") as f:
            f.writelines(x + "\n" for x in k)
        first, last = last == 0, up
        fault = [x for x in k if FAULT.search(x)]
        if not first:
            resets += [up] * d["resets"]
        while resets and up - resets[0] > 600:
            resets.popleft()
        o = d.get("netopt", {})
        off = off + 1 if o.get("mode") == "balanced" and not o.get("active") else 0
        if up < prev_up:
            why = f"router restarted (uptime {up:.0f} s)"
        elif fault and not first:
            why = "kernel fault: " + fault[0][:160]
        elif d["mem"][0] < 30000:
            why = f"low memory: {d['mem'][0]:.0f} kB"
        elif d["ready"][0] != 1:
            why = "radios not ready"
        elif len(resets) >= a.resets:
            why = f"5 GHz radio reset {len(resets)} times in 10 minutes"
        elif off >= 3:
            why = "acceleration wanted but not active for 3 minutes"
        else:
            why = ""
        prev_up = up
        if why and not a.record_only:
            break
        if why:
            print(f"{dt.datetime.now():%H:%M} noted: {why}", flush=True)
        why = "end time reached"
        time.sleep(max(0, 60 - (time.time() - t0)))
    print(f"{dt.datetime.now():%H:%M} STOP: {why}")


if __name__ == "__main__":
    sys.exit(main())
