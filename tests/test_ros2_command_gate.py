from shield_vio.ros2.command_gate import CommandGate


def ready(gate, t):
    gate.set_command(0, 0, t)
    gate.set_health(0.1, 0.2, 0.9, 0.9, t)


def test_default_disarmed_bounds_and_explicit_rearm():
    gate = CommandGate()
    assert gate.step(0)[:2] == (0, 0)
    ready(gate, 1)
    assert gate.step(1)[:2] == (0, 0)
    assert gate.arm(1)
    gate.set_command(3, -5, 1.01)
    assert gate.step(1.02)[:2] == (0.15, -0.5)
    assert gate.step(1.3)[:2] == (0, 0)
    ready(gate, 1.4)
    assert gate.step(1.4)[:2] == (0, 0)
    assert gate.arm(1.4)


def test_risk_slow_then_stop_and_latch():
    gate = CommandGate()
    ready(gate, 1)
    assert gate.arm(1)
    gate.set_command(0.1, 0.2, 1.01)
    gate.set_health(0.5, 0.2, 0.9, 0.9, 1.01)
    assert gate.step(1.02)[2] == "SLOW_DOWN"
    gate.set_health(0.99, 0.2, 0.9, 0.9, 1.03)
    assert gate.step(1.04)[:2] == (0, 0)
    ready(gate, 1.05)
    assert gate.step(1.06)[2] == "DISARMED"


def test_invalid_and_reversed_time():
    gate = CommandGate()
    ready(gate, 1)
    assert gate.arm(1)
    gate.set_health(float("nan"), 0.2, 0.9, 0.9, 1.01)
    assert gate.step(1.02)[:2] == (0, 0)
    ready(gate, 2)
    assert gate.arm(2)
    gate.step(2)
    assert gate.step(1.9)[:2] == (0, 0)
    assert not gate.arm(2)


def test_arm_requires_zero_command():
    gate = CommandGate()
    ready(gate, 1)
    gate.set_command(0.1, 0, 1)
    assert not gate.arm(1)
