# Compare 2 backtest zips (overall) and top-N per-pair.
param(
  [Parameter(Mandatory=$true)][string]$A,
  [Parameter(Mandatory=$true)][string]$B,
  [int]$Top = 80,
  [string]$Metric = "usdc"
)

$ErrorActionPreference = 'Stop'

python -m user_data.ml.compare_backtests --a $A --b $B
python -m user_data.ml.compare_top_pairs --a $A --b $B --top $Top --metric $Metric

