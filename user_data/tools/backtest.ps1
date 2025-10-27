<#
Runs a backtest, exports trades with a label, and (optionally) saves the on-screen
summary exactly as printed by `freqtrade backtesting` into a timestamped .txt.

Examples:
  pwsh user_data/tools/backtest.ps1 -Label ml_on
  pwsh user_data/tools/backtest.ps1 -Label no_ml -SaveSummary:$false
#>
param(
  [string]$Config = "config.json",
  [string]$Strategy = "NFI5MOHO_WIP",
  [string]$Label = "run",
  [string]$Timeframe = "5m",
  [string]$Timerange = "",
  [switch]$SaveSummary = $true
)

$ErrorActionPreference = 'Stop'

$resultsDir = Join-Path "user_data" "backtest_results"
New-Item -ItemType Directory -Force -Path $resultsDir | Out-Null

$timestamp = Get-Date -Format "yyyy-MM-dd_HH-mm-ss"
$outBase = Join-Path $resultsDir ("backtest-result-" + $Label)

# Run backtest and capture full console output.
if ([string]::IsNullOrWhiteSpace($Timerange)) {
  $raw = & python -m freqtrade backtesting --config $Config --strategy $Strategy --timeframe $Timeframe --export trades --export-filename $outBase 2>&1 | Out-String
} else {
  $raw = & python -m freqtrade backtesting --config $Config --strategy $Strategy --timeframe $Timeframe --timerange $Timerange --export trades --export-filename $outBase 2>&1 | Out-String
}

Write-Host "Backtest complete -> $outBase-*.zip"

if ($SaveSummary) {
  # Strip ANSI color codes for a clean text file
  $clean = ($raw -replace "`e\[[0-9;]*[A-Za-z]", '')
  $txtPath = Join-Path $resultsDir ("backtest-" + $Label + "-" + $timestamp + ".txt")
  $clean | Out-File -FilePath $txtPath -Encoding UTF8 -Width 400
  Write-Host "Saved summary -> $txtPath"
}
