import pytest

from scripts.compare_gazebo_chassis_replays import comparison


def test_common_time_not_imputed():
    result = comparison({1: 1.0, 2: 3.0}, {2: 2.0, 3: 4.0})
    assert result["common_rows"] == 1
    assert result["original_common_rmse_m"] == 3.0
    assert result["candidate_common_rmse_m"] == 2.0


def test_no_shared_time():
    with pytest.raises(ValueError, match="no exact shared"):
        comparison({1: 1.0}, {2: 2.0})
