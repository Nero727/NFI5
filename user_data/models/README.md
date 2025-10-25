ML Exit Filter Models

Place your model files here if you want to enable the optional ML-based exit in the strategy.

Supported formats
- exit_filter_sklearn.joblib: A scikit-learn model with `predict_proba` or `predict`. Feature order is taken from `feature_names_in_` if present; otherwise, the strategy builds a vector from the provided features.
- exit_filter_linear.json: A minimal logistic-linear model with the following schema:

  {
    "type": "linear_logistic",
    "feature_names": ["rsi", "rsi_1h", "mfi", "ewo", "ema_rel_20", "ema_rel_50", "ema_rel_200", "retrace", "chop"],
    "coef": [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
    "intercept": 0.0
  }

Features provided by the strategy at decision time
- rsi, rsi_1h, mfi, ewo, chop
- ema_rel_20, ema_rel_50, ema_rel_200: close divided by EMA values on 5m
- retrace: max(0, max_profit_since_entry - max(current_profit, 0))

Integration usage
- In the strategy, the ML exit is disabled by default.
- To use it, put a compatible model here and set `ml_exit_enable` to true via ask_strategy or by editing the strategy parameters.
- The strategy will only consult the model for trades older than `ml_exit_min_age_minutes` and where current profit is between `ml_exit_profit_min` and `ml_exit_profit_max`.

Training tip
- Label negative outcomes over your chosen horizon (e.g., 30–60m forward return < 0) and train a classifier. Save with joblib or export to the JSON schema above.

