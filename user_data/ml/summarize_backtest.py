"""
Summarize a Freqtrade backtest result (zip/json) and save a text report.

Usage:
  python -m user_data.ml.summarize_backtest --zip user_data/backtest_results/<file>.zip \
      --out user_data/backtest_results/summary.txt [--top 0]

If --zip is omitted, will try user_data/backtest_results/.last_result.json.
"""
from __future__ import annotations

import argparse
import json
import statistics as stats
import zipfile
from datetime import timedelta
from pathlib import Path
from typing import Any, Optional

import numpy as np
import pandas as pd


def _resolve_latest() -> Optional[Path]:
    last = Path("user_data/backtest_results/.last_result.json")
    if not last.exists():
        return None
    try:
        name = json.loads(last.read_text(encoding="utf-8")).get("latest_backtest")
        if not name:
            return None
        p = last.parent / name
        return p if p.exists() else None
    except Exception:
        return None


def _load_payload(path: Path) -> Any:
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path, "r") as zf:
            # Prefer trades.json, else fall back to main json (contains trades inside)
            name = None
            for n in zf.namelist():
                if n.endswith("trades.json"):
                    name = n
                    break
            if name is None:
                cand = [n for n in zf.namelist() if n.lower().endswith(".json")]
                if not cand:
                    raise FileNotFoundError("No JSON found inside zip")
                name = sorted(cand)[0]
            return json.loads(zf.read(name).decode("utf-8"))
    else:
        return json.loads(path.read_text(encoding="utf-8"))


def _trades_df(payload: Any) -> pd.DataFrame:
    if isinstance(payload, list):
        df = pd.DataFrame(payload)
    elif isinstance(payload, dict):
        if isinstance(payload.get("trades"), list):
            df = pd.DataFrame(payload["trades"])
        else:
            # heuristic search
            def _find(obj):
                if isinstance(obj, list):
                    if obj and isinstance(obj[0], dict) and "pair" in obj[0]:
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
    # Timestamp columns
    for c in ("open_date_utc", "open_date"):
        if c in df.columns:
            df[c] = pd.to_datetime(df[c], utc=True, errors="coerce")
            if c == "open_date_utc":
                df["open_dt"] = df[c]
    for c in ("close_date_utc", "close_date"):
        if c in df.columns:
            df[c] = pd.to_datetime(df[c], utc=True, errors="coerce")
            if c == "close_date_utc":
                df["close_dt"] = df[c]
    if "open_dt" not in df.columns and "open_date" in df.columns:
        df["open_dt"] = pd.to_datetime(df["open_date"], utc=True, errors="coerce")
    if "close_dt" not in df.columns and "close_date" in df.columns:
        df["close_dt"] = pd.to_datetime(df["close_date"], utc=True, errors="coerce")

    # Profit ratio
    if "profit_ratio" in df.columns:
        df["profit_ratio"] = pd.to_numeric(df["profit_ratio"], errors="coerce").fillna(0.0)
    elif "close_profit" in df.columns:
        df["profit_ratio"] = pd.to_numeric(df["close_profit"], errors="coerce").fillna(0.0)
    else:
        if "open_rate" in df.columns and "close_rate" in df.columns:
            df["profit_ratio"] = pd.to_numeric(df["close_rate"], errors="coerce") / pd.to_numeric(df["open_rate"], errors="coerce") - 1.0
        else:
            df["profit_ratio"] = 0.0

    # Profit absolute
    if "profit_abs" in df.columns:
        df["profit_usdc"] = pd.to_numeric(df["profit_abs"], errors="coerce").fillna(0.0)
    elif "close_profit_abs" in df.columns:
        df["profit_usdc"] = pd.to_numeric(df["close_profit_abs"], errors="coerce").fillna(0.0)
    elif "stake_amount" in df.columns:
        df["profit_usdc"] = pd.to_numeric(df["stake_amount"], errors="coerce").fillna(0.0) * df["profit_ratio"]
    else:
        df["profit_usdc"] = df["profit_ratio"]

    # Duration
    if "open_dt" in df.columns and "close_dt" in df.columns:
        dt = (df["close_dt"] - df["open_dt"]).dt.total_seconds()
        df["duration_sec"] = pd.to_numeric(dt, errors="coerce").fillna(0.0)
    else:
        df["duration_sec"] = 0.0

    return df


def _format_timedelta(avg_seconds: float) -> str:
    try:
        td = timedelta(seconds=float(avg_seconds))
        # HH:MM:SS
        h, rem = divmod(int(td.total_seconds()), 3600)
        m, s = divmod(rem, 60)
        return f"{h}:{m:02d}:{s:02d}"
    except Exception:
        return "0:00:00"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", default=None, help="Backtest result zip/json. If omitted, use .last_result.json")
    ap.add_argument("--out", default="user_data/backtest_results/summary.txt", help="Output text file")
    ap.add_argument("--top", type=int, default=0, help="If >0, restrict to top-N pairs by total profit")
    args = ap.parse_args()

    in_path = Path(args.zip) if args.zip else _resolve_latest()
    if not in_path or not in_path.exists():
        raise FileNotFoundError("Backtest file not found. Provide --zip or run backtesting first.")

    payload = _load_payload(in_path)
    df = _trades_df(payload)
    if args.top and args.top > 0 and "pair" in df.columns:
        per_pair = df.groupby("pair")["profit_usdc"].sum().sort_values(ascending=False)
        keep = set(per_pair.head(int(args.top)).index)
        df = df[df["pair"].isin(keep)].copy()

    n = int(len(df))
    pr = df["profit_ratio"].to_numpy(dtype=float)
    pu = df["profit_usdc"].to_numpy(dtype=float)
    wins = int((pr > 0).sum())
    losses = n - wins
    winrate = wins / n if n else 0.0
    avg_pct = float(np.mean(pr) * 100.0) if n else 0.0
    total_usdc = float(np.sum(pu)) if n else 0.0
    total_pct = float(np.sum(pr) * 100.0) if n else 0.0
    worst = float(np.min(pr) * 100.0) if n else 0.0
    p01 = float(np.percentile(pr, 1) * 100.0) if n else 0.0
    p05 = float(np.percentile(pr, 5) * 100.0) if n else 0.0
    avg_dur = _format_timedelta(float(np.mean(df["duration_sec"])) if n else 0.0)

    # Optional sell_reason breakdown
    sr_txt = []
    if "sell_reason" in df.columns:
        by = df.groupby("sell_reason").agg(
            trades=("profit_ratio", "count"),
            avg_pct=("profit_ratio", lambda x: float(np.mean(x)) * 100.0),
            total_usdc=("profit_usdc", "sum"),
        ).sort_values("total_usdc", ascending=False)
        sr_txt.append("\nExit Reasons:\n")
        for idx, row in by.iterrows():
            sr_txt.append(
                f"- {idx}: trades={int(row['trades'])}, avg%={row['avg_pct']:.2f}, total USDC={row['total_usdc']:.3f}"
            )

    lines = [
        f"Backtest file: {in_path}",
        f"Top-N filter: {args.top if args.top else 'None'}",
        "",
        "SUMMARY:",
        f"- Trades: {n}",
        f"- Winrate: {winrate:.2%} (wins={wins}, losses={losses})",
        f"- Total Profit USDC: {total_usdc:.3f}",
        f"- Total Profit %: {total_pct:.2f}",
        f"- Avg Profit %: {avg_pct:.2f}",
        f"- Worst Trade %: {worst:.2f}",
        f"- Tail (p01)%: {p01:.2f}, p05%: {p05:.2f}",
        f"- Avg Duration: {avg_dur}",
    ]
    if sr_txt:
        lines.extend(sr_txt)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote summary: {out_path}")


if __name__ == "__main__":
    main()

