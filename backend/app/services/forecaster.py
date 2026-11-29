"""E3 forecaster + E4 anomaly detector.

Gradient-boosted trees (scikit-learn HistGradientBoosting) trained per location on ~90 days of
hourly data with lag, calendar and weather features. Forecasts 72 h recursively using forecast
weather, evaluated against a persistence baseline on a held-out final 14 days.
"""

import math
import pickle
import threading
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from numpy import ndarray
from pandas import DataFrame, Series
from sklearn.ensemble import HistGradientBoostingRegressor, IsolationForest
from sklearn.inspection import permutation_importance

from . import airdata

LAGS = [1, 2, 3, 6, 12, 24]
WX = ["temperature_2m", "relative_humidity_2m", "wind_speed_10m", "boundary_layer_height"]
FEATURE_LABELS = {
    "lag_1": "Last hour",
    "lag_2": "2 h ago",
    "lag_3": "3 h ago",
    "lag_6": "6 h ago",
    "lag_12": "12 h ago",
    "lag_24": "Same hour yesterday",
    "roll_24": "24 h average",
    "hour_sin": "Hour of day",
    "hour_cos": "Hour of day (cos)",
    "dow": "Day of week",
    "temperature_2m": "Temperature",
    "relative_humidity_2m": "Humidity",
    "wind_speed_10m": "Wind speed",
    "boundary_layer_height": "Mixing height",
}
MODEL_VERSION = 3  # bump when the model changes, so forecasts saved by an older model are not reused
_models: dict = {}
_forecasts: dict = {}
_lock = threading.Lock()  # one training at a time; parallel requests wait and reuse it
WIN = 30  # rows of history a single feature row needs (max lag 24 + rolling 24 shifted)


def _features(s: Series, wx: DataFrame) -> DataFrame:
    """s: target series (pd.Series indexed 0..n), wx: DataFrame of weather + time."""
    f = pd.DataFrame(index=s.index)
    for lag in LAGS:
        f[f"lag_{lag}"] = s.shift(lag)
    f["roll_24"] = s.shift(1).rolling(24).mean()
    h = wx["time"].dt.hour
    f["hour_sin"] = np.sin(2 * np.pi * h / 24)
    f["hour_cos"] = np.cos(2 * np.pi * h / 24)
    f["dow"] = wx["time"].dt.dayofweek
    for c in WX:
        f[c] = wx.get(c, np.nan)
    return f


def _calendar(df: DataFrame) -> dict:
    """Per-row calendar + weather arrays, computed once, so each forecast step is a cheap numpy lookup."""
    h = df["time"].dt.hour.to_numpy()
    cal = {
        "hs": np.sin(2 * np.pi * h / 24),
        "hc": np.cos(2 * np.pi * h / 24),
        "dow": df["time"].dt.dayofweek.to_numpy().astype(float),
    }
    for c in WX:
        cal[c] = df[c].to_numpy(dtype=float) if c in df else np.full(len(df), np.nan)
    return cal


def _row(s: ndarray, cal: dict, k: int) -> list[float]:
    """One feature row for time k, in the same column order as _features."""
    return [
        *(s[k - lag] for lag in LAGS),
        float(np.mean(s[k - 24 : k])),
        cal["hs"][k],
        cal["hc"][k],
        cal["dow"][k],
        *(cal[c][k] for c in WX),
    ]


def _train(df: DataFrame, target: str, i_now: float) -> dict:
    """Learns the CHANGE from the last hour (not the level), so it starts from what is happening now and adds
    the expected rise or fall from the time of day, weather and recent trend. Tested on the last 14 days,
    which the model never saw while training."""
    hist = df.loc[:i_now].reset_index(drop=True)
    X = _features(hist[target], hist)
    y = hist[target]
    ok = X[[f"lag_{lag}" for lag in LAGS] + ["roll_24"]].notna().all(axis=1) & y.notna()
    X, y = X[ok], y[ok]
    d = y - X["lag_1"]  # target: change since the last hour
    split = len(X) - 24 * 14
    if split < 300:
        split = int(len(X) * 0.8)
    Xtr, dtr, Xte, yte = X.iloc[:split], d.iloc[:split], X.iloc[split:], y.iloc[split:]
    model = HistGradientBoostingRegressor(
        max_iter=250, learning_rate=0.05, max_leaf_nodes=23, l2_regularization=1.0, random_state=0
    )
    model.fit(Xtr.to_numpy(), dtr)
    pred = Xte["lag_1"].to_numpy() + model.predict(Xte.to_numpy())
    mae = float(np.mean(np.abs(pred - yte)))
    rmse = float(np.sqrt(np.mean((pred - yte) ** 2)))
    base_mae = float(np.mean(np.abs(Xte["lag_1"].to_numpy() - yte)))
    ev = _evaluate(model, hist, target, list(X.index[split:]))
    imp = permutation_importance(
        model, Xte.iloc[-300:].to_numpy(), (yte - Xte["lag_1"]).iloc[-300:], n_repeats=3, random_state=0
    )
    importance = sorted(
        [
            {"feature": FEATURE_LABELS.get(c, c), "importance": round(max(float(v), 0), 3)}
            for c, v in zip(X.columns, imp.importances_mean, strict=True)
        ],
        key=lambda r: -r["importance"],
    )
    model.fit(X.to_numpy(), d)  # refit on everything for forecasting
    resid_sd = float(np.std(pred - yte))

    def pct(a: float | None, b: float | None) -> float | None:
        return round(100 * (1 - a / b), 1) if a is not None and b else None

    return {
        "model": model,
        "columns": list(X.columns),
        "resid_sd": resid_sd,
        "backtest": ev["backtest"],
        "metrics": {
            "test_hours": int(len(yte)),
            "test_from": str(hist.loc[X.index[split], "time"])[:10],
            "train_from": str(hist.loc[X.index[0], "time"])[:10],
            "mae_1h": round(mae, 1),
            "rmse_1h": round(rmse, 1),
            "baseline_mae_1h": round(base_mae, 1),
            "improvement_1h_pct": pct(mae, base_mae),
            "mae_6h": ev["mae_6h"],
            "baseline_mae_6h": ev["base_6h"],
            "improvement_6h_pct": pct(ev["mae_6h"], ev["base_6h"]),
            "mae_24h": ev["mae_24h"],
            "baseline_mae_24h": ev["base_24h"],
            "improvement_24h_pct": pct(ev["mae_24h"], ev["base_24h"]),
            "forecasts_tested": ev["n"],
            "baseline": "Persistence: 1 h and 6 h = the latest reading stays the same; 24 h = same hour yesterday",
        },
        "importance": importance[:8],
    }


def _evaluate(
    model: HistGradientBoostingRegressor,
    hist: DataFrame,
    target: str,
    test_idx: list[float],
) -> dict:
    """Honest back-test: from many starting points in the unseen test period, forecast 24 h ahead exactly
    as the app does live (each hour feeds the next), then compare with what really happened."""
    cal = _calendar(hist)
    y = hist[target].to_numpy(dtype=float)
    e6, b6, e24, b24, back = [], [], [], [], []
    for start in test_idx[::3]:
        if start < WIN or start + 24 >= len(y):
            continue
        s = y.copy()
        s[start + 1 :] = np.nan
        for k in range(start + 1, start + 25):
            s[k] = max(s[k - 1] + float(model.predict(np.array([_row(s, cal, k)]))[0]), 1.0)
        e6.append(abs(s[start + 6] - y[start + 6]))
        b6.append(abs(y[start] - y[start + 6]))
        e24.append(abs(s[start + 24] - y[start + 24]))
        b24.append(abs(y[start] - y[start + 24]))
        back.append(
            {
                "time": str(hist.loc[start + 24, "time"]),
                "actual": round(float(y[start + 24]), 1),
                "predicted": round(float(s[start + 24]), 1),
                "baseline": round(float(y[start]), 1),
            }
        )

    def m(v: list[float]) -> float | None:
        return round(float(np.mean(v)), 1) if v else None

    return {
        "mae_6h": m(e6),
        "base_6h": m(b6),
        "mae_24h": m(e24),
        "base_24h": m(b24),
        "n": len(e24),
        "backtest": back[-56:],
    }


def _model_for(lat: float, lon: float, target: str) -> tuple:
    df, meta = airdata.get_series(lat, lon)
    key = (*airdata.area(lat, lon), target, meta["fetched_at"])
    if key not in _models:
        with _lock:
            if key not in _models:  # another request may have trained it while we waited
                i_now = airdata.now_index(df)
                t0 = time.time()
                m = _train(df, target, i_now)
                m["train_seconds"] = round(time.time() - t0, 1)
                m["trained_at"] = datetime.now().isoformat(timespec="seconds")
                _models[key] = m
    return _models[key], df, meta


def _fdisk(lat: float, lon: float) -> Path:
    return airdata.CACHE_DIR / f"forecast_{airdata.area(lat, lon)[0]}_{airdata.area(lat, lon)[1]}.pkl"


def forecast(lat: float, lon: float, hours: float = 72) -> dict:
    """72-hour PM2.5/PM10/AQI forecast with range, back-test metrics and smog probability."""
    _, meta = airdata.get_series(lat, lon)
    fkey = (*airdata.area(lat, lon), meta["fetched_at"], MODEL_VERSION)
    if fkey in _forecasts:
        return _forecasts[fkey]
    with _lock_f:
        if fkey not in _forecasts:
            saved = None
            try:  # a forecast saved for exactly this data (e.g. before a restart) is reused
                with open(_fdisk(lat, lon), "rb") as fh:
                    k, v = pickle.load(fh)
                saved = v if k == fkey else None
            except Exception:
                pass
            result = saved or _forecast(lat, lon, hours)
            _forecasts.clear()
            _forecasts[fkey] = result
            if saved is None:
                try:
                    with open(_fdisk(lat, lon), "wb") as fh:
                        pickle.dump((fkey, result), fh)
                except Exception as e:
                    print("Could not save forecast cache:", e)
    return _forecasts[fkey]


_lock_f = threading.Lock()


def _forecast(lat: float, lon: float, hours: float = 72) -> dict:
    out = {}
    meta: dict = {}
    for target in ["pm2_5", "pm10"]:
        m, df, meta = _model_for(lat, lon, target)
        i_now = airdata.now_index(df)
        s = df[target].to_numpy(dtype=float).copy()
        end = min(i_now + hours, len(df) - 1)
        s[i_now + 1 :] = np.nan
        cal = _calendar(df)
        preds = []
        for k in range(i_now + 1, end + 1):
            v = max(s[k - 1] + float(m["model"].predict(np.array([_row(s, cal, k)]))[0]), 1.0)
            s[k] = v
            sd = m["resid_sd"] * min(math.sqrt(k - i_now), 2.5)  # error growth saturates (bounded by climatology)
            preds.append(
                {
                    "time": str(df.loc[k, "time"]),
                    "value": round(v, 1),
                    "low": round(max(v - 1.28 * sd, 0), 1),
                    "high": round(v + 1.28 * sd, 1),
                    "cams": _num(df.loc[k, target]),
                }
            )
        out[target] = {
            "points": preds,
            "metrics": m["metrics"],
            "importance": m["importance"],
            "backtest": m["backtest"],
            "trained_at": m["trained_at"],
            "train_seconds": m["train_seconds"],
        }
    # AQI the official way on the combined timeline: our PM forecast + the CAMS forecast for the gases
    # (ozone, NO2, SO2, CO), each averaged over its CPCB period, so forecast AQI matches the live AQI.
    df_all, _ = airdata.get_series(lat, lon)
    df_all = df_all.copy()
    i_now = airdata.now_index(df_all)
    n = len(out["pm2_5"]["points"])
    df_all.loc[i_now + 1 : i_now + n, "pm2_5"] = [p["value"] for p in out["pm2_5"]["points"]]
    df_all.loc[i_now + 1 : i_now + n, "pm10"] = [p["value"] for p in out["pm10"]["points"]]
    df_all = airdata.apply_aqi(df_all)
    gas = df_all.copy()
    gas["pm2_5"], gas["pm10"] = 0.0, 0.0
    gas = airdata.apply_aqi(gas)
    hourly = []
    for j, (p25, p10) in enumerate(zip(out["pm2_5"]["points"], out["pm10"]["points"], strict=True)):
        k = i_now + 1 + j
        aqi = int(df_all.loc[k, "aqi"])
        hourly.append(
            {
                "time": p25["time"],
                "pm25": p25["value"],
                "pm25_low": p25["low"],
                "pm25_high": p25["high"],
                "pm10": p10["value"],
                "aqi": aqi,
                "dominant": airdata.POLLUTANT_NAMES.get(df_all.loc[k, "dominant"], ""),
                "gas_aqi": int(gas.loc[k, "aqi"] or 0),
                "band": airdata.band(aqi)["name"],
                "color": airdata.band(aqi)["color"],
                "cams_pm25": p25["cams"],
            }
        )
    sd = _models_resid(lat, lon)
    return {
        "hourly": hourly,
        "daily": _daily(hourly),
        "smog": smog_probability(hourly, sd),
        "metrics": out["pm2_5"]["metrics"],
        "metrics_pm10": out["pm10"]["metrics"],
        "importance": out["pm2_5"]["importance"],
        "backtest": out["pm2_5"]["backtest"],
        "model": "Gradient-boosted trees learning the hour-to-hour change (lags + time of day + weather), 72 h ahead",
        "trained_at": out["pm2_5"]["trained_at"],
        **meta,
    }


def _models_resid(lat: float, lon: float) -> float:
    m, _, _ = _model_for(lat, lon, "pm2_5")
    return m["resid_sd"]


def _num(v: float | None) -> float | None:
    try:
        f = float(v)
        return None if math.isnan(f) else round(f, 1)
    except Exception:
        return None


def _daily(hourly: list[dict]) -> list[dict]:
    df = pd.DataFrame(hourly)
    df["date"] = pd.to_datetime(df["time"]).dt.date
    res = []
    for d, g in df.groupby("date"):
        aqi = int(g["aqi"].mean())
        b = airdata.band(aqi)
        res.append(
            {
                "date": str(d),
                "aqi": aqi,
                "max_aqi": int(g["aqi"].max()),
                "min_aqi": int(g["aqi"].min()),
                "pm25": round(float(g["pm25"].mean()), 1),
                "band": b["name"],
                "color": b["color"],
            }
        )
    return res


def _norm_cdf(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def smog_probability(hourly: list[dict], resid_sd: float, horizon: int = 48) -> dict:
    """P(a 3-hour run above threshold in the next 48 h), per CPCB 'Very poor' (PM2.5>120) and 'Severe' (>250)."""
    res = {}
    for label, thr in [("very_poor", 120), ("severe", 250)]:
        probs = []
        for k, h in enumerate(hourly[:horizon]):
            sd = max(resid_sd * min(math.sqrt(k + 1), 2.5), 1)
            probs.append(1 - _norm_cdf((thr - h["pm25"]) / sd))
        best, when = 0.0, None
        for k in range(len(probs) - 2):
            p = min(probs[k : k + 3])
            if p > best:
                best, when = p, hourly[k]["time"]
        res[label] = {"probability": round(best, 2), "threshold_pm25": thr, "most_likely_start": when}
    p = res["severe"]["probability"]
    q = res["very_poor"]["probability"]
    res["level"] = "high" if p > 0.6 or q > 0.85 else "elevated" if p > 0.3 or q > 0.5 else "low"
    return res


def clean_windows(
    lat: float, lon: float, duration: int = 2, start_hour: int = 6, end_hour: int = 21, hours: float = 36
) -> dict:
    """Cleanest and worst windows of `duration` hours between `start_hour` and `end_hour`."""
    fc = forecast(lat, lon)["hourly"][:hours]
    best = []
    for k in range(len(fc) - duration + 1):
        t = pd.Timestamp(fc[k]["time"])
        if not (start_hour <= t.hour and t.hour + duration <= end_hour + 1):
            continue
        avg = sum(h["aqi"] for h in fc[k : k + duration]) / duration
        best.append(
            {
                "start": fc[k]["time"],
                "end": fc[k + duration - 1]["time"],
                "avg_aqi": round(avg),
                "band": airdata.band(avg)["name"],
            }
        )
    worst = sorted(best, key=lambda w: -w["avg_aqi"])[:1]
    best.sort(key=lambda w: (w["avg_aqi"], w["start"]))
    # pick separate windows: 08-10 and 09-11 overlap, so only the cleaner one is offered
    picked = []
    for w in best:
        s0, e0 = pd.Timestamp(w["start"]), pd.Timestamp(w["end"])
        if all(e0 < pd.Timestamp(p["start"]) or s0 > pd.Timestamp(p["end"]) for p in picked):
            picked.append(w)
        if len(picked) == 4:
            break
    picked.sort(key=lambda w: w["start"])
    return {"best": picked, "worst": worst}


_anom: dict = {}


def anomalies(lat: float, lon: float, days: int = 21) -> dict:
    """Pollution spikes in the last `days` days (Isolation Forest + rolling 24 h z-score)."""
    _, meta = airdata.get_series(lat, lon)
    akey = (*airdata.area(lat, lon), meta["fetched_at"], days)
    if akey not in _anom:
        _anom.clear()
        _anom[akey] = _anomalies(lat, lon, days)
    return _anom[akey]


def _anomalies(lat: float, lon: float, days: int = 21) -> dict:
    df, meta = airdata.get_series(lat, lon)
    i = airdata.now_index(df)
    h = df.loc[max(0, i - days * 24) : i].copy().reset_index(drop=True)
    h["delta"] = h["pm2_5"].diff().fillna(0)
    h["roll"] = h["pm2_5"].rolling(24, min_periods=6).mean()
    h["rstd"] = h["pm2_5"].rolling(24, min_periods=6).std()
    h["z"] = ((h["pm2_5"] - h["roll"]) / h["rstd"]).fillna(0)
    feats = h[["pm2_5", "delta", "z"]].fillna(0)
    iso = IsolationForest(contamination=0.02, random_state=0).fit(feats)
    h["iso"] = iso.predict(feats)
    flagged = h[(h["iso"] == -1) | (h["z"].abs() > 3)]
    events = []
    for _, r in flagged.iterrows():
        kind = "spike" if r["z"] > 0 else "drop"
        if abs(r["delta"]) > 3 * max(h["delta"].std(), 1):
            kind += " (sudden — check sensor or local source)"
        events.append({"time": str(r["time"]), "pm25": round(r["pm2_5"], 1), "z": round(r["z"], 1), "kind": kind})
    latest = h.iloc[-1]
    return {
        "events": events[-15:][::-1],
        "series": [
            {"time": str(t), "pm25": round(v, 1), "flag": bool(f)}
            for t, v, f in zip(h["time"], h["pm2_5"], (h["iso"] == -1) | (h["z"].abs() > 3), strict=True)
        ][-24 * 7 :],
        "spike_now": bool(latest["z"] > 3),
        "method": "Isolation Forest (2% contamination) + rolling 24 h z-score > 3",
        **meta,
    }


def scenario(lat: float, lon: float, traffic_pct: float = 0, burning_pct: float = 0, wind_boost: float = 0) -> dict:
    """What-if: rescale emissions-driven part of the forecast and re-run the wind response."""
    fc = forecast(lat, lon)["hourly"][:72]
    out = []
    for h in fc:
        traffic_share, burning_share = 0.3, 0.25
        factor = 1 + traffic_share * traffic_pct / 100 + burning_share * burning_pct / 100
        factor *= 1 / (1 + wind_boost / 100 * 0.6)
        v = max(h["pm25"] * factor, 3)
        pm_aqi, _ = airdata.aqi_from_row({"pm2_5": v, "pm10": h["pm10"] * factor})
        aqi = max(pm_aqi or 0, h.get("gas_aqi") or 0)  # gases (ozone…) are not changed by these levers
        out.append({"time": h["time"], "baseline_aqi": h["aqi"], "scenario_aqi": aqi})
    base_avg = sum(o["baseline_aqi"] for o in out) / len(out)
    new_avg = sum(o["scenario_aqi"] for o in out) / len(out)
    return {
        "hourly": out,
        "baseline_avg": round(base_avg),
        "scenario_avg": round(new_avg),
        "change_pct": round(100 * (new_avg - base_avg) / base_avg, 1),
        "assumptions": "Source shares for Delhi winter PM2.5: vehicles ~30%, open/biomass burning ~25% "
        "(indicative values from source-apportionment literature); wind dilution elasticity 0.6.",
    }
