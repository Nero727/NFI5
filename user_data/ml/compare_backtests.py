"""
Compare 2 Freqtrade backtest result files (zip/json/csv of trades).

Usage
  python -m user_data.ml.compare_backtests --a user_data/backtest_results/backtest-result-ML_ON.zip \
                                           --b user_data/backtest_results/backtest-result-ML_OFF.zip

It prints side-by-side key metrics and tail stats computed from the trades list.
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
            # Prefer any trades.json; else the big backtest-result-*.json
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
            # Try JSON lines (rare)
            try:
                return [json.loads(line) for line in txt.splitlines() if line.strip()]
            except Exception:
                raise ValueError(f"Unsupported file content: {path}")


def _trades_df(payload: Any) -> pd.DataFrame:
    # Many formats: list of trades, or dict with 'trades'
    if isinstance(payload, list):
        df = pd.DataFrame(payload)
    elif isinstance(payload, dict):
        if isinstance(payload.get('trades'), list):
            df = pd.DataFrame(payload['trades'])
        elif isinstance(payload.get('strategy'), dict) and isinstance(payload['strategy'].get('trades'), list):
            df = pd.DataFrame(payload['strategy']['trades'])
        else:
            # Last resort: search any list that looks like trades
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

    # Normalize types
    if 'close_profit' in df.columns:
        prof = df['close_profit'].astype(float)
    elif 'profit_ratio' in df.columns:
        prof = df['profit_ratio'].astype(float)
    elif 'profit_abs' in df.columns and 'stake_amount' in df.columns and df['stake_amount'].astype(float).ne(0).any():
        prof = df['profit_abs'].astype(float) / df['stake_amount'].astype(float)
    else:
        # Fallback: compute from rates if present
        if 'open_rate' in df.columns and 'close_rate' in df.columns:
            prof = df['close_rate'].astype(float) / df['open_rate'].astype(float) - 1.0
        else:
            raise ValueError("Cannot determine profit metric from trades")

    df = df.copy()
    df['profit_ratio'] = prof.replace([np.inf, -np.inf], np.nan).fillna(0.0)
    return df


def _summary(df: pd.DataFrame) -> dict:
    pr = df['profit_ratio'].values
    n = len(pr)
    wins = (pr > 0).sum()
    losses = n - wins
    avg = float(np.mean(pr)) if n else 0.0
    med = float(np.median(pr)) if n else 0.0
    worst = float(np.min(pr)) if n else 0.0
    p01 = float(np.percentile(pr, 1)) if n else 0.0
    p05 = float(np.percentile(pr, 5)) if n else 0.0
    avg_loss = float(np.mean(pr[pr < 0])) if losses else 0.0
    avg_win = float(np.mean(pr[pr > 0])) if wins else 0.0
    return {
        'trades': int(n),
        'winrate': wins / n if n else 0.0,
        'total_profit_ratio': float(np.sum(pr)),
        'avg': avg,
        'median': med,
        'avg_win': avg_win,
        'avg_loss': avg_loss,
        'worst': worst,
        'p01': p01,
        'p05': p05,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--a', required=True, help='Backtest result (zip/json) A')
    ap.add_argument('--b', required=True, help='Backtest result (zip/json) B')
    args = ap.parse_args()

    a_path = Path(args.a)
    b_path = Path(args.b)
    pa = _load_payload(a_path)
    pb = _load_payload(b_path)
    dfa = _trades_df(pa)
    dfb = _trades_df(pb)
    sa = _summary(dfa)
    sb = _summary(dfb)

    def fmt(x: float) -> str:
        return f"{x:.4f}"

    print("Metric           A (ML)        B (No ML)")
    print(f"trades           {sa['trades']:>6}        {sb['trades']:>6}")
    print(f"winrate          {fmt(sa['winrate']):>6}        {fmt(sb['winrate']):>6}")
    print(f"total_profit     {fmt(sa['total_profit_ratio']):>6}        {fmt(sb['total_profit_ratio']):>6}")
    print(f"avg              {fmt(sa['avg']):>6}        {fmt(sb['avg']):>6}")
    print(f"median           {fmt(sa['median']):>6}        {fmt(sb['median']):>6}")
    print(f"avg_win          {fmt(sa['avg_win']):>6}        {fmt(sb['avg_win']):>6}")
    print(f"avg_loss         {fmt(sa['avg_loss']):>6}        {fmt(sb['avg_loss']):>6}")
    print(f"worst            {fmt(sa['worst']):>6}        {fmt(sb['worst']):>6}")
    print(f"p01              {fmt(sa['p01']):>6}        {fmt(sb['p01']):>6}")
    print(f"p05              {fmt(sa['p05']):>6}        {fmt(sb['p05']):>6}")


if __name__ == '__main__':
    main()

