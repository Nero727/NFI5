"""
Export an equity curve CSV restricted to the top-N pairs by total profit from a backtest zip.

Usage:
  python -m user_data.ml.equity_topn_from_zip --zip user_data/backtest_results/<file>.zip \
      --top 80 --out user_data/backtest_results/equity_top80.csv [--resample D]
"""
from __future__ import annotations

import argparse
import json
import zipfile
from pathlib import Path
from typing import Any, Optional

import pandas as pd


def _load_payload(zip_path: Path) -> Any:
    with zipfile.ZipFile(zip_path, 'r') as zf:
        names = zf.namelist()
        name: Optional[str] = None
        for n in names:
            if n.endswith('trades.json'):
                name = n
                break
        if name is None:
            for n in names:
                if n.lower().endswith('.json'):
                    name = n
                    break
        if name is None:
            raise FileNotFoundError('No JSON found inside zip')
        return json.loads(zf.read(name).decode('utf-8'))


def _trades_df(payload: Any) -> pd.DataFrame:
    if isinstance(payload, list):
        df = pd.DataFrame(payload)
    elif isinstance(payload, dict):
        if isinstance(payload.get('trades'), list):
            df = pd.DataFrame(payload['trades'])
        else:
            def _find(obj):
                if isinstance(obj, list):
                    if obj and isinstance(obj[0], dict) and 'pair' in obj[0]:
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
                raise ValueError('No trades list found in payload')
            df = pd.DataFrame(lst)
    else:
        raise ValueError('Unsupported payload type')

    ts = 'close_date_utc' if 'close_date_utc' in df.columns else ('close_date' if 'close_date' in df.columns else None)
    if ts is None:
        raise ValueError('Trades missing close_date column')
    df[ts] = pd.to_datetime(df[ts], utc=True, errors='coerce')
    df = df.dropna(subset=[ts])

    if 'profit_abs' in df.columns:
        prof = pd.to_numeric(df['profit_abs'], errors='coerce').fillna(0.0)
    elif 'close_profit_abs' in df.columns:
        prof = pd.to_numeric(df['close_profit_abs'], errors='coerce').fillna(0.0)
    else:
        # derive from ratio * stake when possible
        ratio = None
        for col in ['profit_ratio', 'close_profit']:
            if col in df.columns:
                ratio = pd.to_numeric(df[col], errors='coerce').fillna(0.0)
                break
        if ratio is not None and 'stake_amount' in df.columns:
            prof = ratio * pd.to_numeric(df['stake_amount'], errors='coerce').fillna(0.0)
        else:
            prof = pd.Series(0.0, index=df.index)

    out = pd.DataFrame({
        'ts': df[ts],
        'profit_abs': prof,
        'pair': df['pair'].astype(str)
    }).sort_values('ts')
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--zip', required=True, help='Backtest result zip file')
    ap.add_argument('--top', type=int, default=80, help='Top-N pairs to keep')
    ap.add_argument('--out', required=True, help='Output CSV path')
    ap.add_argument('--resample', default=None, help='Optional resample rule e.g. D')
    args = ap.parse_args()

    zip_path = Path(args.zip)
    payload = _load_payload(zip_path)
    trades = _trades_df(payload)
    per_pair = trades.groupby('pair')['profit_abs'].sum().sort_values(ascending=False)
    keep = set(per_pair.head(int(args.top)).index)
    filtered = trades[trades['pair'].isin(keep)]
    step = filtered.groupby('ts')['profit_abs'].sum().sort_index()
    equity = step.cumsum()

    if args.resample:
        equity = equity.resample(args.resample).last().ffill()

    out_df = pd.DataFrame({'equity': equity, 'profit_abs': step.reindex(equity.index, fill_value=0.0)})
    out_path = Path(args.out)
    out_path.write_text(out_df.to_csv(index=True), encoding='utf-8')
    print(f"Wrote top-{args.top} equity CSV: {out_path}  rows={len(out_df)}")


if __name__ == '__main__':
    main()

