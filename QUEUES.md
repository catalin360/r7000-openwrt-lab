# Software queue diagnostics

Apply patch 05 after 01 through 04, then rebuild the module against the matching kernel. Keep a working wired recovery path. Avoid live module removal on this experimental driver.

Read the following files as root before and after each transfer.

```sh
cat /sys/module/wl/parameters/lab_queues
cat /sys/module/wl/parameters/lab_tx
```

Compare these snapshots with the vendor counters and authorized station list for each radio. Record router uptime with each sample.

- The interface rows count netdev handoffs, missing callbacks, XID filtering, copy and wrapper failures, non-OK transmit returns and stop/wake transitions. Global allocation failures appear under `other`.
- Each slot tracks a software queue observed in the shared packet queue helpers. The table uses 32 fixed slots. `untracked` counts operations that could not obtain a slot. Addresses stay inside the driver. Memory reuse can combine multiple lifetimes in one slot. A slot alone cannot identify a radio or station.
- `depth` records the most recent observed depth. `peak` is cumulative. `full` and `prec_full` count successful insertions reaching the queue and precedence limits respectively. Neither counts rejected packets. Compare normal and head insertions with removals, tail removals, flushes and deletes.
- Counts are sampled independently, can wrap and reset on module reload. Internal paths in the proprietary object may bypass the hooks. Instrumentation adds work in the packet path.

## Station transitions

The vendor object references AMPDU cleanup from `wlc_scb_disassoc_cleanup`. The queue cleanup routine `wlc_txq_scb_free_notify` references dequeue, requeue and packet free operations. Static call sites cannot prove execution during a particular transition. A device can use different randomized addresses on different SSIDs. Never evict a station based solely on a shared DHCP hostname.

## Single-device RAM trial

Both APs came up with RO/4 on the lab R7000. The 2.4 GHz AP used channel 6 at 20 MHz. Four parallel TCP streams ran across the LAN bridge.

| Direction | Frameburst | Duration | Receiver Mbps |
| --- | --- | --- | --- |
| Ethernet to phone | Off | 20 s | 41.8 |
| Phone to Ethernet | Off | 20 s | 53.9 |
| Ethernet to phone | On | 3 x 15 s | 43.8, 44.1, 43.3 |

Frameburst was restored to off. Different run lengths and a single baseline limit the comparison. Two TX failures appeared during the reverse transfer. The earlier `txnobuf` burst did not recur. No descriptor shortages, tracked allocation failures or untracked queue events appeared during traffic.

One queue peaked at 1,380 of 65,535 and another at 320 of 512. A single-entry queue reached capacity once. All observed depths returned to zero after the transfers. The first queue recorded 20,424 tail removals during the reverse transfer. A tail removal alone does not establish a packet loss. Confirm the calling path before changing queue limits.

The new authorization on 5 GHz first appeared at uptime 267.03 s. The old 2.4 GHz entry disappeared by 298.16 s. During the final ten samples the old radio added six retries and one TX failure per sample. This matched the earlier transition's totals of 60 retries and ten failures, although that entry had persisted for about 55 s. The configured `scb_timeout` was 60 s. These two observations do not establish a fixed removal delay.

The old station disappeared from both the authorized and associated lists. A subsequent station query for its old address returned BCME -21. The 5 GHz station remained authorized. There was no repeat of the AMPDU watchdog warning and no persistent observed backlog. The cause of the earlier warning remains open. Leave station aging and queue sizes unchanged until a failure is captured with these counters active.

At 5 h 49 min uptime the diagnostic module was still loaded. All observed depths and both txnobuf counts were zero. Each radio reported 23 txnoassoc and 23 txerror events. Sampling was interrupted by a wired disconnect, so these events cannot be attributed to the band change.

## Host smoke test

From the patched upstream tree, set `patches` to the absolute path of this patch repository. The test exercises the accounting with single-threaded host substitutes for kernel atomics. It cannot verify kernel concurrency or the binary component.

```sh
set -eu
tmp=$(mktemp -d)
trap 'rm -f "$tmp/queue-impl.inc" "$tmp/queue-test" && rmdir "$tmp"' EXIT
sed -n '/^struct lab_queue {/,/^static int lab_queues_get/{ /^static int lab_queues_get/!p; }' wl_shadow_debug.c > "$tmp/queue-impl.inc"
cc -std=gnu11 -I. -I"$tmp" "$patches/queue-test.c" -o "$tmp/queue-test"
"$tmp/queue-test"
```
