import json
from incident_scraper.report.jsonsafe import dumps_for_script


def test_no_angle_brackets_or_ampersands_survive():
    out = dumps_for_script({"title": "</script><img src=x onerror=alert(1)>&amp;"})
    assert "<" not in out
    assert ">" not in out
    assert "&" not in out
    assert "</script>" not in out


def test_output_still_round_trips_as_json():
    payload = {"title": "</script>", "n": 3, "nested": {"a": ["<b>", "&"]}}
    assert json.loads(dumps_for_script(payload)) == payload


def test_non_ascii_is_preserved_not_escaped_away():
    assert json.loads(dumps_for_script({"c": "Café — ok"})) == {"c": "Café — ok"}


def test_output_is_compact():
    assert dumps_for_script({"a": 1, "b": 2}) == '{"a":1,"b":2}'
