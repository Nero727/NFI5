"""
Extract top-N pairs by total profit from a backtest zip and write a pairlist file.

Usage:
  python -m user_data.ml.pairs_topn_from_zip --zip user_data/backtest_results/<file>.zip \
      --top 60 --out user_data/backtest_results/top60_pairs.json

Output format: JSON array of pair strings ["BTC/USDC", ...] sorted by total profit desc.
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
        df = pd.DataFrame(payload.get('trades', [])) if isinstance(payload.get('trades'), list) else pd.DataFrame()
        if df.empty:
            # fallback: search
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
            if lst is not None:
                df = pd.DataFrame(lst)
    else:
        df = pd.DataFrame()
    if df.empty:
        raise ValueError('No trades found')

    # Profit absolute column
    if 'profit_abs' in df.columns:
        prof = pd.to_numeric(df['profit_abs'], errors='coerce').fillna(0.0)
    elif 'close_profit_abs' in df.columns:
        prof = pd.to_numeric(df['close_profit_abs'], errors='coerce').fillna(0.0)
    else:
        # derive from ratio * stake if available
        if 'profit_ratio' in df.columns and 'stake_amount' in df.columns:
            prof = pd.to_numeric(df['stake_amount'], errors='coerce').fillna(0.0) * pd.to_numeric(df['profit_ratio'], errors='coerce').fillna(0.0)
        else:
            prof = pd.Series(0.0, index=df.index)
    df = df.copy()
    df['profit_usdc'] = prof
    df['pair'] = df['pair'].astype(str)
    return df


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--zip', required=True, help='Backtest result zip')
    ap.add_argument('--top', type=int, default=60, help='Top-N pairs to extract')
    ap.add_argument('--out', required=True, help='Output JSON path with array of pairs')
    args = ap.parse_args()

    z = Path(args.zip)
    payload = _load_payload(z)
    df = _trades_df(payload)
    per_pair = df.groupby('pair')['profit_usdc'].sum().sort_values(ascending=False)
    pairs = per_pair.head(int(args.top)).index.tolist()

    out = Path(args.out)
    out.write_text(json.dumps(pairs, indent=2), encoding='utf-8')
    print(f'Wrote top-{args.top} pairs to {out} ({len(pairs)} pairs)')


if __name__ == '__main__':
    main()

