$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
function Invoke-BuildPython {
    & $python @args
    if ($LASTEXITCODE -ne 0) { throw "Python failed with exit code $LASTEXITCODE" }
}
Invoke-BuildPython -m unittest discover -s tests -v
Invoke-BuildPython tools/notices.py
Invoke-BuildPython -m PyInstaller --noconfirm --clean --noupx --onefile --windowed --name QuantumAmbientDirect --icon src/headset.ico --add-data 'src/headset.ico:.' --add-data 'build/NOTICES.txt:.' --add-data 'LICENSE:.' --hidden-import comtypes.stream --hidden-import pycaw.pycaw src/app.py
$exe = Join-Path $PSScriptRoot 'dist\QuantumAmbientDirect.exe'
$test = Start-Process -FilePath $exe -ArgumentList '--smoke' -WindowStyle Hidden -PassThru
if (-not $test.WaitForExit(30000) -or $test.ExitCode -ne 0) { throw 'Tray smoke test failed' }
$hash = (Get-FileHash $exe -Algorithm SHA256).Hash.ToLowerInvariant()
"$hash  QuantumAmbientDirect.exe" | Set-Content dist/SHA256SUMS.txt -Encoding ascii
Write-Output "Built $exe ($hash)"
