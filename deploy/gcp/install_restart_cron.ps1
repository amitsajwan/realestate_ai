<#
  Install (or remove) the weekly restart on the pilot VM: nightly_restart.sh on Sunday night, 04:00 IST Monday (22:30 UTC Sunday;
  the VM's clock is UTC). Daily until 2026-12-04; owner: "no need of nightly restart, make it weekly Sunday night" (the site also
  restarts by itself at its memory limit, health_check.sh).
  The backend, the site and Studio swap to fresh containers with no gap (rolling.sh); the worker roles restart in place.

  Prerequisite: deploy the current code first so ~/app/deploy/gcp/nightly_restart.sh exists on the VM.

  Usage (repo root):
    .\deploy\gcp\install_restart_cron.ps1            # installs the cron line (tagged, so running it twice replaces it)
    .\deploy\gcp\install_restart_cron.ps1 -Remove    # takes it out again
  What each restart did: ~/restart.log on the VM.
#>
param(
  [string]$Project   = "trader-502012",
  [string]$Zone      = "asia-south1-a",
  [string]$Instance  = "pune-property",
  [string]$RemoteDir = "app",
  [switch]$Remove,
  [switch]$Iap
)
$ErrorActionPreference = "Stop"
if ($RemoteDir -notmatch '^[A-Za-z0-9._/-]+$') { throw "RemoteDir has unexpected characters" }

$tag  = "# pune-property-nightly-restart"
$line = "30 22 * * 0 bash `$HOME/$RemoteDir/deploy/gcp/nightly_restart.sh $tag"
$common = @("--project", $Project, "--zone", $Zone); if ($Iap) { $common += "--tunnel-through-iap" }
$add = if ($Remove) { "" } else { "echo '$line' >> `"`$tmp`"" }
$remoteSh = @"
set -e
[ "`$(date +%Z)" = UTC ] || echo "WARNING: the VM's clock is `$(date +%Z), not UTC: Sunday 22:30 is not Monday 04:00 IST there"
test -f ~/$RemoteDir/deploy/gcp/nightly_restart.sh || { echo 'ERROR: nightly_restart.sh is not on the VM yet. Deploy first.'; exit 1; }
tmp=`$(mktemp)
crontab -l 2>/dev/null | grep -v '$tag' > "`$tmp" || true
$add
crontab "`$tmp"; rm -f "`$tmp"
echo 'crontab now:'; crontab -l | grep -n 'pune-property' || echo '(no pune-property lines)'
"@
$file = Join-Path $env:TEMP "install_restart.sh"
[IO.File]::WriteAllText($file, $remoteSh.Replace("`r`n", "`n"))
gcloud compute scp @common $file "${Instance}:install_restart.sh"
gcloud compute ssh $Instance @common --command 'bash install_restart.sh; rm -f install_restart.sh'
Remove-Item $file -ErrorAction SilentlyContinue
