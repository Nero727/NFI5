"""
Train a minimal logistic model for the ML exit filter using only numpy/pandas.

Input
- user_data/models/exit_dataset.csv (from prepare_exit_dataset.py)

Output
- user_data/models/exit_filter_linear.json (coef/intercept for ml_exit_filter)

Usage
  python -m user_data.models.train_exit_linear --target y_bad --valid-ratio 0.2

Notes
- We fit via simple SGD with L2 regularization; no external ML libs needed.
- We standardize features internally then fold scaling into the exported coef/intercept.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import List, Tuple

import numpy as np
import pandas as pd


def train_valid_split_time(df: pd.DataFrame, valid_ratio: float = 0.2) -> Tuple[pd.DataFrame, pd.DataFrame]:
    df = df.sort_values("ts") if "ts" in df.columns else df.copy()
    n = len(df)
    cut = max(1, int(n * (1 - valid_ratio)))
    return df.iloc[:cut].copy(), df.iloc[cut:].copy()


def standardize(x: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    mu = x.mean(axis=0)
    sigma = x.std(axis=0)
    sigma[sigma == 0] = 1.0
    xs = (x - mu) / sigma
    return xs, mu, sigma


def sigmoid(z: np.ndarray) -> np.ndarray:
    z = np.clip(z, -50, 50)
    return 1.0 / (1.0 + np.exp(-z))


def logistic_sgd(x: np.ndarray, y: np.ndarray, l2: float = 1e-4, lr: float = 0.1, epochs: int = 50, batch: int = 4096) -> Tuple[np.ndarray, float]:
    n, d = x.shape
    w = np.zeros(d)
    b = 0.0
    idx = np.arange(n)
    for _ in range(epochs):
        np.random.shuffle(idx)
        for i in range(0, n, batch):
            j = idx[i : i + batch]
            xb = x[j]
            yb = y[j]
            p = sigmoid(xb @ w + b)
            # Gradients
            g_w = xb.T @ (p - yb) / len(j) + l2 * w
            g_b = (p - yb).mean()
            w -= lr * g_w
            b -= lr * g_b
    return w, b


def evaluate(x: np.ndarray, y: np.ndarray, w: np.ndarray, b: float, thr: float = 0.5) -> Tuple[float, float, float]:
    p = sigmoid(x @ w + b)
    pred = (p >= thr).astype(int)
    acc = (pred == y).mean()
    # Precision/recall guarded against div by zero
    tp = np.sum((pred == 1) & (y == 1))
    fp = np.sum((pred == 1) & (y == 0))
    fn = np.sum((pred == 0) & (y == 1))
    prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    return acc, prec, rec


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", default=None, help="Path to dataset CSV (default: user_data/models/exit_dataset.csv)")
    parser.add_argument("--target", default="y_bad", help="Target column name")
    parser.add_argument("--valid-ratio", type=float, default=0.2, help="Validation split ratio by time order")
    parser.add_argument("--l2", type=float, default=1e-4, help="L2 regularization strength")
    parser.add_argument("--lr", type=float, default=0.1, help="Learning rate")
    parser.add_argument("--epochs", type=int, default=60, help="Training epochs")
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[2]
    models_dir = root / "user_data" / "models"
    csv_path = Path(args.csv) if args.csv else (models_dir / "exit_dataset.csv")
    if not csv_path.exists():
        print(f"Dataset not found: {csv_path}. Run prepare_exit_dataset.py first.")
        return

    df = pd.read_csv(csv_path)
    if args.target not in df.columns:
        print(f"Target '{args.target}' not found in dataset.")
        return

    # Features expected by ml_exit_filter
    feature_names = [
        "rsi",
        "rsi_1h",
        "mfi",
        "ewo",
        "ema_rel_20",
        "ema_rel_50",
        "ema_rel_200",
        "retrace",
        "chop",
    ]
    for f in feature_names:
        if f not in df.columns:
            print(f"Missing feature in dataset: {f}")
            return

    # Train/valid split
    train_df, valid_df = train_valid_split_time(df, args.valid_ratio)

    x_tr = train_df[feature_names].values.astype(float)
    y_tr = train_df[args.target].values.astype(int)
    x_va = valid_df[feature_names].values.astype(float)
    y_va = valid_df[args.target].values.astype(int)

    # Standardize and fit
    x_tr_s, mu, sigma = standardize(x_tr)
    w_s, b_s = logistic_sgd(x_tr_s, y_tr, l2=args.l2, lr=args.lr, epochs=args.epochs)

    # Fold scaling into raw-coef space: w' = w_s / sigma; b' = b_s - sum(w_s * mu / sigma)
    w = w_s / sigma
    b = b_s - float(np.sum(w_s * (mu / sigma)))

    # Eval
    acc_tr, prec_tr, rec_tr = evaluate(x_tr, y_tr, w, b)
    acc_va, prec_va, rec_va = evaluate(x_va, y_va, w, b)
    print(f"Train acc={acc_tr:.3f} prec={prec_tr:.3f} rec={rec_tr:.3f}")
    print(f"Valid acc={acc_va:.3f} prec={prec_va:.3f} rec={rec_va:.3f}")

    # Save model JSON compatible with ml_exit_filter
    model = {
        "type": "linear_logistic",
        "feature_names": feature_names,
        "coef": [float(v) for v in w.tolist()],
        "intercept": float(b),
    }
    out_path = models_dir / "exit_filter_linear.json"
    out_path.write_text(json.dumps(model, indent=2), encoding="utf-8")
    print(f"Saved model: {out_path}")


if __name__ == "__main__":
    main()

