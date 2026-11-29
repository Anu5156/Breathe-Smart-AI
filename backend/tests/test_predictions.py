"""Forecast honesty: tested on unseen days, compared with a baseline, AQI consistent with live AQI."""

from app.services import airdata, forecaster


def test_forecast_reports_honest_metrics_and_backtest():
    f = forecaster.forecast(12.97, 77.59)
    m = f["metrics"]
    for k in ("mae_1h", "baseline_mae_1h", "mae_24h", "baseline_mae_24h", "forecasts_tested"):
        assert m[k] is not None
    assert m["forecasts_tested"] > 10
    assert f["backtest"] and {"actual", "predicted", "baseline"} <= set(f["backtest"][0])


def test_forecast_hours_have_valid_aqi_and_band():
    f = forecaster.forecast(12.97, 77.59)
    for h in f["hourly"][:24]:
        assert 0 <= h["aqi"] <= 500
        assert h["band"] == airdata.band(h["aqi"])["name"]


def test_clean_windows_do_not_overlap():
    w = forecaster.clean_windows(12.97, 77.59, duration=2)["best"]
    spans = sorted((x["start"], x["end"]) for x in w)
    for (_s1, e1), (s2, _e2) in zip(spans, spans[1:], strict=False):
        assert e1 < s2
