# Starts the 8 sandbox bots on their MFP sandbox accounts (hidden windows). Stop with stop_sandbox.ps1.
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
# Bot name -> sandbox account id, kept in sandbox_accounts.json (private, not shared).
# Copy sandbox_accounts.example.json to sandbox_accounts.json and fill in your own ids (python list_accounts.py lists them).
$cfg = Join-Path $here "sandbox_accounts.json"
if (-not (Test-Path $cfg)) { Write-Output "Missing sandbox_accounts.json (copy sandbox_accounts.example.json)"; exit 1 }
$pairs = [ordered]@{}
(Get-Content $cfg -Raw | ConvertFrom-Json).PSObject.Properties | ForEach-Object { $pairs[$_.Name] = $_.Value }
New-Item -ItemType Directory -Force (Join-Path $here "logs") | Out-Null
$pidFile = Join-Path $here "logs\sandbox_pids.txt"
$lines = @()
foreach ($name in $pairs.Keys) {
    $slug = ($name -replace "[^A-Za-z0-9]+", "_").ToLower()
    $out = Join-Path $here "logs\sandbox_$slug.out.log"
    $err = Join-Path $here "logs\sandbox_$slug.err.log"
    # Started through WMI so the bots don't belong to whichever window or session launched this script
    # (closing it, or a Claude session ending, no longer stops them). Stop them with stop_sandbox.ps1.
    $cmd = "cmd.exe /c cd /d `"$here`" && python -u live.py --bot `"$name`" --account $($pairs[$name]) --trade 1>`"$out`" 2>`"$err`""
    $hidden = New-CimInstance -ClassName Win32_ProcessStartup -ClientOnly -Property @{ ShowWindow = [uint16]0 }
    $r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $cmd; CurrentDirectory = $here; ProcessStartupInformation = $hidden }
    $p = [pscustomobject]@{ Id = $r.ProcessId }
    Write-Output "started $name (pid $($p.Id))"
}
$lines | Set-Content -Encoding utf8 $pidFile
