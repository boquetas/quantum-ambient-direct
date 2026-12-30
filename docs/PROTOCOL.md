# Protocol and evidence

## What we know

The test headset lowered media substantially in stock TalkThru. This also happened on a Bluetooth phone with the USB dongle removed. The Windows master sliders did not move during manual switching. These observations rule out a Windows master-volume change as a necessary cause. They do not identify the exact stage responsible for attenuation.

The app applies the observed ambient filter through the installed manufacturer SDK. It does not increase media volume, modify firmware, open an audio input, change equalization or disable output protection.

## Compatibility gate

The tested installation had QuantumENGINE 2.9.4 and QuantumServer 2.0.0.5. The public app checks this local file before SDK activation.

~~~text
C:\Program Files\JBL\QuantumENGINE\AirohaHidCoreLib.dll
SHA-256 58f932148d1c2e50ae4140bc404132425e8f8df5d44967324fd0e63b8f2008f4
~~~

The digest identifies the tested SDK build. A DLL update can change the native calling convention even when the file name is the same. Never replace the file with a copy from an unknown source. A compatibility report should include software versions and the digest only.

~~~powershell
Get-FileHash 'C:\Program Files\JBL\QuantumENGINE\AirohaHidCoreLib.dll' -Algorithm SHA256
~~~

The app requires exactly one matching Windows HID collection. Windows exposed Game on MI_00, Chat on MI_02 and HID on MI_05. The FF13 collection has usage 1. The FF99 and telephony collections are not command targets. The code checks the tested report layout before reading settings.

## Readback and control

| Report | Observed use |
| --- | --- |
| Interrupt 02 | New noise-control state, also emitted after software changes |
| Feature 45 | 00 Off, 01 ANC, 02 TalkThru |
| Feature 46 | App sends only 00 to return to Off when the microphone is inactive |
| Feature 51 | Four firmware triplets, raw payload 00 03 03 / 00 00 03 / 00 06 02 / 00 03 03 |
| Feature 5C | Boom sidetone, required to be zero |
| Feature 67 | Mic activity. Accept 0 and 1, reject unknown values. The previous zero-only check blocked direct activation during calls and left the physical button in stock TalkThru. A muted boom is not proof of its physical position. |
| Feature 68 | Wireless link, required to be one |

JBL displays each firmware triplet in reverse byte order. The application compares the original bytes. The SDK initialization structure is 56 bytes, the result callback structure is 1056 bytes and the settings structure is 24 bytes on the tested x64 ABI. Initialization targets the headset via the dongle. The public wrapper only uses initialization, a temporary mode request and handle closure. It checks the gain acknowledgment in the SDK log callback and discards the text. No device paths or serial numbers are stored.

| Field observed during development | Off | Stock TalkThru |
| --- | --- | --- |
| HID 45 | 00 | 02 |
| Airoha 0901 module 0005 data | 00 00 00 | 09 00 00 |
| Airoha 0901 module 0007 data | 9C FF | 9C FF |
| Decoded SDK settings | 0, 0, 0.0, −1.0 | 4, 0, 0.0, −1.0 |

The signed value −100 corresponds to −1.0 in the SDK. It did not vary with the media drop. The active SDK index 4 maps to filter 09. The application defaults to this tuple, with the save flag cleared. Users can change the last field within the tested list. It never writes arbitrary report numbers. No independent media attenuation control has been identified.

## Button handling

The event is a state notification. The app cannot intercept the switch before the headset applies it. After a new transition from Off or ANC to 02, it confirms the current state, checks the two Windows endpoint volumes and validates the hardware. It initializes the SDK, verifies the conditions again, requests Off, verifies that transition and requests the direct filter. Manual activation begins in Off and skips the intermediate mode change. The worker samples the current state again before processing queued notifications. Echoes of its own transition should not trigger another conversion. It does not convert an already active mode on initial connection.

The SDK occasionally times out even though HID returns 02. An SDK acknowledgment and a mode readback are separate evidence. Neither measures the music reaching the ear. Lower playback before retrying or leaving the mode. If an operation is interrupted, use the physical controls to verify the current mode.

## Validation and open questions

The development build was tested with one 2088 dongle and one headset. The release is a smaller English implementation of that control path. Automated checks on simulated devices cover the command sequence, cancellations, wrong reports, missing outputs and event echoes. The public executable was checked for tray startup and device identification. Listening results below refer to the development build.

* **Bluetooth** — the listener reported ambient sound without a noticeable level drop in two trials with the phone playing, the dongle connected and Windows outputs muted. One trial had an SDK timeout and one had an acknowledgment.
* **Windows Game** — the listener heard a video at the same perceived volume with external sound active. The Windows Game and Chat sliders were at 15%. Game carried playback and Chat was silent.
* **Button** — the development helper detected 02, transitioned through Off and received a successful SDK response. The listener confirmed ambient sound and normal media. ANC and Off were subsequently observed.
* **Gain** — an experimental 0 dB request was read back successfully. The listener reported little difference. Restoring settings required another SDK connection during one trial. The default remains −1 dB.
* **Other modes** — the shared JBL enumeration includes Ambient Aware. Two tests of that selection on the 910 returned Off. It is not offered here.

No calibrated acoustic measurement, long-term reliability study, simultaneous phone and Game listening test, Chat-only validation or cross-model validation has been completed. The stock and direct paths both report 02. The precise reason they can sound different is unresolved.

## References

* [sidmax7/QuantumEngine, reference revision](https://github.com/sidmax7/QuantumEngine/tree/4a1009bb1da21cd0fbac9f0d9bc4b3daba4f39bf/quantum-linux/crates/jbl-quantum/src) — HID report names, readback conventions and model identifiers. See protocol.rs, probe.rs, hidraw.rs and lib.rs. Upstream offers MIT or Apache-2.0. This repository does not redistribute its source.
* [JBL support for the Quantum 910 controls](https://support.jbl.com/howto/jbl-quantum-910-wireless-how-can-i-switch-between-active-noise-cancellation-smart-ambient-talkthru-and-ambient-aware-and-off-us/000036959.html) — physical noise control.
* [PearPair notes on another Airoha implementation](https://github.com/mlaify/PearPair/blob/main/docs/fairbuds/PROTOCOL.md) — contextual comparison for module numbers and gain encoding. The 910 readings above came from the tested headset.


## Independent mix controls in v0.2.0

Ambient gain uses the existing filter 09 and the final double in the settings structure. The SDK acknowledged −12, −6, −3, −1 and 0 dB on the test device. One −6 dB acknowledgment arrived late. These are command observations, not measured acoustic levels. There is no positive gain or arbitrary command entry. The app checks for the requested signed little-endian value in the SDK reply before reporting the gain as confirmed.

Game and Chat control the endpoint master levels through Windows Core Audio. On the test PC, with both endpoints temporarily muted for measurement, −6 / −3 dB moved Game from −24.0037 to −30.0037 dB and Chat from −28.1888 to −31.1888 dB. A change to −12 / −9 dB produced −36.0037 / −37.1888 dB. Both original slider positions (20% / 15%) were restored. The app itself never mutes playback. Volume limits and rounding depend on the driver.

The worker compares actual endpoint readback to the last level it applied. An observed external change ends management for that endpoint until the session ends. This is a sampled check, not an atomic lock. The app makes no promises about simultaneous mixer writes. It does not restore stale saved volumes after a crash. Preferences contain only the desired offsets, never previous volume snapshots.

## Active boom microphone in v0.3.1

Earlier versions rejected feature 67 value 01 before applying direct ambient. A physical button press could therefore leave stock TalkThru running even with both Windows endpoints at low levels.

During a 20-second test with the microphone active, mode 02 and the requested gain were confirmed. Feature 46 with payload 00 did not return this unit to Off. With an active microphone the app now uses the temporary SDK Off tuple (0, 0, 0, -1) with persistence disabled. It verifies mode 00 before proceeding, including when switching from stock TalkThru. The second test confirmed mode 02 and then mode 00 with the microphone still active, but lacked the gain acknowledgement. Mode readback alone cannot establish the audible mix or whether a remote caller hears the microphone.

In a separate listening test with Game and Chat at 15%, the wearer reported hearing both the call and the room while the other person could hear the wearer. This observation covers one headset and call setup.

## Playback volume in v0.3.2

The previous 20% threshold was an application precaution. Activation now checks for both Windows outputs regardless of their slider positions. The mixer also applies profile offsets above the former threshold. Music and surroundings leaves both playback sliders unchanged. The headset can still briefly reduce playback when its physical button enters stock TalkThru.

Automated tests simulate output levels including 56% and 100%. They cover activation eligibility, preservation of full volume with the default profile, profile attenuation, restoration and manual changes. These tests do not measure acoustic output.
