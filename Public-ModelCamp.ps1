param([switch]$Stop)
$ErrorActionPreference = 'Stop'
$state = Join-Path $env:LOCALAPPDATA 'ModelCamp'
$link = Join-Path $state 'public-url.txt'
$worker = Join-Path $PSScriptRoot 'share_modelcamp.py'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $python)) {
    $python = (Get-Command python.exe -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty Source)
}
if (!$python) { throw 'Python 3.11 is required. Install Python or create .venv first.' }
$running = Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object {
    $_.CommandLine -match 'share_modelcamp\.py'
}
if ($Stop) {
    if ($running) {
        New-Item -Path (Join-Path $state 'stop') -ItemType File -Force | Out-Null
        $running | ForEach-Object { Wait-Process -Id $_.ProcessId -Timeout 15 -ErrorAction SilentlyContinue }
        if (Test-Path -LiteralPath $link) { throw 'Check the sharing process. The link has not closed yet.' }
    }
    Remove-Item -LiteralPath @(
        $link,
        (Join-Path $state 'mobile.png'),
        (Join-Path $state 'stop')
    ) -Force -ErrorAction SilentlyContinue
    Write-Output 'Public sharing is off. ModelCamp remains available locally.'
    return
}
& (Join-Path $PSScriptRoot 'Start-ModelCamp.ps1')
$sameCheckout = $running | Where-Object { $_.CommandLine.Contains($worker) }
if ($running -and !$sameCheckout) {
    New-Item -Path (Join-Path $state 'stop') -ItemType File -Force | Out-Null
    $running | ForEach-Object { Wait-Process -Id $_.ProcessId -Timeout 15 -ErrorAction SilentlyContinue }
    $running = $null
}
if (!$running) {
    $exe = Join-Path $state 'cloudflared-2026.12.2.exe'
    if (!(Test-Path -LiteralPath $exe)) {
        New-Item -Path $state -ItemType Directory -Force | Out-Null
        Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/cloudflare/cloudflared/releases/download/2026.12.2/cloudflared-windows-amd64.exe' -OutFile $exe
    }
    if ((Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash -ne '6957105acaf646bd45a85f651057bde93738a7124dc41d6324f8abfe530a7264') {
        throw 'Cloudflared did not match the published release checksum.'
    }
    if (Test-Path -LiteralPath $link) { Remove-Item -LiteralPath $link }
    $child = Start-Process -FilePath $python -WorkingDirectory $PSScriptRoot -ArgumentList ('"' + $worker + '"') -WindowStyle Hidden -PassThru -RedirectStandardError (Join-Path $state 'sharing-errors.log')
}
for ($i=0; $i -lt 135; $i++) {
    if (Test-Path -LiteralPath $link) {
        $address = Get-Content -LiteralPath $link -Raw
        if ($address -match '^https://[a-z0-9-]+\.trycloudflare\.com/$') {
            Write-Output "Public ModelCamp link $address"
            Write-Output 'Anyone with the link can use chat. Run scripts\Stop-Sharing.cmd to close it.'
            return
        }
    }
    if ($child -and $child.HasExited) { break }
    Start-Sleep -Milliseconds 500
}
throw "Could not open public sharing. Check the logs in $state."
