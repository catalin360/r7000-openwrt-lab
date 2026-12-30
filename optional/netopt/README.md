# Performance for LuCI

This optional service adds **Network → Performance** to the existing dual-radio R7000 lab setup. The switch starts off. Turning it on persists the Balanced profile across restarts. Allow up to five seconds for each change. There is no confirmation countdown.

Balanced uses a software flowtable for eligible forwarded TCP and UDP traffic and sets the WAN RX queue mask to 2 (CPU 1). The service checks the firewall and packet steering every five seconds. Turning it off removes its own rule and table and restores the saved mask if it changed one. It leaves IRQ affinity alone.

## Before installation

Use a wired management connection. Check the existing firewall and traffic shaping policy. Accelerated flows can bypass SQM, accounting and subsequent firewall checks. Leave this off if you rely on those features. Avoid running two flowtable managers. Disable the standard LuCI flow offloading options before enabling this profile. No Broadcom CTF module is required.

Copy this directory into a private directory on the router. Run these commands there as root. The installer checks the board, kernel 6.12.122, existing dual-band loader, radio readiness, kernel modules and ucode compilation. Installation and removal restart rpcd, so sign in again.

```sh
sh install.sh --check
sh install.sh --install
sh /opt/r7000/netopt.sh status
```

Turn on the profile in LuCI. Check that the status shows balanced, active, ready, no conflict and a WAN mask of 2. Compare the number of accelerated connections during a routed transfer with the idle count.

```sh
grep -c OFFLOAD /proc/net/nf_conntrack
```

Turn off the profile before enabling the stock flowtable. To remove the add-on, run `sh install.sh --remove` from the same package directory. The offline checks run with `python3 test_package.py` and a POSIX shell. They use mocked nft, uci and fw4 commands.
