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
- See GETTING_STARTED.md for a full walk-through.

## Handy Tools (Windows/PowerShell)
Helper scripts live in `user_data/tools` to streamline common tasks:

- Backtest and export with a label
  - `pwsh user_data/tools/backtest.ps1 -Label ml_on -Strategy NFI5MOHO_WIP`
  - Output: `user_data/backtest_results/backtest-result-ml_on-*.zip`

- Build ML exit dataset and train model
  - Latest backtest: `pwsh user_data/tools/build_ml.ps1`
  - Specific trades zip: `pwsh user_data/tools/build_ml.ps1 -TradesZip user_data/backtest_results/<file>.zip`

- Compare 2 backtests (overall + top-N pairs)
  - `pwsh user_data/tools/compare.ps1 -A user_data/backtest_results/<ml_on>.zip -B user_data/backtest_results/<no_ml>.zip -Top 80`

- Export equity curve CSV (optionally top-N pairs)
  - All trades: `pwsh user_data/tools/equity.ps1 -Zip user_data/backtest_results/<file>.zip -Out user_data/backtest_results/equity.csv`
  - Top 80 pairs only: `pwsh user_data/tools/equity.ps1 -Zip user_data/backtest_results/<file>.zip -Top 80 -Out user_data/backtest_results/equity_top80.csv`

- Save a text summary of a backtest
  - Latest run: `pwsh user_data/tools/summarize.ps1`
  - Specific zip: `pwsh user_data/tools/summarize.ps1 -Zip user_data/backtest_results/<file>.zip -Out user_data/backtest_results/summary.txt`

## Suggested Workflow
1) Backtest (save 2 runs): ml_on and no_ml.
2) Compare runs overall and on top-80 pairs.
3) If you like top-80, export top-80 equity and visualize with the notebook (`user_data/notebooks/equity_curve_plot.ipynb`).
4) Build dataset + train exit model when you want to iterate on ML exits.
