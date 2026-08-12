"""Anomaly detection — Isolation Forest over a 4-feature telemetry tuple.

Features (encoded 0/1):
    0: firewall_enabled
    1: antivirus_active
    2: password_compliant
    3: is_windows

The model is trained at startup on a nominal baseline. Production deployments
should retrain on real telemetry and persist via joblib (see TODO).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import NamedTuple

import joblib
import numpy as np
from sklearn.ensemble import IsolationForest

from app.logging_config import get_logger

log = get_logger(__name__)


class PredictionResult(NamedTuple):
    """Prediction label and raw anomaly score."""

    label: str  # "Normal" or "Anomalous"
    score: float  # sklearn anomaly score (negative = more anomalous)


@dataclass
class AnomalyModel:
    model: IsolationForest

    def _encode(self, firewall: str, antivirus: str, password: str, os_version: str) -> np.ndarray:
        return np.array(
            [
                [
                    1 if firewall == "Enabled" else 0,
                    1 if antivirus == "Active" else 0,
                    1 if password == "Compliant" else 0,
                    1 if "Windows" in os_version else 0,
                ]
            ],
            dtype=np.int64,
        )

    def predict(self, firewall: str, antivirus: str, password: str, os_version: str) -> str:
        """Return 'Normal' or 'Anomalous'."""
        return self.predict_with_score(firewall, antivirus, password, os_version).label

    def predict_with_score(
        self,
        firewall: str,
        antivirus: str,
        password: str,
        os_version: str,
    ) -> PredictionResult:
        """Return label and raw anomaly score for Prometheus/observability."""
        features = self._encode(firewall, antivirus, password, os_version)
        prediction = self.model.predict(features)
        raw_score = float(self.model.score_samples(features)[0])
        label = "Anomalous" if prediction[0] == -1 else "Normal"
        return PredictionResult(label=label, score=raw_score)


def train_baseline(contamination: float = 0.02, seed: int = 42) -> AnomalyModel:
    """Train on a synthetic nominal baseline.

    TODO(prod): replace with a model trained on real telemetry. Persist via
    joblib.dump(model, settings.ml_model_path) and load instead of retraining.
    """
    log.info("training_anomaly_model", contamination=contamination, seed=seed)

    # Synthetic baseline: 980 nominal (all controls on, Windows) + 20 noisy outliers.
    nominal = np.ones((980, 4), dtype=np.int64)
    rng = np.random.default_rng(seed=seed)
    outliers = rng.choice([0, 1], size=(20, 4), p=[0.3, 0.7]).astype(np.int64)
    training = np.vstack([nominal, outliers])

    model = IsolationForest(
        n_estimators=100,
        contamination=contamination,
        random_state=seed,
    )
    model.fit(training)
    log.info("anomaly_model_trained")
    return AnomalyModel(model=model)


def load_or_train(model_path: str, contamination: float, seed: int = 42) -> AnomalyModel:
    """Load a persisted model if present, otherwise train and persist."""
    try:
        model = joblib.load(model_path)
        log.info("anomaly_model_loaded", path=model_path)
        return AnomalyModel(model=model)
    except (FileNotFoundError, Exception) as exc:
        log.info("anomaly_model_train_fallback", error=str(exc))
        trained = train_baseline(contamination=contamination, seed=seed)
        try:
            joblib.dump(trained.model, model_path)
        except Exception as dump_exc:
            log.warning("anomaly_model_persist_failed", error=str(dump_exc))
        return trained
