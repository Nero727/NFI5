from __future__ import annotations
import json
from pathlib import Path
try:
    from NFI5MOHO_WIP import NFI5MOHO_WIP  # type: ignore
except Exception:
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
                self._kelly_cache = {
                    'per_pair_f': {}, 'kelly_fraction': 0.25, 'f_max': 0.02,
                    'base_risk_usd': 10.0, 'min_stake': 10.0, 'max_stake': 500.0,
                    'fallback_f': 0.0
                }
        return self._kelly_cache

    def custom_stake_amount(self, pair, current_time, current_rate, current_profit,
                            min_stake, max_stake, **kwargs) -> float:
        k = self._load_kelly()
        f = float(k.get('per_pair_f', {}).get(pair, k.get('fallback_f', 0.0)))
        f_max = float(k.get('f_max', 0.02))
        stoploss = abs(float(getattr(self, 'stoploss', -0.15))) or 0.15
        base = float(k.get('base_risk_usd', 10.0)) / stoploss
        scale = 0.0 if f_max <= 0 else max(0.0, min(1.0, f / f_max))
        stake = base * scale
        lo = max(float(min_stake), float(k.get('min_stake', min_stake)))
        hi = min(float(max_stake), float(k.get('max_stake', max_stake)))
        return float(max(lo, min(hi, stake)))
