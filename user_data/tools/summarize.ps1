# Save a concise text summary for a backtest zip (or latest run).
param(
  [string]$Zip = "",
  [string]$Out = "user_data/backtest_results/summary.txt",
  [int]$Top = 0
)

$ErrorActionPreference = 'Stop'

if ([string]::IsNullOrWhiteSpace($Zip)) {
  python -m user_data.ml.summarize_backtest --out $Out --top $Top
} else {
  python -m user_data.ml.summarize_backtest --zip $Zip --out $Out --top $Top
}
Write-Host "Summary written -> $Out"

