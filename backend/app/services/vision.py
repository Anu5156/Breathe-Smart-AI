"""E9 vision: classify citizen pollution photos with Gemini Vision; colour-statistics fallback offline."""

import io

from . import llm

LABELS = [
    "garbage_burning",
    "construction_dust",
    "vehicle_smoke",
    "industrial_smoke",
    "crop_burning",
    "no_pollution_visible",
]

PROMPT = (
    "You verify citizen pollution reports for a clean-air app in India. Look at the photo and answer JSON: "
    '{"label": one of ' + str(LABELS) + ', "confidence": 0-1, "severity": "low"|"medium"|"high", '
    '"evidence": "what you see in one sentence", "smoke_visible": true|false, '
    '"suggested_action": "one short sentence for the municipal team"}. Be strict: if no smoke, dust or '
    "burning is visible, use no_pollution_visible."
)


def classify(image_bytes: bytes, mime: str, hint: str | None = None) -> dict:
    """Label a report photo (burning, dust, ...) with a confidence and evidence."""
    if llm.available():
        try:
            r = llm.vision(image_bytes, mime, PROMPT + (f" Reporter's description: {hint}" if hint else ""))
            if r.get("label") in LABELS:
                r["model"] = f"{llm.LABEL[llm.last_provider()]} Vision"
                return r
        except llm.LLMUnavailable:
            pass
    return _fallback(image_bytes, hint)


def _fallback(image_bytes: bytes, hint: str) -> dict:
    """Grey/dark low-saturation pixel share as a crude smoke signal (offline demo only)."""
    try:
        from PIL import Image

        im = Image.open(io.BytesIO(image_bytes)).convert("HSV").resize((96, 96))
        px = list(im.getdata())
        smoky = sum(1 for h, s, v in px if s < 40 and 60 < v < 200) / len(px)
        fire = sum(1 for h, s, v in px if (h < 25 or h > 235) and s > 120 and v > 150) / len(px)
    except Exception:
        smoky, fire = 0.3, 0.0
    text = (hint or "").lower()
    label = (
        "garbage_burning"
        if fire > 0.02 or "burn" in text
        else "construction_dust"
        if "dust" in text or "construction" in text
        else "vehicle_smoke"
        if any(w in text for w in ("bus", "truck", "vehicle", "car"))
        else "industrial_smoke"
        if any(w in text for w in ("factory", "chimney", "industr"))
        else ("garbage_burning" if smoky > 0.35 else "no_pollution_visible")
    )
    conf = round(min(0.7, 0.35 + smoky * 0.3 + fire * 3), 2)
    return {
        "label": label,
        "confidence": conf,
        "severity": "high" if smoky > 0.45 or fire > 0.04 else "medium",
        "evidence": f"Offline heuristic: {smoky:.0%} smoke-like pixels, {fire:.0%} flame-like pixels.",
        "smoke_visible": smoky > 0.3 or fire > 0.02,
        "suggested_action": "Send for admin review.",
        "model": "Offline colour heuristic (add Gemini key for vision AI)",
    }
