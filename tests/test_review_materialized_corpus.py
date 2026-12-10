import pytest

from scripts.review_materialized_corpus import expected_identities, summarize


def test_exact_partial_and_complete_identities():
    partial = expected_identities(True)
    complete = expected_identities(False)
    assert len(partial) == 4
    assert len(complete) == 54
    assert partial < complete
    for role in ("train", "calibration", "validation"):
        assert sum(r[3] == role for r in complete) == 18


def test_missing_corpus_cannot_pass():
    with pytest.raises(ValueError, match="exact distinct"):
        summarize({"runs": []}, {"runs": []}, partial=False)
