NFI5 — Freqtrade Strategy Backtesting (Quick Guide)

This guide shows how to set up Python, create a clean virtual environment, install dependencies, fetch USDC pairs, download historical data, and run backtests for the `NFI5MOHO_WIP` strategy.

Prerequisites
- Windows with Python 3.12 (64-bit)
- Git

1) Install Python 3.12
- winget install --id Python.Python.3.12 -e
- Verify: py -3.12 --version

2) Create a fresh venv and install dependencies
- py -3.12 -m venv .venv
- Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
- .\.venv\Scripts\Activate.ps1
- python -m pip install -U pip
- pip install -r requirements.txt
  - Installs: freqtrade, pandas-ta (pre-release pinned), pyarrow

Notes on indicators
- The strategy prefers TA‑Lib if installed, otherwise it falls back to pandas_ta automatically (no native build needed).
- TA‑Lib is optional. If you want it, install a matching Windows wheel and pip install it.

3) Create config and set basics (once)
- python -m freqtrade new-config --config .\config.json
- Open config.json and ensure:
  - strategy = "NFI5MOHO_WIP"
  - strategy_path = .\user_data\strategies
  - timeframe = "5m"
  - stake_currency = "USDC"
  - exchange.name = "binance"
  - exchange.trading_mode = "spot"
  - datadir = .\user_data\data
  - dataformat_ohlcv = "feather"

4) Generate Binance USDC pairs and inject into config
- python -m freqtrade list-pairs --exchange binance --trading-mode spot --quote USDC --print-json > .\user_data\usdc_pairs.json
- PowerShell patch:
  - $pairs = Get-Content -Raw .\user_data\usdc_pairs.json | ConvertFrom-Json
  - $cfg = Get-Content -Raw .\config.json | ConvertFrom-Json
  - $cfg.pairlists = @(@{ method = "StaticPairList"; pair_whitelist = @($pairs) })
  - if (-not ($cfg.exchange.PSObject.Properties.Name -contains 'trading_mode')) { $cfg.exchange | Add-Member -NotePropertyName trading_mode -NotePropertyValue 'spot' }
  - $cfg | ConvertTo-Json -Depth 12 | Set-Content .\config.json

5) Download data (390 days) and run backtest
- 1h (informative): python -m freqtrade download-data --config .\config.json --timeframe 1h --days 390
- 5m (base):        python -m freqtrade download-data --config .\config.json --timeframe 5m --days 390
- Backtest:         python -m freqtrade backtesting --config .\config.json --strategy NFI5MOHO_WIP --timeframe 5m --export trades

Results
- Backtest outputs are written to user_data\backtest_results (zip + json/meta).

Troubleshooting
- Message: "No pairs available for download"
  - Ensure pairlists[0] is { "method": "StaticPairList", "pair_whitelist": ["BTC/USDC", ...] } (array of strings)
  - Ensure exchange.name = "binance" and exchange.trading_mode = "spot"
  - Optional: also set exchange.pair_whitelist = the same array
  - Sanity-test with a tiny whitelist first (BTC/USDC, ETH/USDC), then restore the full list
- If PATH can’t find freqtrade:
  - Use python -m freqtrade <command>

