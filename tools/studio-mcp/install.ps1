<#
.SYNOPSIS
  Install the Avasetu Studio assistant (server.py) into Claude Desktop on this PC, with its own key.

.DESCRIPTION
  1. Makes a new random key for this device (or uses -Key), and writes Claude Desktop's config entry "avasetu-studio" with it.
     The key is kept only in that config, on this PC.
  2. With -SetOnVm, puts the key's SHA-256 hash in the VM's deploy/gcp/.env (ASSISTANT_KEYS, replacing this device's old
     entry) and swaps the backend so it reads it. Without -SetOnVm it prints the line to add by hand.
  3. Keeps its own copy of the repo at %USERPROFILE%\.avasetu\studio-mcp (only tools/studio-mcp), which follows main: Claude
     Desktop starts launch.py, which fetches main and then runs server.py, so restarting Claude Desktop is the update.
  Restart Claude Desktop afterwards (quit it from the tray, then open it).

  Revoke a device: remove its entry from ASSISTANT_KEYS in the VM's .env and swap the backend (or run this again: a new key
  replaces the old one).

.EXAMPLE
  .\tools\studio-mcp\install.ps1 -SetOnVm                  # this PC, key "pc", may act
  .\tools\studio-mcp\install.ps1 -Name pc -Scope read      # read only
#>
param(
  [string]$Name = "pc",
  [ValidateSet("read", "act")][string]$Scope = "act",
  [string]$Key = "",
  [switch]$SetOnVm,
  [string]$Project = "trader-502012",
  [string]$Zone = "asia-south1-a",
  [string]$Instance = "pune-property"
)
$ErrorActionPreference = "Stop"
# The assistant runs from its own copy of the repo that follows main (launch.py updates it at each start), never from a working
# checkout whose branch changes with the work going on in it. A sparse clone: only tools/studio-mcp is checked out.
$copy = Join-Path $env:USERPROFILE ".avasetu\studio-mcp"
$origin = (git -C $PSScriptRoot remote get-url origin).Trim()
if (-not (Test-Path (Join-Path $copy ".git"))) {
  New-Item -ItemType Directory -Force (Split-Path $copy) | Out-Null
  git clone --quiet --filter=blob:none --no-checkout $origin $copy
  git -C $copy sparse-checkout set tools/studio-mcp
}
git -C $copy fetch --quiet origin main
git -C $copy checkout --quiet --force --detach origin/main
New-Item -ItemType File -Force (Join-Path $copy ".avasetu-assistant-copy") | Out-Null
$server = (Resolve-Path (Join-Path $copy "tools\studio-mcp\launch.py")).Path
Write-Host "Assistant copy (follows main): $copy" -ForegroundColor Green

# a real Python 3.10+ (not a project's venv, which may be deleted)
$python = $null
foreach ($c in @("$env:LOCALAPPDATA\Programs\Python\Python313\python.exe", "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
                 "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe", "$env:LOCALAPPDATA\Programs\Python\Python310\python.exe")) {
  if (Test-Path $c) { $python = $c; break }
}
if (-not $python) { $python = (Get-Command python -ErrorAction SilentlyContinue).Source }
if (-not $python) { throw "Python 3.10+ is needed: install it from python.org" }

if (-not $Key) {
  $bytes = New-Object byte[] 32
  [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
  $Key = "avk_" + (($bytes | ForEach-Object { $_.ToString("x2") }) -join "")
}
$sha = [System.Security.Cryptography.SHA256]::Create()
$hash = (($sha.ComputeHash([System.Text.Encoding]::UTF8.GetBytes($Key)) | ForEach-Object { $_.ToString("x2") }) -join "")
$entry = "${Name}:${Scope}:$hash"

# Claude Desktop's config: the Store app keeps it under Claude-Data, the installer app under %APPDATA%\Claude
$candidates = @()
$candidates += Get-ChildItem "$env:LOCALAPPDATA\Claude-Data" -Directory -ErrorAction SilentlyContinue |
  ForEach-Object { Join-Path $_.FullName "claude_desktop_config.json" } | Where-Object { Test-Path $_ }
$candidates += "$env:LOCALAPPDATA\Packages\Claude_pzs8sxrjxfjjc\LocalCache\Roaming\Claude\claude_desktop_config.json"
$candidates += "$env:APPDATA\Claude\claude_desktop_config.json"
$config = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $config) { $config = "$env:APPDATA\Claude\claude_desktop_config.json"; New-Item -ItemType Directory -Force (Split-Path $config) | Out-Null; '{}' | Set-Content $config -Encoding utf8 }

Copy-Item $config "$config.bak" -Force
$json = Get-Content $config -Raw | ConvertFrom-Json
if (-not $json.PSObject.Properties["mcpServers"]) { $json | Add-Member -NotePropertyName mcpServers -NotePropertyValue ([pscustomobject]@{}) }
$def = [pscustomobject]@{
  command = $python
  args    = @($server)
  env     = [pscustomobject]@{ AVASETU_ASSISTANT_KEY = $Key; AVASETU_SITE = "https://avasetu.in"; PYTHONIOENCODING = "utf-8" }
}
if ($json.mcpServers.PSObject.Properties["avasetu-studio"]) { $json.mcpServers."avasetu-studio" = $def }
else { $json.mcpServers | Add-Member -NotePropertyName "avasetu-studio" -NotePropertyValue $def }
# UTF-8 without a BOM: Claude Desktop's JSON reader does not take one
[System.IO.File]::WriteAllText($config, ($json | ConvertTo-Json -Depth 50), (New-Object System.Text.UTF8Encoding $false))
Write-Host "Claude Desktop config: $config (old copy at .bak)" -ForegroundColor Green

if ($SetOnVm) {
  # replace this device's entry, keep the others; then swap the backend so it reads .env again
  $remote = @"
set -e
cd ~/app/deploy/gcp
cur=`$(grep -E '^ASSISTANT_KEYS=' .env | head -1 | cut -d= -f2- || true)
new=`$(printf '%s' "`$cur" | tr ',' '\n' | grep -v -E '^${Name}:' | grep -v '^$' | paste -sd, -)
new=`$(printf '%s' "`${new:+`$new,}$entry")
grep -v -E '^ASSISTANT_KEYS=' .env > .env.tmp || true
printf 'ASSISTANT_KEYS=%s\n' "`$new" >> .env.tmp
cat .env.tmp > .env && rm -f .env.tmp
. ./rolling.sh && swap backend
echo ASSISTANT_KEYS now has `$(printf '%s' "`$new" | tr ',' '\n' | cut -d: -f1,2 | paste -sd' ' -)
"@
  $b64 = [Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($remote.Replace("`r", "")))
  # gcloud writes progress to stderr, which Windows PowerShell 5.1 turns into a stopping error under "Stop"
  $ErrorActionPreference = "Continue"
  gcloud compute ssh $Instance --project $Project --zone $Zone --quiet --command "echo $b64 | base64 -d | bash" 2>&1 | ForEach-Object { "$_" }
  $ErrorActionPreference = "Stop"
  if ($LASTEXITCODE -ne 0) { throw "Could not set the key on the VM; add this line to deploy/gcp/.env there: ASSISTANT_KEYS=...,$entry" }
} else {
  Write-Host "On the VM, add this device to ASSISTANT_KEYS in ~/app/deploy/gcp/.env (comma separated), then swap the backend:" -ForegroundColor Yellow
  Write-Host "  $entry"
}
Write-Host "Now quit Claude Desktop from the tray and open it again. Ask it: 'how is Health, and how did search do this week?'" -ForegroundColor Cyan
