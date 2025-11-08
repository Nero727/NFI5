from __future__ import annotations
import json
from pathlib import Path
from datetime import timedelta

try:
    from NFI5MOHO_WIP import NFI5MOHO_WIP  # type: ignore
except Exception:
    from user_data.strategies.NFI5MOHO_WIP import NFI5MOHO_WIP  # type: ignore

class NFI5MOHO_WIP_KELLY(NFI5MOHO_WIP):
    use_custom_stake_amount: bool = True
    _kelly_cache = {}

    @staticmethod
    def _prev_month_key(dt):
        prev = (dt.replace(day=1) - timedelta(days=1)).replace(day=1)
        return prev.strftime('%Y%m')

    def _load_kelly_for_key(self, key_yyyymm: str):
        if key_yyyymm in self._kelly_cache:
            return self._kelly_cache[key_yyyymm]
        base = self.config.get('user_data_dir', 'user_data')
        month_file   = Path(base) / 'models' / f'kelly_params_{key_yyyymm}.json'
        default_file = Path(base) / 'models' / 'kelly_params.json'
        k = None
        try:
            if month_file.exists():
                k = json.loads(month_file.read_text(encoding='utf-8'))
            elif default_file.exists():
                k = json.loads(default_file.read_text(encoding='utf-8'))
        except Exception:
            k = None
        if not k:
            k = {
                'per_pair_f': {},
                'kelly_fraction': 0.25,
                'f_max': 1.0,
                'base_risk_usd': 10.0,
                'min_stake': 0.0,
                'max_stake': 500.0,
                'fallback_f': 0.0,
            }
        self._kelly_cache[key_yyyymm] = k
        return k

    # FT 2025.x signature (no current_profit)
    def custom_stake_amount(self, pair, current_time, current_rate,
                            min_stake, max_stake, **kwargs) -> float:
        key = self._prev_month_key(current_time)
        k = self._load_kelly_for_key(key)

        f = float(k.get('per_pair_f', {}).get(pair, k.get('fallback_f', 0.0)))
        f_max = float(k.get('f_max', 1.0))
        stoploss = abs(float(getattr(self, 'stoploss', -0.15))) or 0.15
        base = float(k.get('base_risk_usd', 10.0)) / stoploss

        scale = 0.0 if f_max <= 0 else max(0.0, min(1.0, f / f_max))
        stake_raw = base * scale

        lo = float(min_stake)
        hi = float(max_stake)
        kmax = k.get('max_stake', None)
        if kmax is not None:
            try:
                hi = min(hi, float(kmax))
            except Exception:
                pass
        return float(max(lo, min(hi, stake_raw)))
