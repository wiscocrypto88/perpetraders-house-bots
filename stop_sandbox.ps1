# Stops every sandbox bot (python live.py ... --trade). Open positions stay open on the accounts.
$bots = Get-CimInstance Win32_Process -Filter "name='python.exe'" | Where-Object { $_.CommandLine -match 'live\.py' -and $_.CommandLine -match '--trade' }
if (-not $bots) { Write-Output "no sandbox bots running"; exit }
foreach ($b in $bots) {
    $name = if ($b.CommandLine -match '--bot "([^"]+)"') { $Matches[1] } else { "pid $($b.ProcessId)" }
    Stop-Process -Id $b.ProcessId -Force -ErrorAction SilentlyContinue
    Write-Output "stopped $name"
}
$pidFile = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) "logs\sandbox_pids.txt"
if (Test-Path $pidFile) { Remove-Item $pidFile }
