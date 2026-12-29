# PS4 Wake Shadow

Experimental, opt-in diagnostics for the R7000 lab on Linux 6.12.122. This directory is separate from the Beta 1 install path. Wake Shadow observes the existing PS3b watchdog. It never grants extra time or fabricates progress. The combined lab source **includes** the pre-existing PS3b grace rule and buffered telemetry.

## What it measures

The observer samples the TID 0 session at watchdog entry (W) and immediately before the watchdog sends DELBA reason 39 (V). A potential match requires an observed sleeping-to-active transition, a single outstanding frame, an unchanged window, a matching live session and wake dequeue within five ticks, plus the timing, progress and BAR guards in ba.c. Five ticks at 100 Hz is a screening window of about 50 ms. It is not a delay applied to the watchdog.

Read the root-only ps4_wake parameter under /sys/module/wl/parameters. The header includes checks, candidates, delba0, linked, late_ack and hz. The last 24 records contain tick, epoch, session generation, frame cookie, observed wake and ACK ticks, watchdog entry tick, window and sequence fields, pending count, operation, match flag, power state, progress, dead count and BAR state. Counters are cumulative. Tick arithmetic is unsigned modulo 2^32.

* checks counts transitions that passed the initial pending and dead checks. candidates is the stricter subset.
* delba0 counts observed TID 0 calls at this specific site. linked counts calls associated with a matching W observation. late_ack counts a linked ACK hook observed after selection and before V.
* A candidate is not proof of an unnecessary recovery. Polling, table collisions, session teardown, untracked normal ACK paths and missing identities can limit coverage. Wake dequeue is an observation of software queue activity. A free without an ACK hook does not prove loss.

## Offline build and checks

This is research source, not a standalone installation kit. Supply a lawfully obtained matching local base.ko for this lab, including its earlier changes. The exact required SHA-256 is checked in hooks.py. A different module requires a fresh ABI and call-site review. Do not disable assertions. No vendor object, generated assembly, flash image, credentials or hardware capture is included.

Use Python 3 with pyelftools and unicorn, plus the matching configured OpenWrt ARM kernel build tree and cross compiler. Set K to that tree and CROSS_COMPILE to the full toolchain prefix. Work in a private copy of this directory.

```sh
python3 -B hooks.py
make -C "$K" M="$PWD" ARCH=arm CROSS_COMPILE="$CROSS_COMPILE" ba.o entry.o
"${CROSS_COMPILE}ld" -EL -r -o linked.ko base.ko entry.o ba.o
python3 -B hooks.py link
python3 -B test_wake.py
python3 -B test_buffered.py
python3 -B test_ps3.py
"${CROSS_COMPILE}gcc" -mcpu=cortex-a9 -mfloat-abi=soft -Os -Wall -Wextra -Werror -std=c11 -s collector.c -o collector-arm
```

The intermediate linked.ko has unresolved return placeholders. Never load it. The packer reads displaced instructions from the local input. The final output is wl.ko. A known wchar_t size warning remains at link time. The emulator stubs external kernel operations and does not model real locking or radio behavior. The tests cover the call-site registers, synthetic wake and ACK ordering, tick wrap, session reuse, buffered export and the existing watchdog behavior. No live unloading or deployment is automated here.

## Buffered reader

Use one collector in a private /tmp/ba3mon directory with a fresh nonzero ps4_epoch, the legacy text gate off and no competing collector. The collector reads binary banks and writes status, rows4, expiry4, shadow4 and rotating event files. Read ps4_wake separately. Its in-kernel ring is independent of the collector. Keep all records private. The host collector can be tested using a native C11 build with the --test option in a development environment.
