# Build and verify on Windows

## Verify a download

Download QuantumAmbientDirect.exe and SHA256SUMS.txt from the same release. Open PowerShell in the folder containing both files.

~~~powershell
$expected = (Get-Content .\SHA256SUMS.txt -Raw).Split(' ')[0]
$actual = (Get-FileHash .\QuantumAmbientDirect.exe -Algorithm SHA256).Hash
if ($actual -ne $expected) { throw 'Checksum mismatch' }
~~~

This compares the file with the publisher's uploaded asset. It does not authenticate the publisher. This release has no Windows code-signing certificate. Inspect the source and build locally if needed.

## Build from a clean checkout

Use a native Windows 11 x64 desktop with Git and 64-bit CPython 3.14. The first release used Python 3.14.7 and PyInstaller 6.22.3. No headset, JBL SDK, admin account, GitHub token or signing key is needed to build. Dependency installation downloads public Python wheels.

~~~powershell
git clone https://github.com/boquetas/quantum-ambient-direct.git
Set-Location quantum-ambient-direct
git checkout v0.3.0
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt
.\build.ps1
~~~

If your organization restricts scripts, use an approved development environment. The steps are in [build.ps1](../build.ps1). The script runs unit tests, collects notices from the interpreter and wheels, packages a single windowed executable and runs a tray smoke test with its device worker disabled. It then writes the checksum. Leave the Windows desktop session available for the notification icon.

| Output | Purpose |
| --- | --- |
| dist/QuantumAmbientDirect.exe | Portable Windows app, about 10 MiB |
| dist/SHA256SUMS.txt | SHA-256 of this specific build |
| build/NOTICES.txt | Third-party redistribution notices, also embedded in the EXE |

Independent builds can produce different checksums. Compare each binary to the checksum generated alongside it.

## Development

~~~powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe src/app.py --smoke
.\.venv\Scripts\python.exe src/app.py --check
.\.venv\Scripts\python.exe src/app.py
~~~

The tests use simulated devices. The smoke test creates and closes the tray icon. The read-only check opens the dongle, checks the HID descriptor, reads firmware and connection state, hashes the installed SDK file and checks the Windows playback devices. It sends no setting commands. The final command runs the app. Startup registration is available only in the packaged version.

| Flag | Behavior |
| --- | --- |
| --check | Display diagnostics and exit |
| --check --silent | Exit 0 for matching hardware, firmware and DLL, or 2 for an error. Volume warnings are advisory here. Activation always checks the levels again. |
| --watch | Start immediately with button monitoring enabled |
| --smoke | Test tray initialization and exit without device access |

For a windowed build, wait for the executable when checking exit codes.

~~~powershell
$p = Start-Process .\dist\QuantumAmbientDirect.exe -ArgumentList '--check --silent' -Wait -PassThru
$p.ExitCode
~~~

## Release checklist

1. Build on a clean Windows desktop, review the tests, then run the packaged read-only check with the headset connected.
2. Inspect the archive with `.\.venv\Scripts\pyi-archive_viewer.exe -l dist/QuantumAmbientDirect.exe`. Exclude vendor DLLs, traces, device identifiers, editor settings and local configuration.
3. Review the staged diff and scan the source and Git history for secrets. Do not publish local SDK logs.
4. Tag the reviewed commit. Attach the EXE, notices and matching checksum to a GitHub release. Compare the downloaded asset with the local checksum.
5. For new hardware, collect read-only evidence before considering any additional write path. Keep compatibility checks in place. Do not publish firmware, DLLs or personally identifying logs.
