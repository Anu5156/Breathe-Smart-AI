"""Unit tests for Alert Rules J1-J15 Engine."""

from app.services import alerts


def test_all_15_rules_defined():
    assert len(alerts.RULES) == 15
    rule_codes = [r[0] for r in alerts.RULES]
    for i in range(1, 16):
        assert f"J{i}" in rule_codes
