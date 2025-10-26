"""
Compare 2 backtest runs restricted to the top-N pairs by per-pair profit.

Usage
  python -m user_data.ml.compare_top_pairs \
    --a user_data/backtest_results/ml_on-YYYY.zip \
    --b user_data/backtest_results/ml_off-YYYY.zip \
    --top 80 [--metric usdc|ratio]

Outputs the summed profit over the top-N pairs for each run, plus a quick diff
and the top-10 pairs for transparency.
"""
from __future__ import annotations

import argparse
import json
import zipfile
from pathlib import Path
from typing import Any, Optional, Tuple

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
        txt = path.read_text(encoding='utf-8')
        try:
            return json.loads(txt)
        except Exception:
            # Try JSON lines
            return [json.loads(line) for line in txt.splitlines() if line.strip()]


def _trades_df(payload: Any) -> pd.DataFrame:
    if isinstance(payload, list):
        df = pd.DataFrame(payload)
    elif isinstance(payload, dict):
        if isinstance(payload.get('trades'), list):
            df = pd.DataFrame(payload['trades'])
        else:
            # Search for list of dicts with trade-like keys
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

    # Normalize
    df = df.copy()
    # Profit ratio
    if 'profit_ratio' in df.columns:
        df['profit_ratio'] = pd.to_numeric(df['profit_ratio'], errors='coerce').fillna(0.0)
    elif 'close_profit' in df.columns:
        df['profit_ratio'] = pd.to_numeric(df['close_profit'], errors='coerce').fillna(0.0)
    elif 'close_profit_ratio' in df.columns:
        df['profit_ratio'] = pd.to_numeric(df['close_profit_ratio'], errors='coerce').fillna(0.0)
    else:
        if 'open_rate' in df.columns and 'close_rate' in df.columns:
            df['profit_ratio'] = pd.to_numeric(df['close_rate'], errors='coerce') / pd.to_numeric(df['open_rate'], errors='coerce') - 1.0
        else:
            df['profit_ratio'] = 0.0

    # Profit absolute (USDC)
    if 'profit_abs' in df.columns:
        df['profit_usdc'] = pd.to_numeric(df['profit_abs'], errors='coerce').fillna(0.0)
    elif 'close_profit_abs' in df.columns:
        df['profit_usdc'] = pd.to_numeric(df['close_profit_abs'], errors='coerce').fillna(0.0)
    else:
        # Approximate from stake * ratio if available
        if 'stake_amount' in df.columns:
            df['profit_usdc'] = pd.to_numeric(df['stake_amount'], errors='coerce').fillna(0.0) * df['profit_ratio']
        else:
            df['profit_usdc'] = df['profit_ratio']

    # Pair column
    if 'pair' not in df.columns:
        raise ValueError("Trades missing 'pair' column")
    df['pair'] = df['pair'].astype(str)
    return df


def topN_sum(df: pd.DataFrame, metric: str, top: int) -> tuple[float, pd.DataFrame]:
    if metric == 'usdc':
        per_pair = df.groupby('pair', as_index=False)['profit_usdc'].sum().sort_values('profit_usdc', ascending=False)
        s = float(per_pair['profit_usdc'].head(top).sum())
    else:
        per_pair = df.groupby('pair', as_index=False)['profit_ratio'].sum().sort_values('profit_ratio', ascending=False)
        s = float(per_pair['profit_ratio'].head(top).sum())
    return s, per_pair


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--a', required=True, help='Backtest result (zip/json) A')
    ap.add_argument('--b', required=True, help='Backtest result (zip/json) B')
    ap.add_argument('--top', type=int, default=80, help='Top-N pairs to keep')
    ap.add_argument('--metric', choices=['usdc', 'ratio'], default='usdc', help='Metric to sum')
    args = ap.parse_args()

    a_path = Path(args.a)
    b_path = Path(args.b)

    dfa = _trades_df(_load_payload(a_path))
    dfb = _trades_df(_load_payload(b_path))

    sum_a, per_pair_a = topN_sum(dfa, args.metric, args.top)
    sum_b, per_pair_b = topN_sum(dfb, args.metric, args.top)

    print(f"Metric: {args.metric}  |  Top-N: {args.top}")
    print(f"A total over top-{args.top}: {sum_a:.3f}")
    print(f"B total over top-{args.top}: {sum_b:.3f}")
    diff = sum_a - sum_b
    print(f"A - B: {diff:.3f}")

    # Show top-10 pairs for each run
    print("\nTop-10 pairs A:")
    col = 'profit_usdc' if args.metric == 'usdc' else 'profit_ratio'
    print(per_pair_a.head(10).to_string(index=False))
    print("\nTop-10 pairs B:")
    print(per_pair_b.head(10).to_string(index=False))


if __name__ == '__main__':
    main()

