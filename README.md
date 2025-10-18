# NFI5 — Freqtrade Strategy Backtesting

Backtesting the `NFI5MOHO_WIP` strategy on Binance USDC spot pairs.

## Requirements
- Windows with Python 3.10+ (64‑bit)
- Git
- TA‑Lib for Python (strategy imports `talib`)
  - Easiest: install a prebuilt wheel matching your Python (e.g., `TA_Lib-0.4.28-cp310-cp310-win_amd64.whl`)
  - Or build from source with TA‑Lib C library at `C:\ta-lib` (headers/libs)

## Setup (venv, no conda)
1) Create and activate a virtual environment
```
python -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
python -m pip install -U pip
```
2) Install dependencies
```
# Install TA‑Lib first (wheel preferred)
pip install TA-Lib

# Then Freqtrade
pip install "freqtrade[all]"
```
3) Initialize Freqtrade userdir here and ensure strategy is present
```
freqtrade create-userdir --userdir .
# Strategy is at user_data\strategies\NFI5MOHO_WIP.py
```

## Config
Create a config file (older CLI compatible) and set key fields.
```
freqtrade new-config --config .\config.json
```
Then patch with PowerShell to set basics:
```
$cfg = Get-Content .\config.json | ConvertFrom-Json
$cfg.strategy = "NFI5MOHO_WIP"
$cfg.strategy_path = (Resolve-Path ".\user_data\strategies").Path
$cfg.timeframe = "5m"
$cfg.stake_currency = "USDC"
$cfg.stake_amount = "unlimited"
$cfg.exchange.name = "binance"
$cfg.exchange.trading_mode = "spot"
$cfg.datadir = (Resolve-Path ".\user_data\data").Path
$cfg.dataformat_ohlcv = "feather"
if (-not $cfg.pairlists) { $cfg.pairlists = @() }
if ($cfg.pairlists.Count -eq 0) { $cfg.pairlists += @{ method = "StaticPairList"; pair_whitelist = @() } }
$cfg | ConvertTo-Json -Depth 10 | Set-Content .\config.json
```

## Pairs (all Binance USDC spot)
Generate a pairs file and inject into config (works with older Freqtrade):
```
freqtrade list-pairs --exchange binance --trading-mode spot --quote USDC --print-json > .\user_data\usdc_pairs.json
$pairs = Get-Content .\user_data\usdc_pairs.json | ConvertFrom-Json
$cfg = Get-Content .\config.json | ConvertFrom-Json
$cfg.pairlists[0].pair_whitelist = $pairs
$cfg | ConvertTo-Json -Depth 10 | Set-Content .\config.json
```

## Download data and run backtest
```
freqtrade download-data --config .\config.json --timeframe 5m --days 60
freqtrade backtesting --config .\config.json --strategy NFI5MOHO_WIP --timeframe 5m --export trades
```
- Results: `user_data\backtest_results` (a zip + meta/json files)

## Troubleshooting
- `TA-Lib` build error (missing `ta_libc.h`): install a prebuilt wheel, or install TA‑Lib C lib to `C:\ta-lib` and set env vars:
```
[Environment]::SetEnvironmentVariable('TA_LIBRARY_PATH','C:\ta-lib\c\lib','User')
[Environment]::SetEnvironmentVariable('TA_INCLUDE_PATH','C:\ta-lib\c\include','User')
```
- Older Freqtrade: if `--pairs-file` is unrecognized, keep pairs in `pair_whitelist` (as shown above).

## GitHub
This folder (`NFI5`) is a Git repository.
- Push to remote:
```
git remote add origin https://github.com/<your-username>/<your-repo>.git
git branch -M main
git push -u origin main
```
