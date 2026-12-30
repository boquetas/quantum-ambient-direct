# Quantum Ambient Direct

**Hear the room while music keeps playing on a JBL Quantum 910 Wireless.** This unofficial Windows tray app uses the headset’s external microphones with the boom raised. It can also listen for the physical TalkThru button. No console, audio loopback, microphone recording or firmware patch is needed.

[Download the Windows x64 executable](https://github.com/boquetas/quantum-ambient-direct/releases/latest/download/QuantumAmbientDirect.exe) · [Release notes and checksum](https://github.com/boquetas/quantum-ambient-direct/releases/latest) · [Protocol and evidence](docs/PROTOCOL.md) · [Build guide](docs/BUILD.md)

> **Experimental, tested on one headset.** Stock TalkThru made music nearly inaudible on that unit. Activating the ambient filter directly let the listener hear people in another room without a noticeable drop in media volume. This is a listening result, not a calibrated measurement or a guarantee for other units.

## Before you download

| Component | Supported configuration for v0.1.0 |
| --- | --- |
| PC | Windows 11 x64. Keep the PC awake and signed in. |
| Headset | JBL Quantum 910 Wireless, powered on and linked to its original 2.4 GHz USB dongle |
| USB | 0ECB:2088, interface 5, vendor page FF13, usage 1 |
| Firmware | Four reported components in JBL display order, 3.3.0 / 3.0.0 / 2.6.0 / 3.3.0 |
| JBL software | Install [JBL QuantumENGINE](https://www.jbl.com/quantum.html) separately in its default location. The exact Airoha library checked by the app is listed in the [compatibility notes](docs/PROTOCOL.md#compatibility-gate). |
| Tested playback | JBL Game on Windows, and Bluetooth music from a phone while the dongle remained connected |

The executable includes Python. It does **not** include JBL software. The main QuantumENGINE window can be closed. The JBL background services were still running during tests. A phone alone cannot run this utility. Other firmware, dongle 209C, 910P and 910X are outside this release's allowlist.

## First use

1. Download **QuantumAmbientDirect.exe** from Releases and put it somewhere permanent. The build is unsigned. [Verify the checksum](docs/BUILD.md#verify-a-download) before running it. If your system blocks it, review the source or build locally.
2. Pause playback. Raise the microphone boom, disable sidetone and start with ANC and TalkThru off. In the Windows volume mixer, mute or lower **both JBL Game and JBL Chat** to 20% or less. Start at 15%. Keep phone volume low too.
3. Launch the executable. Dismiss the tips, then look for the headphone icon near the clock, including inside the hidden icons menu. Click it and select **Read-only check**.
4. Select **Activate ambient**. Wait for the status at the top of the menu. Start quiet playback. Listen to someone speaking at a normal distance.
5. Pause playback before selecting **Turn off ambient**. If the device stops responding, use its physical controls and verify the mode before resuming.

**Do not turn up the volume to compensate for a temporary dip.** Leaving stock TalkThru can restore the full media level suddenly. This app checks Windows levels at activation only. It cannot check phone volume or predict sound pressure at your ears. It never sets host volume or disables a limiter.

## Use the headset button

Select **Watch TalkThru button** in the tray. Enter TalkThru with the physical button as usual. The headset applies stock TalkThru first. The PC detects the change, briefly switches to Off, then requests the direct filter. Allow a few seconds. A brief change in volume is possible. Use the same physical controls to leave TalkThru. ANC and Off are respected.

Select **Start with Windows and watch button** to opt into monitoring at sign-in. This stores one command pointing to the current executable in your user account. Uncheck it before moving or deleting the file. **Watch TalkThru button** controls this session. **Exit** closes the helper and leaves the headset in its current mode.

The dongle reports a mode change, not the source of the change. Selecting TalkThru inside JBL software can also trigger automation. Do not run competing headset utilities during a test or firmware update.

## How it works

~~~mermaid
flowchart TD
    A[Physical TalkThru button] --> B[Native TalkThru event]
    B --> C{Monitoring enabled and new transition?}
    C -->|No| D[Leave current mode alone]
    C -->|Yes| E[Check device, firmware, SDK, boom and levels]
    M[Manual activation from Off] --> E
    E -->|Check failed| D
    E -->|Button path| F[Return to Off and confirm]
    F --> G[Recheck state and volume]
    E -->|Manual path| G
    G -->|Pass| H[Request temporary filter 09 at minus 1 dB]
    G -->|Fail| D
    H --> I[Check mode and SDK response]
    I --> J[Show tray status and ignore echoed transitions]
~~~

The app sends control requests only. Music still travels through the original Windows or Bluetooth audio path. There is no independent Bluetooth volume slider or proven media attenuation setting. See [the engineering notes](docs/PROTOCOL.md) for what the tests establish.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| No icon | Expand hidden icons. A second instance will not run. |
| Button does nothing | Enable monitoring, leave TalkThru and enter it again. Starting the app in TalkThru deliberately does nothing. |
| Check firmware, boom, sidetone and volume | Run the read-only check, raise the boom and turn off sidetone. Both Windows playback devices must be present. Renamed or localized endpoints may not match. |
| Unverified library or firmware | Leave the guard in place. Report the versions in a compatibility issue. Do not download replacement DLLs from third parties. |
| Mode 02 detected, SDK unconfirmed | The mode changed but the SDK did not confirm the entire operation. Pause media, return to Off and retry. Never compensate with a volume boost. |
| Ambient sound is weak | The release uses the tested −1 dB setting. It does not isolate voices from other room noise. |
| Removing the app | Disable startup, turn ambient off, exit, then delete the executable. No driver is installed by this app. |

## Privacy, support and licensing

The app has no account, analytics, update client or audio capture. It passes the selected HID path and serial to the installed SDK locally. It does not persist identifiers or raw SDK logs. JBL software has its own behavior and privacy terms. [Report an issue](https://github.com/boquetas/quantum-ambient-direct/issues) with the model, versions, input route and tray status. Please omit serial numbers, personal paths and raw captures.

Anyone can use, inspect, modify and share this project under the [MIT license](LICENSE). Compatibility is limited to the hardware above. Thanks to [sidmax7/QuantumEngine](https://github.com/sidmax7/QuantumEngine) for the public HID research. This is an independent Python implementation. JBL, Harman and Airoha are not affiliated with this project. Their software and trademarks remain their own.
