import pytest
from scripts.evaluate_tumvi_development_poses import registered_room, check_agreement


def test_only_archived_development_rooms_accepted():
    assert registered_room("room2")["states"] == 2777
    assert registered_room("room3")["states"] == 2738
    assert registered_room("room4")["states"] == 2137
    for name in ("room1","room5","room6","unknown"):
        with pytest.raises(ValueError):
            registered_room(name)


def test_disagreement_is_not_silently_accepted():
    a={"associated_rows":4,"ate_rmse_m":.2}
    b={"fit_rows":3,"suffix_supported_rows":1,"suffix_position_rmse_m":.3}
    c={"global_position_m":{"count":4,"rmse":.2},"prefix_fit_count":3,
       "suffix_position_m":{"count":1,"rmse":.3}}
    check_agreement(a,b,c)
    c["suffix_position_m"]["rmse"]=.31
    with pytest.raises(ValueError,match="RMSE"):
        check_agreement(a,b,c)
