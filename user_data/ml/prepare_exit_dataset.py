"""
Build a per-candle exit dataset from Freqtrade backtest trades for NFI5MOHO_WIP.

What it does
- Loads the most recent backtest trades JSON from user_data/backtest_results.
- Loads 5m and 1h OHLCV from user_data/data/binance/*-5m.feather and *-1h.feather.
- Recomputes key indicators similar to the strategy (EMA, RSI, MFI, EWO, CHOP).
- For each open trade, samples each 5m candle from entry until close-horizon and
  creates a row with features at time t and a label indicating whether
  the next `horizon_bars` suffered a loss worse than `bad_return_thr`.

Outputs
- CSV at user_data/models/exit_dataset.csv

Usage (run inside your venv):
  python -m user_data.ml.prepare_exit_dataset --horizon 12 --bad-thr -0.012

Notes
- This script is defensive and skips pairs/data it cannot parse.
- Adjust horizon and thresholds to taste.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict, Optional, Tuple, Any
import zipfile

import numpy as np
import pandas as pd


def find_latest_trades_file(root: Path) -> Optional[Path]:
    bt = root / "user_data" / "backtest_results"
    if not bt.exists():
        return None
    # Prefer explicit trades-*.json
    cands = sorted(bt.rglob("trades-*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    if cands:
        return cands[0]
    # Fallback: any trades.json
    cands = sorted(bt.rglob("*trades.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    if cands:
        return cands[0]
    # Fallback: latest zipped backtest result
    zips = sorted(bt.glob("backtest-result-*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
    if zips:
        return zips[0]
    return None


def load_trades(path: Path) -> pd.DataFrame:
    # Try JSON list
    if path.suffix.lower() == ".csv":
        df = pd.read_csv(path)
    elif path.suffix.lower() == ".zip":
        # Inspect zip for a JSON that contains trades.
        with zipfile.ZipFile(path, 'r') as zf:
            names = zf.namelist()
            # Prefer specific trades.json, else backtest-result-*.json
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
                raise FileNotFoundError("No JSON found inside zip")
            with zf.open(name) as f:
                payload = json.loads(f.read().decode('utf-8'))

            # Extract trades robustly from various possible layouts
            trades_list: Optional[list] = None
            if isinstance(payload, list):
                # Already list of trades
                trades_list = payload
            elif isinstance(payload, dict):
                # Common: top-level 'trades'
                if isinstance(payload.get('trades'), list):
                    trades_list = payload['trades']
                else:
                    # Try deep search for a list of dicts with trade-like keys
                    def _find_trades(obj: Any) -> Optional[list]:
                        if isinstance(obj, list):
                            if obj and isinstance(obj[0], dict) and {'pair', 'open_rate'} & set(obj[0].keys()):
                                return obj
                            for it in obj:
                                res = _find_trades(it)
                                if res is not None:
                                    return res
                        elif isinstance(obj, dict):
                            for v in obj.values():
                                res = _find_trades(v)
                                if res is not None:
                                    return res
                        return None

                    trades_list = _find_trades(payload)

            if not trades_list:
                raise FileNotFoundError("No trades data found inside backtest zip JSON")
            df = pd.DataFrame(trades_list)
    else:
        try:
            with path.open("r", encoding="utf-8") as f:
                payload = json.load(f)
            if isinstance(payload, list):
                df = pd.DataFrame(payload)
            else:
                # Try json lines
                df = pd.read_json(path, lines=True)
        except Exception:
            # Fallback: json lines
            df = pd.read_json(path, lines=True)
    # Normalize timestamps
    for c in ("open_date", "close_date", "open_date_utc", "close_date_utc"):
        if c in df.columns:
            df[c] = pd.to_datetime(df[c], utc=True, errors="coerce")
    if "open_date_utc" in df.columns:
        df["open_dt"] = df["open_date_utc"]
    else:
        df["open_dt"] = df["open_date"]
    if "close_date_utc" in df.columns:
        df["close_dt"] = df["close_date_utc"]
    else:
        df["close_dt"] = df["close_date"]
    return df.dropna(subset=["open_dt", "close_dt", "pair"]).copy()


def load_ohlcv_feather(data_dir: Path, pair_token: str, tf: str) -> Optional[pd.DataFrame]:
    # Freqtrade feather naming: BASE_QUOTE-5m.feather
    fname = f"{pair_token}-{tf}.feather"
    fpath = data_dir / "binance" / fname
    if not fpath.exists():
        return None
    try:
        df = pd.read_feather(fpath)
        # Standardize
        if "date" in df.columns:
            df["date"] = pd.to_datetime(df["date"], utc=True, errors="coerce")
            df = df.sort_values("date")
            df = df.set_index("date", drop=True)
        return df[["open", "high", "low", "close", "volume"]].copy()
    except Exception:
        return None


def ema(series: pd.Series, span: int) -> pd.Series:
    return series.ewm(span=span, adjust=False).mean()


def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    up = delta.clip(lower=0)
    down = -delta.clip(upper=0)
    ma_up = up.ewm(com=period - 1, adjust=False).mean()
    ma_down = down.ewm(com=period - 1, adjust=False).mean()
    rs = ma_up / (ma_down + 1e-12)
    return 100 - (100 / (1 + rs))


def mfi(df: pd.DataFrame, period: int = 14) -> pd.Series:
    tp = (df["high"] + df["low"] + df["close"]) / 3.0
    mf = tp * df["volume"].fillna(0.0)
    direction = np.sign(tp.diff().fillna(0.0))
    pos_mf = (mf * (direction > 0)).rolling(period).sum()
    neg_mf = (mf * (direction < 0)).rolling(period).sum().abs()
    mr = pos_mf / (neg_mf + 1e-12)
    return 100 - (100 / (1 + mr))


def chopiness(df: pd.DataFrame, period: int = 14) -> pd.Series:
    tr = (df[["high", "close"]].shift().max(axis=1) - df[["low", "close"]].shift().min(axis=1)).abs()
    atr = tr.rolling(period).sum()
    hh = df["high"].rolling(period).max()
    ll = df["low"].rolling(period).min()
    # Avoid divide-by-zero and log10(0)
    denom = (hh - ll)
    ratio = (atr / denom.replace(0, np.nan)).replace([np.inf, -np.inf], np.nan)
    ratio = ratio.clip(lower=1e-12)
    return 100 * np.log10(ratio) / np.log10(period)


def ewo(df: pd.DataFrame, fast: int = 50, slow: int = 200) -> pd.Series:
    e1 = ema(df["close"], fast)
    e2 = ema(df["close"], slow)
    return (e1 - e2) / df["close"] * 100.0


def compute_features(df5: pd.DataFrame, df1h: pd.DataFrame) -> pd.DataFrame:
    out = df5.copy()
    out["ema_20"] = ema(out["close"], 20)
    out["ema_50"] = ema(out["close"], 50)
    out["ema_200"] = ema(out["close"], 200)
    out["rsi"] = rsi(out["close"], 14)
    out["mfi"] = mfi(out, 14)
    out["ewo"] = ewo(out)
    out["chop"] = chopiness(out, 14)

    # Merge 1h RSI onto 5m
    df1 = pd.DataFrame(index=df1h.index)
    df1["rsi_1h"] = rsi(df1h["close"], 14)
    out = out.merge(df1[["rsi_1h"]], left_index=True, right_index=True, how="left")
    out["rsi_1h"] = out["rsi_1h"].ffill()
    return out


def label_future_min_return(closes: pd.Series, horizon: int, thr: float) -> pd.Series:
    # Future min close over next horizon bars
    fut_min = closes.shift(-1).rolling(horizon, min_periods=1).min()
    ret_min = (fut_min - closes) / closes
    return (ret_min <= thr).astype(int)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--horizon", type=int, default=12, help="Future horizon in 5m bars (12=60m)")
    parser.add_argument("--bad-thr", type=float, default=-0.012, help="Bad label threshold (e.g., -0.012 = -1.2%)")
    parser.add_argument("--max-bars-per-trade", type=int, default=12 * 24, help="Cap samples per trade (default 24h)")
    parser.add_argument("--trades", type=str, default=None, help="Path to trades JSON/CSV (optional)")
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[2]
    data_dir = root / "user_data" / "data"
    models_dir = root / "user_data" / "models"
    models_dir.mkdir(parents=True, exist_ok=True)

    trades_path = Path(args.trades) if args.trades else find_latest_trades_file(root)
    if trades_path is None:
        print("No trades file found. Run backtesting with --export trades first.")
        return
    print(f"Using trades file: {trades_path}")
    trades = load_trades(trades_path)

    rows = []
    # Group by pair to avoid reloading candles repeatedly
    for pair, g in trades.groupby("pair"):
        token = pair.replace("/", "_")
        df5 = load_ohlcv_feather(data_dir, token, "5m")
        df1h = load_ohlcv_feather(data_dir, token, "1h")
        if df5 is None or df1h is None or df5.empty or df1h.empty:
            print(f"Skip {pair}: missing OHLCV")
            continue
        feats = compute_features(df5, df1h)

        for _, tr in g.iterrows():
            start_ts = pd.Timestamp(tr["open_dt"]).tz_convert("UTC")
            end_ts = pd.Timestamp(tr["close_dt"]).tz_convert("UTC")
            sub = feats.loc[(feats.index >= start_ts) & (feats.index <= end_ts)].copy()
            if sub.empty:
                continue
            # Rolling maxima for retrace feature
            sub["max_close_since_entry"] = sub["close"].cummax()
            sub["current_profit"] = (sub["close"] / float(tr["open_rate"])) - 1.0
            sub["max_profit"] = (sub["max_close_since_entry"] / float(tr["open_rate"])) - 1.0
            sub["retrace"] = np.maximum(0.0, sub["max_profit"] - np.maximum(sub["current_profit"], 0.0))

            # Labels
            sub["y_bad"] = label_future_min_return(sub["close"], args.horizon, args.bad_thr)

            # Downsample if very long trades
            if len(sub) > args.max_bars_per_trade:
                sub = sub.iloc[: args.max_bars_per_trade]

            # Keep needed columns
            keep = [
                "rsi",
                "rsi_1h",
                "mfi",
                "ewo",
                "chop",
                "ema_20",
                "ema_50",
                "ema_200",
                "close",
                "retrace",
                "y_bad",
            ]
            sub = sub[keep].copy()
            sub["ema_rel_20"] = sub["close"] / sub["ema_20"].replace(0, np.nan)
            sub["ema_rel_50"] = sub["close"] / sub["ema_50"].replace(0, np.nan)
            sub["ema_rel_200"] = sub["close"] / sub["ema_200"].replace(0, np.nan)
            sub = sub.drop(columns=["ema_20", "ema_50", "ema_200", "close"]).replace([np.inf, -np.inf], np.nan).fillna(0.0)

            sub["pair"] = pair
            sub["ts"] = sub.index
            rows.append(sub)

    if not rows:
        print("No rows collected. Check data availability and trades content.")
        return

    out = pd.concat(rows).reset_index(drop=True)
    out_path = models_dir / "exit_dataset.csv"
    out.to_csv(out_path, index=False)
    print(f"Wrote dataset: {out_path} ({len(out)} rows)")


if __name__ == "__main__":
    main()
