# R7000 lab notes

## Measurement setup

A wired Gigabit Ethernet computer and one 5 GHz Wi-Fi client exchanged four parallel TCP streams with iPerf3. Each direction ran separately for 60 seconds. Rates below are receiver averages in decimal Mbit/s. Download means traffic toward the wireless client. The client used one spatial stream and reported up to 433 Mbit/s PHY rate at 80 MHz. These are local network transfers on the earlier ring-allocation build.

| Path and setting | Download | Upload |
| --- | ---: | ---: |
| Routed between two subnets with NAT | 239 | 323 |
| Same bridge | 301 | 340 |
| Bridge with frameburst | 325 | 336 |
| Bridge with frameburst and LAN port RPS on both CPUs | 338 | 338 |

The 5 GHz IRQ ran on CPU1 and its receive queue steered packets to CPU0. Enabling RPS on the wired LAN port reduced mean CPU0 usage during download from 94.9% to 83.9%. Overall CPU usage rose from 67.5% to 76.4%. These single runs include radio variability. CPU assignments and interface names can change across boots.

## Unresolved reboot

The driver reported 503 cumulative TX errors and 503 txnobuf events, up from 144 before the RPS series. That interval included multiple short trials and an aborted transfer. The data cannot attribute those 359 events to one setting. The last direct DMA sample showed no recorded mapping failures. This narrow counter does not cover every code path.

An SSH session ended while reading advanced statistics. The last visible query was pktq_stats. A second query, dump ampdu, had been queued. The remote kernel log stopped without a panic trace. The next boot had no accessible persistent crash log. Neither query has been isolated as the cause. Avoid repeating these queries on a working network. Capture serial output across reset before attempting to reproduce the fault.

## Diagnostic build

Read the following files as root on a lab system with the instrumented module loaded. Both reports are cumulative since module load.

```sh
cat /sys/module/wl/parameters/lab_tx
cat /sys/module/wl/parameters/lab_dma
```

The TX report counts three descriptor failure exits in vendor/shared/hnddma.c. The fields tx32_fast, tx64_raw and tx64_fast are shared across radios. They do not measure free memory or queue occupancy. Keep one radio active and record before/after differences alongside the driver's standard counters. A rise in txnobuf with flat descriptor counters warrants investigation higher in the transmit path.

The original settings were automatic MPDU count, release limit 64, AMPDU TX/RX enabled, RTS enabled and AMSDU enabled with two subframes. Keep these fixed for a baseline. Change one parameter per run and record channel width, direction, retries, counter deltas and CPU use. Discard interrupted runs. Keep IRQ placement and client position fixed.
