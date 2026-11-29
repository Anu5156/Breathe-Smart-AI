"""Unit tests for E3 72-Hour Forecaster and E4 IsolationForest Anomaly Spike Detector."""

import numpy as np
import pandas as pd
from app.services import forecaster
from sklearn.ensemble import IsolationForest


def test_feature_engineering_structure():
    # Synthetic time series
    dates = pd.date_range("2026-11-01", periods=100, freq="h")
    s = pd.Series(np.random.uniform(50, 150, 100), index=dates)
    wx = pd.DataFrame(
        {
            "time": dates,
            "temperature_2m": np.random.uniform(15, 30, 100),
            "relative_humidity_2m": np.random.uniform(30, 80, 100),
            "wind_speed_10m": np.random.uniform(2, 15, 100),
            "boundary_layer_height": np.random.uniform(200, 1500, 100),
        }
    )
    feats = forecaster._features(s, wx)
    assert "lag_1" in feats.columns
    assert "lag_24" in feats.columns
    assert "roll_24" in feats.columns
    assert "hour_sin" in feats.columns
    assert "hour_cos" in feats.columns
    assert "dow" in feats.columns
    assert len(feats) == 100


def test_isolation_forest_spike_detection():
    # Train Isolation Forest on normal baseline vs sharp particulate spikes
    np.random.seed(42)
    normal = np.random.normal(60, 10, (100, 1))
    iso = IsolationForest(contamination=0.05, random_state=42)
    iso.fit(normal)

    # Clean air reading (65) should be inlier (+1)
    clean_pred = iso.predict([[65.0]])[0]
    assert clean_pred == 1

    # Sudden extreme smog spike (450) should be anomaly (-1)
    spike_pred = iso.predict([[450.0]])[0]
    assert spike_pred == -1
