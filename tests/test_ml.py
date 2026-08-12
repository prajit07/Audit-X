"""Tests for app.ml (anomaly detection model)."""

from __future__ import annotations

from pathlib import Path


class TestTrainBaseline:
    def test_returns_working_model(self) -> None:
        from app.ml import train_baseline

        model = train_baseline(contamination=0.02, seed=42)
        assert model is not None
        result = model.predict("Enabled", "Active", "Compliant", "Windows 11")
        assert result in ("Normal", "Anomalous")

    def test_fully_compliant_is_normal(self) -> None:
        from app.ml import train_baseline

        model = train_baseline(contamination=0.02, seed=42)
        assert model.predict("Enabled", "Active", "Compliant", "Windows 11") == "Normal"

    def test_all_controls_off_is_anomalous(self) -> None:
        from app.ml import train_baseline

        model = train_baseline(contamination=0.02, seed=42)
        result = model.predict("Disabled", "Inactive", "Non-Compliant", "Linux 6.1")
        assert result == "Anomalous"


class TestPredictWithScore:
    def test_returns_label_and_score(self) -> None:
        from app.ml import train_baseline

        model = train_baseline(contamination=0.02, seed=42)
        result = model.predict_with_score("Enabled", "Active", "Compliant", "Windows 11")
        assert result.label in ("Normal", "Anomalous")
        assert isinstance(result.score, float)

    def test_normal_score_higher_than_anomalous(self) -> None:
        from app.ml import train_baseline

        model = train_baseline(contamination=0.02, seed=42)
        normal = model.predict_with_score("Enabled", "Active", "Compliant", "Windows 11")
        anomalous = model.predict_with_score("Disabled", "Inactive", "Non-Compliant", "Linux 6.1")
        # Higher score = more normal in IsolationForest
        assert normal.score > anomalous.score


class TestLoadOrTrain:
    def test_trains_and_persists_when_missing(self, tmp_path: Path) -> None:
        from app.ml import load_or_train

        model_path = str(tmp_path / "model.joblib")
        model = load_or_train(model_path, contamination=0.02, seed=42)
        assert model is not None
        assert Path(model_path).exists()

    def test_loads_existing_model(self, tmp_path: Path) -> None:
        from app.ml import load_or_train

        model_path = str(tmp_path / "model.joblib")
        # First call trains and persists
        load_or_train(model_path, contamination=0.02, seed=42)
        # Second call loads from disk
        model = load_or_train(model_path, contamination=0.02, seed=42)
        assert model is not None
        assert model.predict("Enabled", "Active", "Compliant", "Windows 11") == "Normal"
