from incident_scraper.analysis.sentiment import score_text, label, score_incident, enrich

def test_empty_is_zero():
    assert score_text("") == 0.0
    assert score_text(None) == 0.0

def test_polarity_direction():
    assert score_text("Great improvement, resolved quickly and thoroughly.") > 0.2
    assert score_text("Terrible outcome, everything is broken and delayed.") < -0.2

def test_label_bands():
    assert label(0.5) == "positive"
    assert label(-0.5) == "negative"
    assert label(0.0) == "neutral"

def test_deterministic():
    assert score_text("Great job") == score_text("Great job")

def test_score_incident_overall_and_enrich():
    rec = {"description": "bad and broken", "initial_review_results": "",
           "resolution_immediate_actions": "great fix, thorough and quick",
           "fault_details": [{"comment": ""}]}
    s = score_incident(rec)
    assert set(s) == {"description", "initial_review", "resolution", "comments", "overall", "label"}
    # resolution weighted heaviest -> overall leans positive
    assert s["resolution"] > 0 and s["overall"] > s["description"]
    enrich([rec])
    assert rec["sentiment"]["label"] in {"positive", "negative", "neutral"}

def test_no_text_is_neutral():
    s = score_incident({"description": "", "initial_review_results": "",
                        "resolution_immediate_actions": "", "fault_details": []})
    assert s["overall"] == 0.0 and s["label"] == "neutral"

def test_custom_sentiment_weights_change_overall():
    from incident_scraper.analysis.sentiment import score_incident
    rec = {"description": "terrible broken awful", "initial_review_results": "",
           "resolution_immediate_actions": "great excellent fix", "fault_details": []}
    resolution_heavy = score_incident(rec, {"description": 0.0, "resolution": 1.0,
                                            "initial_review": 0.0, "comments": 0.0})
    description_heavy = score_incident(rec, {"description": 1.0, "resolution": 0.0,
                                             "initial_review": 0.0, "comments": 0.0})
    assert resolution_heavy["overall"] > 0 > description_heavy["overall"]
