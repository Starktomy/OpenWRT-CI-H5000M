# Upstream synchronization — 2026-12-16

Reference snapshots:

- LianXia233/OpenWRT-CI-H5000M: `315ca12fdbede809e34a6fbfe33c2b9cd71e3fe8`.
- LianXia233/H5000M-CI-Qmodem: `c06a63cf8d64d9686c5af5b2b9dec889bd5a59a4`.
- LianXia233/OpenWRT-CI: `63c97070aa681c04c6b90be980927723ae1001ae`.
- OTA client: upstream 2.6.17, maintained in Starktomy/H5000M-OTA.

Applied changes:

- Detect and measure actual APT sources, including regional EC2 mirrors; replace their URIs while retaining the existing HTTP, throughput and cache-spike checks.
- Use the upstream FluxDown composite download action and checksum-verified rustup installer. Bound downloads and skip the optional full runner upgrade inside the environment initializer.
- Update MT5700 backend and service paths to `mt5700d` (current upstream 2.2.0). Keep the existing static binary validation and prebuilt installation mechanism.
- Generate Wi-Fi defaults through the source's native preset interface and a late first-boot UCI script. Enumerate existing radios/APs and keep STA interfaces intact. Preserve seed markers in sysupgrade backups so later upgrades keep user changes. Also honor the restored OTA keep_config flag when upgrading from older clients without markers, including when factory defaults change.
- Seed NTP servers and Beijing timezone from Config/OWRT-DEFAULT.txt; retain later user changes. Parse defaults without shell evaluation and give explicit workflow inputs precedence.
- Include architecture, workflow run ID and attempt in the immutable firmware identity.
- Omit the legacy proto-bonding request only when the selected source no longer provides it. Keep kmod-bonding and strict checks for all remaining requested packages.
- Add CI regression validation and support manual configuration-only verification of all three profiles.

Project-specific integration:

- Build QModem Next, Modem Pro and MT5700 with their existing fan selections. No AP3000M or x86 build entries, Samba4 or new proxy stacks.
- SDK builds on odd dates; open builds on even dates, at 05:00 Asia/Shanghai. Do not copy upstream's weekly build schedule.
- Retain three complete development releases per driver/profile, and permanent stable copies in H5000M-OTA.
- Keep existing firmware filenames so already-installed OTA clients continue to recognize new releases. The catalog, release retention and full build timestamps continue to use the existing contract; upstream architecture/date filename migration is intentionally not applied.
- Allow configuration preservation only for the same driver and modem profile. Keep board, SHA256 and sysupgrade validation.
- Keep SDK-specific mtwifi-cfg-ucode, BE5040 EEPROM fallback, serial console and HNAT adaptation.

Validation includes regression tests for APT source replacement, configuration precedence, first-boot Wi-Fi/NTP idempotence, actual SDK source fixtures, release rotation and OTA identity. Firmware boot and USB 5G throughput require device testing.
