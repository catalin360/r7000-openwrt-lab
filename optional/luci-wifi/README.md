# Dual-band Wi-Fi settings for the original Netgear R7000

This optional LuCI page replaces the Beta 1 RO/4 startup scripts. It requires a working dual-band installation on the tested OpenWrt build, LuCI, rpcd with ucode support, and HTTPS management. Use only where the RO regulatory settings are appropriate. It does not install firmware or the Broadcom module.

## Installation

Keep wired recovery available. Back up the private settings securely. Copy this directory to a private temporary directory on the router, change into it and run `sh install.sh` as root. The installer checks the original Beta 1 script hashes and refuses modified or already upgraded installations. It prints a backup directory and restarts rpcd. You may need to sign in again. It does not reboot the router.

To undo the installation before changing settings, run `sh restore.sh` in the printed backup directory. This restores code only. Never revert the loader while a settings trial is pending.

## Network → Wireless

- Clear **Sync both bands** for separate names and WPA2 passwords. Enabling it copies the 5 GHz credentials to 2.4 GHz on save. Blank passwords keep the respective stored values. Different passwords require different names.
- Set channel, width, transmit power (5–10 dBm) and AMPDU TID 6 independently. Keep TID 6 enabled on 5 GHz for the tested SSH workaround. At least one band must stay enabled.
- **Reset radio defaults** edits the form and keeps credentials. **Save** stages settings for the next boot. **Save & reboot** saves before asking to restart. Deferring the reboot leaves the change pending.
- A failed radio startup triggers a recovery boot using the previous settings. A running radio with an incorrect password will pass startup checks. Keep a wired path available.
- Both radios share the LAN bridge. Separate credentials do not isolate clients. Restrict write access to trusted administrators, who can reveal saved passwords and reboot the router. Protect the private settings and their rollback copies.

## Tests

Run `node test_backend.mjs` with Node 22 or newer and `sh test_loader.sh` from this directory. The offline tests simulate ucode and hardware. On one R7000, both radios started with synchronized settings. Separate credentials survived a LuCI reload and a blank password save, then synchronization was verified. Client authentication after a split-profile reboot remains unverified.

## Second board check

A second original R7000 reported DE (E0/0) on both radios before initialization. The first boot guard stopped both radios. With both down, the driver accepted RO/4 and listed channel 6 at 20 MHz and channel 36 at 80 MHz. The updated loader recognizes this additional factory profile and still verifies RO/4, channel, width and transmit power. After a cold driver start on reboot, both WPA2 BSSes came up with the synchronized profile and 10 dBm. This check covers startup only. It does not establish multi-client stability or PPPoE performance.
