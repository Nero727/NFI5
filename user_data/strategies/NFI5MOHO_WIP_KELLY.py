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
    # Tell Freqtrade to use custom_stake_amount()
    use_custom_stake_amount: bool = True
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
                    'per_pair_f': {},
                    'kelly_fraction': 0.25,
                    'f_max': 0.02,
                    'base_risk_usd': 10.0,
                    'min_stake': 0.0,   # allow Kelly to size down if needed
                    'max_stake': 500.0,
                    'fallback_f': 0.0,
                }
        return self._kelly_cache

    # FT 2025.x signature: no current_profit
    def custom_stake_amount(self, pair, current_time, current_rate,
                            min_stake, max_stake, **kwargs) -> float:
        k = self._load_kelly()

        f = float(k.get('per_pair_f', {}).get(pair, k.get('fallback_f', 0.0)))
        f_max = float(k.get('f_max', 0.02))
        stoploss = abs(float(getattr(self, 'stoploss', -0.15))) or 0.15

        # Risk budget divided by SL distance
        base = float(k.get('base_risk_usd', 10.0)) / stoploss

        # Fractional Kelly scaled and capped
        scale = 0.0 if f_max <= 0 else max(0.0, min(1.0, f / f_max))
        stake_raw = base * scale

        # Use bot min/max; optionally cap by Kelly max_stake
        lo = float(min_stake)
        hi = float(max_stake)
        kmax = k.get('max_stake', None)
        if kmax is not None:
            try:
                hi = min(hi, float(kmax))
            except Exception:
                pass

        return float(max(lo, min(hi, stake_raw)))
