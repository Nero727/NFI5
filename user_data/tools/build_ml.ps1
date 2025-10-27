# Builds exit dataset from latest backtest (or provided path) and trains linear model.
param(
  [string]$TradesZip = "",
  [int]$Horizon = 12,
  [double]$BadThr = -0.012
)

$ErrorActionPreference = 'Stop'

if ([string]::IsNullOrWhiteSpace($TradesZip)) {
  python - <<'PY'
import json, pathlib
root = pathlib.Path('.').resolve()
last = root / 'user_data' / 'backtest_results' / '.last_result.json'
if last.exists():
    name = json.loads(last.read_text())['latest_backtest']
    print((last.parent / name).as_posix())
PY
} else {
  Write-Output $TradesZip
} | ForEach-Object {
  $tz = $_.Trim()
  if (-not [string]::IsNullOrWhiteSpace($tz)) {
    python -m user_data.ml.prepare_exit_dataset --horizon $Horizon --bad-thr $BadThr --trades $tz
  } else {
    python -m user_data.ml.prepare_exit_dataset --horizon $Horizon --bad-thr $BadThr
  }
}

python -m user_data.models.train_exit_linear --target y_bad --valid-ratio 0.2
Write-Host "Model written to user_data/models/exit_filter_linear.json"

