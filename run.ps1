param([switch]$CheckOnly)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$sessionId = (Get-Process -Id $PID).SessionId
$app = Get-Process -Name ChatGPT -ErrorAction SilentlyContinue | Where-Object { $_.SessionId -eq $sessionId -and $_.MainWindowHandle -ne 0 }
if (!$app) { if ($CheckOnly) { 'Closed' }; exit 0 }
$now = Get-Date
$slot = $now.ToString('yyyyMMdd') + '-' + [int]($now.Hour -ge 12)
$state = Join-Path $PSScriptRoot '.last-slot'
if ((Test-Path $state) -and (Get-Content $state -Raw).Trim() -eq $slot) { if ($CheckOnly) { 'Already started' }; exit 0 }
if ($CheckOnly) { "Ready $slot"; exit 0 }
Set-Content -LiteralPath $state -Value $slot
$env:GIT_TERMINAL_PROMPT = '0'
$env:GCM_INTERACTIVE = 'never'
$ErrorActionPreference = 'Continue'
python -u checker.py --publish *> last-run.log
exit $LASTEXITCODE
