from scripts.audit_mh01_clean_timing import episodes


def test_preserve_original_shared_conditions():
    rows = episodes()
    assert len(rows) == 8
    assert rows[0]["id"] == "legacy_noise"
    assert rows[0]["end_s"] == 80.0
    assert len({r["id"] for r in rows}) == 8
    assert all(r["start_s"] >= 60.0 for r in rows)
