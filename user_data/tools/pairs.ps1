# Generate a top-N pair whitelist JSON from a backtest zip.
param(
  [Parameter(Mandatory=$true)][string]$Zip,
  [int]$Top = 60,
  [string]$Out = "user_data/backtest_results/top_pairs.json"
)

$ErrorActionPreference = 'Stop'

python -m user_data.ml.pairs_topn_from_zip --zip $Zip --top $Top --out $Out
Write-Host "Pair whitelist written -> $Out"

