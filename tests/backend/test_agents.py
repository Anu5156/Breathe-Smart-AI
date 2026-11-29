"""Unit tests for Multi-Agent Supervisor Tool Declarations and Offline Fallback."""

from app.services import agents


def test_tool_declarations_schema():
    # Verify mandatory tools exist with description and parameter schema
    expected_tools = [
        "get_air_quality",
        "get_forecast",
        "find_clean_windows",
        "search_knowledge",
        "get_family",
        "assess_member",
        "indoor_status",
        "size_purifier",
        "trip_impact",
        "what_if_impact",
        "compare_routes",
        "community_reports",
    ]
    for t in expected_tools:
        assert t in agents.TOOL_DECLS
        assert "description" in agents.TOOL_DECLS[t]
        assert "parameters" in agents.TOOL_DECLS[t]


def test_deterministic_offline_tool_execution():
    box = agents.Toolbox(28.6, 77.2)
    res = box("size_purifier", {"room_volume_m3": 50})
    assert res is not None
    assert "cadr_m3h" in res
    assert res["cadr_m3h"] == 250
