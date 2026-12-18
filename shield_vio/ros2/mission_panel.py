"""Small ROS 2 / Tk simulator control and telemetry panel; no physical motion topic."""
import argparse
import json
import math
import time

from shield_vio.ros2.simulation_profiles import FAULT_PROFILES, OBSTACLE_MODES, SCENES


def main():
    import tkinter as tk
    from tkinter import ttk

    import rclpy
    from rclpy.qos import qos_profile_sensor_data
    from nav_msgs.msg import Odometry
    from rtabmap_msgs.msg import Info
    from std_msgs.msg import Bool, String, UInt64
    from sensor_msgs.msg import Image, Imu, LaserScan

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--condition", choices=("clean", "fault", "manual"), required=True)
    p.add_argument("--frontend", choices=("stereo", "openvins"), required=True)
    p.add_argument("--mode", choices=("baseline", "shield"), required=True)
    p.add_argument("--scene", choices=SCENES, default="lab")
    p.add_argument("--fault-profile", choices=FAULT_PROFILES, default="combined")
    p.add_argument("--obstacle", choices=OBSTACLE_MODES, default="moving")
    a = p.parse_args()
    rclpy.init()
    node = rclpy.create_node("mission_operator_panel")
    fault = node.create_publisher(String, "/mission/manual_fault", 10)
    hold = node.create_publisher(Bool, "/mission/operator_hold", 10)
    root = tk.Tk()
    root.title("SHIELD-VIO | Live simulator")
    root.minsize(520, 525)
    frame = ttk.Frame(root, padding=16)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text="SHIELD-VIO   /   SIMULATION ONLY", font=("TkDefaultFont", 14, "bold")).pack(anchor="w")
    ttk.Label(frame, text=f"{a.frontend.upper()}  |  {a.mode.upper()}  |  {a.condition.upper()}").pack(anchor="w")
    ttk.Label(frame, text=f"{a.scene.upper()}  |  obstacle: {a.obstacle}  |  faults: "
              f"{a.fault_profile if a.condition == 'fault' else a.condition}").pack(anchor="w")
    ttk.Label(frame, text="Heuristic health score (not a probability)").pack(anchor="w", pady=(12, 0))
    score = tk.DoubleVar(value=0.0)
    health_bar = ttk.Progressbar(frame, maximum=1.0, variable=score, mode="determinate")
    health_bar.pack(fill="x")
    health_bar.state(["disabled"])
    ready = False
    last = {}
    values = {"Mission": "Waiting for map and Nav2", "Supervisor": "No messages",
              "Fault": "No messages", "Odometry": "No messages",
              "SLAM": "No messages", "Sensors": "No messages",
              "Health": "No messages", "Commands": "No messages"}
    labels = {}
    for key in values:
        row = ttk.Frame(frame)
        row.pack(fill="x", pady=5)
        ttk.Label(row, text=key, width=13).pack(side="left")
        labels[key] = tk.StringVar(value=values[key])
        ttk.Label(row, textvariable=labels[key], wraplength=290).pack(side="left")

    def record(key, value):
        last[key] = time.monotonic()
        values[key] = value

    def start(msg):
        nonlocal ready
        ready = msg.data > 0
        record("Mission", "Ready — send Nav2 goals in RViz")

    def odom(msg):
        p = msg.pose.pose.position
        record("Odometry", f"x={p.x:.2f}  y={p.y:.2f}  z={p.z:.2f} m")

    loops = set()

    def info(msg):
        if msg.loop_closure_id > 0 and msg.ref_id != msg.loop_closure_id:
            loops.add(tuple(sorted((msg.ref_id, msg.loop_closure_id))))
        record("SLAM", f"Node {msg.ref_id} | observed loop pairs: {len(loops)}")

    def health(msg):
        try:
            d = json.loads(msg.data)
            value = d["heuristic_score"]
            cov = d["position_cov_trace_m2"]
            if value is None or not math.isfinite(value):
                raise ValueError("unavailable score")
            health_bar.state(["!disabled"])
            score.set(max(0., min(1., value)))
            cov_text = f"{cov:.3f} m²" if cov is not None else "unavailable"
            record("Health", f"score {value:.2f} | ORB {d['visual_features']} | cov {cov_text}")
            requested = d["requested_v"]
            request_text = f"{requested:.2f}" if requested is not None else "unavailable"
            record("Commands", f"requested {request_text} → {d['applied_v']:.2f} m/s; "
                   f"ω {d['applied_w']:.2f} rad/s")
        except (ValueError, KeyError, TypeError):
            health_bar.state(["disabled"])
            record("Health", "Invalid/unavailable telemetry")
            record("Commands", "Invalid/unavailable telemetry")

    node.create_subscription(String, "/mission/health_telemetry", health, 10)
    node.create_subscription(UInt64, "/mission/start_ns", start, 10)
    node.create_subscription(String, "/mission/supervisor_state",
                             lambda m: record("Supervisor", m.data), 10)
    node.create_subscription(String, "/mission/fault_state", lambda m: record("Fault", m.data), 10)
    node.create_subscription(Odometry, "/mission/odom", odom, qos_profile_sensor_data)
    node.create_subscription(Info, "/shield_slam/info", info, qos_profile_sensor_data)
    for typ, topic, key in ((Image, "/mission/left/image_rect", "camera"),
                            (Imu, "/mission/imu", "imu"), (LaserScan, "/mission/scan", "lidar")):
        node.create_subscription(typ, topic, lambda m, k=key: last.update({k: time.monotonic()}),
                                 qos_profile_sensor_data)
    buttons = ttk.Frame(frame)
    buttons.pack(fill="x", pady=8)
    fault_buttons = []
    for text, value in (("Blackout 5 s", "camera_blackout"), ("Gyro bias 10 s", "gyro_bias"),
                        ("Clear fault", "none")):
        button = ttk.Button(buttons, text=text, command=lambda v=value: fault.publish(String(data=v)))
        button.pack(side="left", padx=2)
        fault_buttons.append(button)
    ttk.Button(frame, text="HOLD motion", command=lambda: hold.publish(Bool(data=True))).pack(fill="x", pady=4)
    ttk.Button(frame, text="Release hold (health gate still active)",
               command=lambda: hold.publish(Bool(data=False))).pack(fill="x")
    ttk.Label(frame, text="Send goals using RViz. This panel never publishes velocity.\n"
              "Fault buttons enabled only in manual sessions. Not an emergency stop.\n"
              "Gyro faults affect fused VIO, not stereo-only odometry.",
              wraplength=390).pack(anchor="w", pady=8)

    def update():
        if not rclpy.ok():
            root.destroy()
            return
        for _ in range(12):
            rclpy.spin_once(node, timeout_sec=0.)
        now = time.monotonic()
        values["Sensors"] = " | ".join(f"{k}: {'live' if now-last.get(k,-1000)<2 else 'stale'}"
                                       for k in ("camera","imu","lidar"))
        if now-last.get("Health", -1000) > 2:
            health_bar.state(["disabled"])
        for key, label in labels.items():
            stale = key not in ("Mission","Sensors") and now-last.get(key,-1000)>2
            label.set(values[key] + (" [stale]" if stale else ""))
        for button in fault_buttons:
            button.configure(state="normal" if ready and a.condition == "manual" else "disabled")
        root.after(100, update)

    def close():
        hold.publish(Bool(data=True))
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", close)
    root.after(0, update)
    try:
        root.mainloop()
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()

