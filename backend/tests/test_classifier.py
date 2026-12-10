import pytest
from app.classifier import rule_based_classify, classify_layers_with_gemini

def test_rule_based_classifier_walls():
    summary_ext = {"layer_name": "A-WALL-EXTR", "total_count": 10, "closed_polylines": 4, "open_polylines": 0}
    res = rule_based_classify(summary_ext)
    assert res["category"] == "wall"
    assert res["subtype"] == "exterior"
    assert res["inferred_height"] >= 2.8

def test_rule_based_classifier_doors_windows():
    summary_door = {"layer_name": "ARCH_DOOR_SWING", "total_count": 5}
    res_door = rule_based_classify(summary_door)
    assert res_door["category"] == "door"

    summary_wnd = {"layer_name": "A-GLAZ-WNDW", "total_count": 8}
    res_wnd = rule_based_classify(summary_wnd)
    assert res_wnd["category"] == "window"

def test_classify_with_fallback_no_key():
    compact_summary = {
        "filename": "test.dxf",
        "layers": [
            {"layer_name": "A-WALL-EXTR", "total_count": 5},
            {"layer_name": "A-DOOR", "total_count": 2}
        ]
    }
    # Should complete safely without raising an exception
    results = classify_layers_with_gemini(compact_summary)
    assert len(results) == 2
    assert results[0]["category"] == "wall"
    assert results[1]["category"] == "door"


def test_rules_first_block_classification_and_gemini_only_ambiguous(monkeypatch):
    called = {"count": 0, "payload": None}

    class FakeResponse:
        text = '[{"layer_name": "MISC_123", "category": "wall", "subtype": "interior", "confidence": 0.85, "inferred_height": 2.8}]'

    class FakeModels:
        def generate_content(self, model, contents):
            called["count"] += 1
            called["payload"] = contents
            return FakeResponse()

    class FakeClient:
        def __init__(self, api_key):
            self.models = FakeModels()

    import sys
    import types
    fake_genai = types.SimpleNamespace(Client=FakeClient)
    fake_google = types.SimpleNamespace(genai=fake_genai)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setitem(sys.modules, "google", fake_google)
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)

    summary = {
        "filename": "mixed.dxf",
        "units": "m",
        "overall_bbox": [-5, -4, 5, 4],
        "layers": [
            {"layer_name": "A-WALL-EXTR", "total_count": 4, "block_names": []},
            {"layer_name": "0", "total_count": 2, "block_names": ["DOOR_900"]},
            {"layer_name": "MISC_123", "total_count": 3, "block_names": []},
        ],
    }

    results = classify_layers_with_gemini(summary)
    assert len(results) == 3
    assert results[0]["category"] == "wall"
    assert results[1]["category"] == "door"
    assert results[2]["category"] == "wall"
    assert results[2]["method"] == "gemini_ai"
    assert called["count"] == 1
    assert "A-WALL-EXTR" not in called["payload"]
    assert "MISC_123" in called["payload"]
