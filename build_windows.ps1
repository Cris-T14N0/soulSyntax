$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$pythonCommand = $env:SOULSYNTAX_PYTHON
$pythonPrefixArgs = @()
if (-not $pythonCommand) {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        $pythonCommand = "py"
        $pythonPrefixArgs = @("-3.12")
    } else {
        $pythonCommand = "python"
    }
}

$buildPython = Join-Path $PSScriptRoot "build\venv\Scripts\python.exe"
if (-not (Test-Path $buildPython)) {
    & $pythonCommand @pythonPrefixArgs -m venv (Join-Path $PSScriptRoot "build\venv")
    if ($LASTEXITCODE -ne 0) {
        throw "Could not create the build environment. Install Python 3.12 and the py launcher."
    }
}

& $buildPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "Could not update pip." }

& $buildPython -m pip install textual pyinstaller
if ($LASTEXITCODE -ne 0) { throw "Could not install the build dependencies." }

& $buildPython -m PyInstaller `
    --clean `
    --noconfirm `
    --onefile `
    --console `
    --name soulSyntax `
    --collect-all textual `
    --add-data "religions.json;." `
    --add-data "quizzes.json;." `
    --add-data "styles.tcss;." `
    main.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed to build soulSyntax.exe." }

Write-Host "Executable created at: $PSScriptRoot\dist\soulSyntax.exe"
