from __future__ import annotations
import json
from pathlib import Path

# Prefer plain import (Freqtrade adds --strategy-path directly to sys.path)
try:
    from NFI5MOHO_WIP import NFI5MOHO_WIP  # type: ignore
except Exception:
    # Fallback for notebook/local execution
    from user_data.strategies.NFI5MOHO_WIP import NFI5MOHO_WIP  # type: ignore

class NFI5MOHO_WIP_KELLY(NFI5MOHO_WIP):
    _kelly_cache = None

    def _load_kelly(self):
        if self._kelly_cache is None:
            base = self.config.get('user_data_dir', 'user_data')
            path = Path(base) / 'models' / 'kelly_params.json'
            try:
                self._kelly_cache = json.loads(path.read_text(encoding='utf-8'))
            except Exception:
                # Safe defaults if params file is missing
                self._kelly_cache = {
                    'per_pair_f': {},          # pair -> kelly fraction (raw f*)
                    'kelly_fraction': 0.25,    # applied multiplier (1/4 Kelly)
                    'f_max': 0.02,             # max allowed position fraction
                    'base_risk_usd': 10.0,     # risk budget (pre-stoploss)
                    'min_stake': 10.0,         # stake floor
                    'max_stake': 500.0,        # stake cap
                    'fallback_f': 0.0          # f* when pair not found
                }
        return self._kelly_cache

    def custom_stake_amount(self, pair, current_time, current_rate, current_profit,
                            min_stake, max_stake, **kwargs) -> float:
        # Load params (cached)
        k = self._load_kelly()

        # Kelly fraction for this pair
        f = float(k.get('per_pair_f', {}).get(pair, k.get('fallback_f', 0.0)))
        f_max = float(k.get('f_max', 0.02))

        # Base risk scaling by stoploss (use your strategy's stoploss; default 0.15)
        stoploss = abs(float(getattr(self, 'stoploss', -0.15))) or 0.15
        base = float(k.get('base_risk_usd', 10.0)) / stoploss

        # Scale stake by (f / f_max), clamped to 0..1
        scale = 0.0 if f_max <= 0 else max(0.0, min(1.0, f / f_max))
        stake = base * scale

        # Enforce stake bounds (use bot min/max and Kelly min/max)
        lo = max(float(min_stake), float(k.get('min_stake', min_stake)))
        hi = min(float(max_stake), float(k.get('max_stake', max_stake)))
        return float(max(lo, min(hi, stake)))
