"""Simulator-only readiness observation before Nav2 lifecycle autostart."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path


def ready(
    clock_ns: int, initial_clock_ns: int, map_has_free_cells: bool, tf_stamp_ns: int
) -> bool:
    """Require advancing simulation time, a usable map and recent estimated TF."""
    return (
        clock_ns > 0
        and clock_ns - initial_clock_ns >= 500_000_000
        and map_has_free_cells
        and tf_stamp_ns > 0
        and abs(clock_ns - tf_stamp_ns) <= 1_000_000_000
    )


def main() -> None:
    import rclpy
    from nav_msgs.msg import OccupancyGrid
    from rclpy.parameter import Parameter
    from rclpy.qos import DurabilityPolicy, QoSProfile
    from rclpy.time import Time
    from tf2_ros import Buffer, TransformException, TransformListener

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--timeout", type=float, default=180.0)
    args = parser.parse_args()
    if not 0 < args.timeout <= 600:
        parser.error("timeout must be in (0, 600] wall seconds")
    rclpy.init()
    node = rclpy.create_node(
        "mission_preflight",
        parameter_overrides=[Parameter("use_sim_time", value=True)],
    )
    buffer = Buffer()
    listener = TransformListener(buffer, node)  # noqa: F841
    has_free = False

    def grid(message: OccupancyGrid) -> None:
        nonlocal has_free
        has_free = bool(message.data) and any(value == 0 for value in message.data)

    node.create_subscription(
        OccupancyGrid,
        "/map",
        grid,
        QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL),
    )
    start = time.monotonic()
    initial_clock = None
    status = {"passed": False, "confirmatory": False}
    try:
        while rclpy.ok() and time.monotonic() - start < args.timeout:
            rclpy.spin_once(node, timeout_sec=0.1)
            clock = node.get_clock().now().nanoseconds
            if clock > 0 and initial_clock is None:
                initial_clock = clock
            tf_stamp = 0
            tf_error = None
            try:
                transform = buffer.lookup_transform("map", "base_link", Time())
                tf_stamp = Time.from_msg(transform.header.stamp).nanoseconds
            except TransformException as exc:
                tf_error = str(exc)
            status.update(
                clock_ns=clock,
                map_has_free_cells=has_free,
                tf_stamp_ns=tf_stamp,
                tf_error=tf_error,
                elapsed_wall_s=time.monotonic() - start,
            )
            if initial_clock is not None and ready(clock, initial_clock, has_free, tf_stamp):
                status["passed"] = True
                break
    finally:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(status, indent=2) + "\n")
        print(json.dumps(status, indent=2), flush=True)
        node.destroy_node()
        rclpy.try_shutdown()
    if not status["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
