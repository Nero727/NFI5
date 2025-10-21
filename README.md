# NFI5 — Freqtrade Strategy Backtesting

Backtesting the NFI5MOHO_WIP strategy on Binance USDC spot pairs.

## Quick Start
1) Install Python 3.12 (Windows)
   - winget install --id Python.Python.3.12 -e
   - Verify: py -3.12 --version

2) Create a fresh venv and install deps
   - py -3.12 -m venv .venv
   - Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
   - .\.venv\Scripts\Activate.ps1
   - python -m pip install -U pip
   - pip install -r requirements.txt
     - Installs: reqtrade, pandas-ta (pre-release pinned), pyarrow

3) Create config and set basics (once)
   - python -m freqtrade new-config --config .\config.json
   - Ensure in config.json:
     - strategy = "NFI5MOHO_WIP", strategy_path = .\\user_data\\strategies
     - 	imeframe = "5m", stake_currency = "USDC"
     - exchange.name = "binance", exchange.trading_mode = "spot"
     - datadir = .\\user_data\\data, dataformat_ohlcv = "feather"

4) Generate USDC pairs and inject
   - python -m freqtrade list-pairs --exchange binance --trading-mode spot --quote USDC --print-json > .\user_data\usdc_pairs.json
   - PowerShell patch:
     - $pairs = Get-Content -Raw .\user_data\usdc_pairs.json | ConvertFrom-Json
     - $cfg = Get-Content -Raw .\config.json | ConvertFrom-Json
     - $cfg.pairlists = @(@{ method = "StaticPairList"; pair_whitelist = @() })
     - if (-not (.exchange.PSObject.Properties.Name -contains 'trading_mode')) { .exchange | Add-Member -NotePropertyName trading_mode -NotePropertyValue 'spot' }
     - $cfg | ConvertTo-Json -Depth 12 | Set-Content .\config.json

5) Download data (390 days) and backtest
   - 1h (informative): python -m freqtrade download-data --config .\config.json --timeframe 1h --days 390
   - 5m (base): python -m freqtrade download-data --config .\config.json --timeframe 5m --days 390
   - Backtest: python -m freqtrade backtesting --config .\config.json --strategy NFI5MOHO_WIP --timeframe 5m --export trades

Tip: Use python -m freqtrade to avoid PATH issues.

## Troubleshooting
- "No pairs available for download"
  - Ensure pairlists[0] = { "method": "StaticPairList", "pair_whitelist": ["BTC/USDC", ...] } (array of strings)
  - Ensure exchange.name = "binance" and exchange.trading_mode = "spot"
  - Optional: also set exchange.pair_whitelist to the same array
  - Sanity-test with a tiny whitelist first (BTC/USDC, ETH/USDC), then restore full list
- TA-Lib / NumPy issues
  - Strategy prefers TA‑Lib if present but automatically falls back to pandas_ta (no native build needed). TA‑Lib is optional.

## Requirements
- Windows with Python 3.12 (64‑bit)
- Git
- Dependencies managed via equirements.txt

## Notes
- Historical data is stored under user_data\data.
- Backtest results are written to user_data\backtest_results.
- See GETTING_STARTED.md for a full walk‑through.
