$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$bstomPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $bstomPython)) {
    python -c "import sys; assert sys.version_info >= (3,11), 'Python 3.11+ is required.'"
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.11+ is required.' }
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.11+ is required.' }
}
& $bstomPython -c "import fastapi, uvicorn, httpx, pydantic_settings"
if ($LASTEXITCODE -ne 0) {
    & $bstomPython -m pip install -r requirements-lock.txt
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
}
& $bstomPython start.py
