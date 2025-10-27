from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

# Freqtrade loads strategies as modules from a path, not as a package.
# Therefore, use a direct import without relative prefix.
try:
    from NFI5MOHO_WIP import NFI5MOHO_WIP  # type: ignore
except Exception:  # pragma: no cover - fallback for some environments
    # Attempt absolute dotted path if PYTHONPATH includes user_data
    from user_data.strategies.NFI5MOHO_WIP import NFI5MOHO_WIP  # type: ignore


class NFI5MOHO_WIP_KELLY(NFI5MOHO_WIP):
    """
    Kelly-sized variant of NFI5MOHO_WIP.

    Reads per-pair fractional Kelly parameters from
    `user_data/models/kelly_params.json` with this structure:

    {
      "per_pair_f": {"BTC/USDC": 0.005, ...},
      "kelly_fraction": 0.25,
      "f_max": 0.02,
      "base_risk_usd": 10.0,
      "min_stake": 10.0,
      "max_stake": 500.0,
      "fallback_f": 0.0
    }

    Sizing rule (conservative):
      - Base stake ~ base_risk_usd / |stoploss|
      - Scale by min(1, f / f_max)
      - Clamp to [min_stake, max_stake] and exchange bounds
    """

    _kelly_cache: Dict[str, Any] | None = None

    def _load_kelly_params(self) -> Dict[str, Any]:
        if self._kelly_cache is not None:
            return self._kelly_cache

        # Resolve user_data dir from config, fallback to ./user_data
        user_data_dir = Path(self.config.get('user_data_dir', 'user_data'))
        path = user_data_dir / 'models' / 'kelly_params.json'
        params: Dict[str, Any]
        try:
            params = json.loads(path.read_text(encoding='utf-8'))
        except Exception:
            params = {
                'per_pair_f': {},
                'kelly_fraction': 0.25,
                'f_max': 0.02,
                'base_risk_usd': 10.0,
                'min_stake': 10.0,
                'max_stake': 500.0,
                'fallback_f': 0.0,
            }
        self._kelly_cache = params
        return params

    # Freqtrade hook for per-trade stake sizing
    def custom_stake_amount(
        self,
        pair: str,
        current_time,
        current_rate: float,
        current_profit: float,
        min_stake: float,
        max_stake: float,
        **kwargs,
    ) -> float:
        params = self._load_kelly_params()
        per_pair = params.get('per_pair_f', {}) or {}
        f_max = float(params.get('f_max', 0.02))
        f = float(per_pair.get(pair, params.get('fallback_f', 0.0)))

        # Risk-based base stake from configured stoploss distance
        stoploss = abs(float(getattr(self, 'stoploss', -0.15))) or 0.15
        base_risk_usd = float(params.get('base_risk_usd', 10.0))
        base_stake = base_risk_usd / stoploss

        # Scale by fractional Kelly with cap and floor at 0
        scale = 0.0 if f_max <= 0 else max(0.0, min(1.0, f / f_max))
        stake = base_stake * scale

        # Clamp to both strategy-config and exchange-provided bounds
        lo = max(float(min_stake), float(params.get('min_stake', min_stake)))
        hi = min(float(max_stake), float(params.get('max_stake', max_stake)))
        stake = max(lo, min(hi, stake))

        return float(stake)
