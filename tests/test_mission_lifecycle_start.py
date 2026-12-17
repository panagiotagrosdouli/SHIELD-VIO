from shield_vio.ros2.mission_lifecycle_start import REQUIRED, discovery_ready, active_ready


def test_discovery_requires_all_unconfigured_and_services():
    states=dict.fromkeys(REQUIRED,1)
    services=dict.fromkeys(REQUIRED,True)
    assert discovery_ready(states,services)
    assert not discovery_ready({**states,"controller_server":2},services)
    assert not discovery_ready(states,{**services,"planner_server":False})
    assert not discovery_ready({},services)


def test_partial_activation_is_not_ready():
    states=dict.fromkeys(REQUIRED,3)
    assert active_ready(states)
    assert not active_ready({**states,"collision_monitor":2})
    assert not active_ready({})
