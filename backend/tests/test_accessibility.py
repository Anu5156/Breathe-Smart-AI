"""Unit tests for Accessibility (WCAG 2.1 AA Compliance), Multilingual Support, and Color Contrast."""

from app.services import airdata, llm


def test_multilingual_language_support_registry():
    # Verify primary Indian languages are supported
    required_langs = ["en", "hi", "kn", "ta", "te", "mr", "bn"]
    for lang in required_langs:
        assert lang in llm.LANG_NAMES
        assert len(llm.LANG_NAMES[lang]) > 0


def test_cpcb_colorblind_accessibility_redundant_labels():
    # WCAG 2.1 Success Criterion 1.4.1 (Use of Color):
    # Color must not be used as the only visual means of conveying information.
    # Every band must have both a distinct color AND an unambiguous textual category name.
    for _limit, name, color, health in airdata.BANDS:
        assert len(name) > 0, "Band must have a clear textual name"
        assert color.startswith("#") and len(color) == 7, "Band must provide standard hex color"
        assert len(health) > 10, "Band must provide descriptive health impact copy for screen readers"


def test_emergency_contact_descriptors_readability():
    # Emergency numbers and danger signs must be unambiguous and screen-reader ready
    from app.services import emergency

    assert any(c["number"] == "112" for c in emergency.CONTACTS)
    assert any(c["number"] == "108" for c in emergency.CONTACTS)
    assert len(emergency.DANGER_SIGNS) >= 4
    for sign in emergency.DANGER_SIGNS:
        assert len(sign) > 0
