from scripts.verify_gui_motion import evaluate


def test_readiness_alone_is_not_navigation():
    mission = {"start_ns":1,"end_ns":2,"last_readiness":{"lifecycle_active":True},
               "mission_complete":True,"completed_goals":1}
    truth = [{"timestamp_ns":1,"x":0,"y":0},{"timestamp_ns":2,"x":.75,"y":0}]
    commands = [{"sim_ns":1,"applied_v":.12}]
    graph = {"graph_nodes":3,"mapping_observed":True}
    assert evaluate(mission,truth,commands,graph)["passed"]
    assert not evaluate(mission,truth[:1],commands,graph)["passed"]
    assert not evaluate(mission,truth,[],graph)["passed"]
    assert not evaluate(mission,truth,commands,{"graph_nodes":1})["passed"]
    assert not evaluate(dict(mission,last_readiness={}),truth,commands,graph)["passed"]
