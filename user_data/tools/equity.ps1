# Export equity curve CSVs (optionally restricted to top-N pairs) from a backtest zip.
param(
  [Parameter(Mandatory=$true)][string]$Zip,
  [string]$Out = "user_data/backtest_results/equity.csv",
  [int]$Top = 0,
  [string]$Resample = "D"
)

$ErrorActionPreference = 'Stop'

if ($Top -gt 0) {
  python -m user_data.ml.equity_topn_from_zip --zip $Zip --top $Top --out $Out --resample $Resample
} else {
  python -m user_data.ml.equity_from_zip --file $Zip --out $Out --resample $Resample
}
Write-Host "Equity written -> $Out"

