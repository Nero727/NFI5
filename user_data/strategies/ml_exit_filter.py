import json
import math
from pathlib import Path
from typing import Dict, List, Optional


class MLExitFilter:
    """
    Lightweight ML inference helper for exit decisions.

    - Looks for a model under `user_data/models/` next to the strategies folder.
    - Supports:
        1) A simple logistic-linear JSON model with fields:
           {"type": "linear_logistic", "feature_names": [...], "coef": [...], "intercept": float}
        2) Optionally, a scikit-learn/joblib model at `exit_filter_sklearn.joblib` (if joblib is installed).

    Returns probability that the next horizon is unfavorable ("bad").
    """

    def __init__(self, model_path: Optional[Path] = None) -> None:
        base_dir = Path(__file__).resolve().parents[1]  # user_data
        models_dir = base_dir / "models"

        # Try explicit path first, otherwise probe defaults
        self._model_path: Optional[Path] = model_path
        self._model_type: Optional[str] = None
        self._feature_names: List[str] = []
        self._coef: Optional[List[float]] = None
        self._intercept: float = 0.0
        self._sk_model = None

        if self._model_path is None:
            # Prefer sklearn joblib if present; else JSON linear
            sklearn_path = models_dir / "exit_filter_sklearn.joblib"
            json_path = models_dir / "exit_filter_linear.json"
            if sklearn_path.exists():
                self._model_path = sklearn_path
            elif json_path.exists():
                self._model_path = json_path

        if self._model_path and self._model_path.suffix.lower() == ".joblib":
            # Lazy import to avoid hard dependency
            try:
                import joblib  # type: ignore
            except Exception:
                self._model_path = None
            else:
                try:
                    self._sk_model = joblib.load(self._model_path)
                    self._model_type = "sklearn"
                except Exception:
                    self._sk_model = None
                    self._model_path = None

        if self._model_path and self._model_path.suffix.lower() == ".json" and self._sk_model is None:
            try:
                payload = json.loads(self._model_path.read_text(encoding="utf-8"))
                if payload.get("type") == "linear_logistic":
                    self._model_type = "linear_logistic"
                    self._feature_names = list(payload.get("feature_names", []))
                    self._coef = list(payload.get("coef", []))
                    self._intercept = float(payload.get("intercept", 0.0))
                    if len(self._feature_names) != len(self._coef):
                        # Invalid model -> disable
                        self._model_type = None
                        self._coef = None
                        self._feature_names = []
                else:
                    self._model_type = None
            except Exception:
                self._model_type = None

    def available(self) -> bool:
        return self._model_type is not None

    @staticmethod
    def _sigmoid(x: float) -> float:
        try:
            return 1.0 / (1.0 + math.exp(-x))
        except OverflowError:
            return 0.0 if x < 0 else 1.0

    def predict_bad_prob(self, features: Dict[str, float]) -> Optional[float]:
        """
        Predict probability that near-future return is unfavorable.

        features: mapping of feature name to value. Missing features are treated as 0.
        Returns None if no model available.
        """
        if not self.available():
            return None

        if self._model_type == "sklearn" and self._sk_model is not None:
            # Build feature vector in model's expected order if possible, otherwise rely on model to handle order
            try:
                import numpy as np  # type: ignore
            except Exception:
                return None
            try:
                # Try to use get_feature_names_out if present
                if hasattr(self._sk_model, "feature_names_in_"):
                    names = list(self._sk_model.feature_names_in_)  # type: ignore[attr-defined]
                    x = np.array([[features.get(n, 0.0) for n in names]], dtype=float)
                else:
                    # Fall back to arbitrary but stable ordering
                    names = sorted(features.keys())
                    x = np.array([[features.get(n, 0.0) for n in names]], dtype=float)
                if hasattr(self._sk_model, "predict_proba"):
                    proba = self._sk_model.predict_proba(x)
                    # Assume class 1 is "bad"
                    return float(proba[0, 1])
                elif hasattr(self._sk_model, "predict"):
                    y = self._sk_model.predict(x)
                    # Map score to 0..1 if possible
                    y0 = float(y[0])
                    # If output already prob-like
                    if 0.0 <= y0 <= 1.0:
                        return y0
                    # Else squash
                    return self._sigmoid(y0)
            except Exception:
                return None

        if self._model_type == "linear_logistic" and self._coef is not None:
            z = self._intercept
            for name, w in zip(self._feature_names, self._coef):
                z += float(features.get(name, 0.0)) * float(w)
            return self._sigmoid(z)

        return None

