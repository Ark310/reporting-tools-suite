import pytest

from incident_scraper.analysis import slices as s


def _rec(iid, created):
    return {"incident_id": iid, "created_date": created}


def test_keys_for_a_dated_record():
    assert s.slice_keys_for_record(_rec("1", "2026-07-22")) == [
        "all", "2026", "2026-07", "2026-07-22"]


def test_keys_for_a_record_with_no_created_date():
    assert s.slice_keys_for_record(_rec("1", None)) == ["all", "unknown"]
    assert s.slice_keys_for_record(_rec("1", "")) == ["all", "unknown"]
    assert s.slice_keys_for_record(_rec("1", "not-a-date")) == ["all", "unknown"]


def test_single_digit_month_and_day_are_zero_padded():
    assert s.slice_keys_for_record(_rec("1", "2026-1-5")) == [
        "all", "2026", "2026-01", "2026-01-05"]


def test_index_maps_keys_to_record_positions_and_omits_empty_keys():
    recs = [_rec("1", "2026-07-22"), _rec("2", "2026-08-01"), _rec("3", None)]
    idx = s.build_slice_index(recs)
    assert idx["all"] == [0, 1, 2]
    assert idx["2026"] == [0, 1]
    assert idx["2026-07"] == [0]
    assert idx["2026-08-01"] == [1]
    assert idx["unknown"] == [2]
    assert "2026-09" not in idx          # never emit a key with no records


def test_tree_is_nested_and_sorted_and_excludes_all_and_unknown():
    recs = [_rec("1", "2026-07-22"), _rec("2", "2026-07-02"),
            _rec("3", "2025-12-31"), _rec("4", None)]
    tree = s.slice_tree(s.build_slice_index(recs))
    assert list(tree) == ["2025", "2026"]
    assert list(tree["2026"]) == ["2026-07"]
    assert tree["2026"]["2026-07"] == ["2026-07-02", "2026-07-22"]
    assert "all" not in tree and "unknown" not in tree


def test_year_rollover_keeps_days_in_their_own_month():
    recs = [_rec("1", "2025-12-31"), _rec("2", "2026-01-01")]
    tree = s.slice_tree(s.build_slice_index(recs))
    assert tree["2025"]["2025-12"] == ["2025-12-31"]
    assert tree["2026"]["2026-01"] == ["2026-01-01"]


def test_labels():
    assert s.label_for("all") == "All time"
    assert s.label_for("unknown") == "No created date"
    assert s.label_for("2026") == "2026"
    assert s.label_for("2026-07") == "July 2026"
    assert s.label_for("2026-07-22") == "22 July 2026"


def test_available_tree_reads_the_store(tmp_path):
    import json
    data = tmp_path / "data"
    data.mkdir()
    (data / "incident_1.json").write_text(
        json.dumps({"incident_id": "1", "created_date": "2026-07-22"}), encoding="utf-8")
    assert s.available_tree(tmp_path) == {"2026": {"2026-07": ["2026-07-22"]}}


def test_available_tree_returns_empty_when_nothing_has_been_scraped(tmp_path):
    # A missing data/ directory is NOT an error: store_reader.load_records guards
    # with `if data_dir.exists()` and returns [], so this is the "nothing scraped
    # yet" path. It does not exercise the failure path — see the next two tests.
    assert s.available_tree(tmp_path / "does-not-exist") == {}


def test_available_tree_degrades_to_empty_when_the_store_read_raises(monkeypatch):
    # The real failure path: force the read to raise and assert the GUI still gets
    # {} instead of an exception at launch.
    from incident_scraper.analysis import store_reader

    def boom(_output_dir):
        raise OSError("disk gone")

    monkeypatch.setattr(store_reader, "load_records", boom)
    assert s.available_tree("anywhere") == {}


def test_available_tree_does_not_swallow_bugs_in_the_pure_aggregation(monkeypatch):
    # Only the store read is guarded. A defect in the pure computation must surface
    # rather than being silently reported to the user as "no data".
    def boom(_records):
        raise RuntimeError("aggregation bug")

    monkeypatch.setattr(s, "build_slice_index", boom)
    with pytest.raises(RuntimeError):
        s.available_tree("anywhere")
