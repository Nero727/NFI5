"""
Build an equity (balance) timeseries from a Freqtrade backtest result (zip/json).

- Reads the trades list and computes cumulative profit over time (by trade close timestamp).
- Outputs a CSV you can plot in Excel/Sheets or any tool.

Usage:
  python -m user_data.ml.equity_from_zip --file user_data/backtest_results/backtest-result-YYYY.zip \
                                         --out user_data/backtest_results/equity_curve.csv

Optional:
  --resample D     # aggregate to daily equity using last value per day

"""
from __future__ import annotations

import argparse
import json
import zipfile
from pathlib import Path
from typing import Any, Optional

import numpy as np
import pandas as pd


def _load_payload(path: Path) -> Any:
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path, 'r') as zf:
            name: Optional[str] = None
            for n in zf.namelist():
                if n.endswith('trades.json'):
                    name = n
                    break
            if name is None:
                for n in zf.namelist():
                    if n.lower().endswith('.json'):
                        name = n
                        break
            if name is None:
                raise FileNotFoundError("No JSON found inside zip")
            with zf.open(name) as f:
                return json.loads(f.read().decode('utf-8'))
    else:
        return json.loads(path.read_text(encoding='utf-8'))


def _trades_df(payload: Any) -> pd.DataFrame:
    if isinstance(payload, list):
        df = pd.DataFrame(payload)
    elif isinstance(payload, dict):
        if isinstance(payload.get('trades'), list):
            df = pd.DataFrame(payload['trades'])
        else:
            # heuristic search
            def _find(obj: Any) -> Optional[list]:
                if isinstance(obj, list):
                    if obj and isinstance(obj[0], dict) and {'pair', 'open_rate'} & set(obj[0].keys()):
                        return obj
                    for it in obj:
                        r = _find(it)
                        if r is not None:
                            return r
                elif isinstance(obj, dict):
                    for v in obj.values():
                        r = _find(v)
                        if r is not None:
                            return r
                return None
            lst = _find(payload)
            if lst is None:
                raise ValueError("No trades list found in payload")
            df = pd.DataFrame(lst)
    else:
        raise ValueError("Unsupported payload type")

    # Normalize timestamps
    ts_col = None
    for c in ("close_date_utc", "close_date"):
        if c in df.columns:
            ts_col = c
            break
    if ts_col is None:
        raise ValueError("Trades missing close_date column")
    df[ts_col] = pd.to_datetime(df[ts_col], utc=True, errors='coerce')
    df = df.dropna(subset=[ts_col])

    # Profit absolute
    if 'profit_abs' in df.columns:
        prof = pd.to_numeric(df['profit_abs'], errors='coerce').fillna(0.0)
    elif 'close_profit_abs' in df.columns:
        prof = pd.to_numeric(df['close_profit_abs'], errors='coerce').fillna(0.0)
    else:
        # derive from ratio * stake if necessary
        ratio = None
        if 'profit_ratio' in df.columns:
            ratio = pd.to_numeric(df['profit_ratio'], errors='coerce').fillna(0.0)
        elif 'close_profit' in df.columns:
            ratio = pd.to_numeric(df['close_profit'], errors='coerce').fillna(0.0)
        if ratio is not None and 'stake_amount' in df.columns:
            stake = pd.to_numeric(df['stake_amount'], errors='coerce').fillna(0.0)
            prof = ratio * stake
        else:
            prof = pd.Series(np.zeros(len(df)), index=df.index)

    out = pd.DataFrame({
        'ts': df[ts_col],
        'profit_abs': prof,
    }).sort_values('ts')
    out['equity'] = out['profit_abs'].cumsum()
    out = out.set_index('ts')
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--file', required=True, help='Backtest result (zip/json)')
    ap.add_argument('--out', required=True, help='Output CSV path')
    ap.add_argument('--resample', default=None, help='Pandas resample rule (e.g., D for daily)')
    args = ap.parse_args()

    path = Path(args.file)
    df = _trades_df(_load_payload(path))

    if args.resample:
        # Take last equity of each period
        df = df.resample(args.resample).last().ffill()

    out_path = Path(args.out)
    out_path.write_text(df.to_csv(index=True), encoding='utf-8')
    print(f"Wrote equity curve: {out_path}  rows={len(df)}")


if __name__ == '__main__':
    main()

