# Routed Wi-Fi lab tools

These tests change live packet processing. Use an isolated R7000 lab and a wired recovery path. Disable the Performance profile and any other flowtable first. Keep other clients idle. Do not use the test scripts while changing firewall or network settings. Use a preconfigured SSH alias with a verified host key, root access and key authentication. No credentials or host inventory are supplied.

For a Windows Wi-Fi client, start an iPerf3 server on a wired machine upstream of the WAN. Use its actual IPv4 address in place of the documentation address below. The router needs nft, setsid, ethtool and the tested interface layout. The client needs Python 3, OpenSSH and iperf3 in PATH.

```sh
python bench.py --router lab-router --server 192.0.2.1 --profiles base,flow-rps,fw4-rps --rounds 3
```

The runner uploads sample.sh and trial.sh into /tmp/net-opt. It uses four TCP streams, 30 seconds each way, rotates profile order and saves complete pairs locally. Each trial arms a router-side timer before changing settings and attempts immediate rollback after the pair. Check for reverted status after each pair. The server-specific profiles assume a routed LAN to WAN path. The fw4-rps profile affects **all eligible routed TCP and UDP traffic**. Accelerated connections can bypass shaping, accounting and later firewall checks.

- base keeps baseline settings.
- flow-rps pins WAN receive processing to CPU 1 with test server offload.
- flow-irq moves the 5 GHz interrupt to CPU 1 instead.
- flow-irq-rps5 adds 5 GHz receive processing on CPU 0.
- fw4-rps uses the global software profile with WAN RPS.

For separate observation, run `python watch.py --router lab-router --gateway 192.0.2.2 --until 20:00` with the actual LAN gateway. The Windows watcher polls once per minute and pings the gateway and a public resolver. Keep the output private. Kernel logs can identify devices even after MAC address masking.

The optional exclude-test.sh experiment changes the active Performance rule for one IPv4 client during a sequence of downloads. The check action briefly changes and restores the live rule. The restore action returns to global acceleration. Use only on an isolated test device with the matching rule. Keep the script on the router until its recovery timer expires.

Offline checks run with `python test_offline.py` from this directory. They simulate the router and test timer recovery, failed rule installation and result parsing.

The separate Windows Git Bash script `sh dl.sh down 8` or `sh dl.sh up 8` makes four simultaneous HTTP transfers to the Cloudflare speed test service. These consume real internet bandwidth. The upload uses generated zeroes.
