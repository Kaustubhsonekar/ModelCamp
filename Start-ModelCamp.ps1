$ErrorActionPreference = 'Stop'
$url = 'http://127.0.0.1:8765'
try {
    $page = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 2
    if ($page.Content -notmatch 'ModelCamp') { throw 'Port 8765 is in use.' }
} catch [System.Net.WebException] {
    $python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    if (!(Test-Path -LiteralPath $python)) { $python = (Get-Command python.exe).Source }
    $server = Start-Process -FilePath $python -WorkingDirectory $PSScriptRoot -ArgumentList 'modelcamp.py' -WindowStyle Hidden -PassThru
    Start-Sleep -Milliseconds 900
    if ($server.HasExited) { throw 'Could not start ModelCamp. Check port 8765.' }
    $page = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 4
    if ($page.Content -notmatch 'ModelCamp') { throw 'Another service is using port 8765.' }
}
Write-Output 'ModelCamp is running at http://localhost:8765'
