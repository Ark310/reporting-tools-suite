from incident_scraper.report.faults import FAULT_FIELDS, NO_DETAILS, real_faults


def _row(**kw):
    row = {"individual": "", "marked_by": "", "fault": "", "reason": "", "comment": ""}
    row.update(kw)
    return row


def test_missing_or_null_fault_details():
    assert real_faults({}) == []
    assert real_faults({"fault_details": None}) == []
    assert real_faults({"fault_details": []}) == []


def test_all_blank_rows_are_dropped():
    assert real_faults({"fault_details": [_row(), _row()]}) == []


def test_whitespace_only_rows_are_dropped():
    assert real_faults({"fault_details": [_row(individual="   ", comment="\t")]}) == []


def test_a_row_with_any_content_field_is_kept():
    for field in FAULT_FIELDS:
        rows = [_row(**{field: "x"})]
        assert real_faults({"fault_details": rows}) == rows, field


def test_marked_by_alone_does_not_make_a_row_real():
    # A row naming only who marked it - no individual, fault, reason or comment -
    # records no detail, so marked_by is deliberately not in FAULT_FIELDS.
    assert real_faults({"fault_details": [_row(marked_by="Manager")]}) == []


def test_mixed_rows_keep_only_the_real_ones_in_order():
    real = _row(individual="Person One", reason="Negligence")
    assert real_faults({"fault_details": [_row(), real, _row()]}) == [real]


def test_non_string_values_do_not_crash_the_predicate():
    assert real_faults({"fault_details": [_row(individual=0)]}) == []
    kept = _row(individual=7)
    assert real_faults({"fault_details": [kept]}) == [kept]


def test_marked_by_is_not_one_of_the_content_fields():
    assert "marked_by" not in FAULT_FIELDS
    assert set(FAULT_FIELDS) == {"individual", "fault", "reason", "comment"}


def test_no_details_wording_lives_here_only():
    assert NO_DETAILS == "No incident details recorded"
