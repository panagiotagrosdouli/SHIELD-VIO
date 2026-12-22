"""Passive TF ownership diagnostic; no TF or motion publication."""
import argparse
import json
import time


def main():
    import rclpy
    from rclpy.node import Node
    from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy
    from tf2_msgs.msg import TFMessage

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=float, default=5.0)
    args = parser.parse_args()
    if not 0 < args.seconds <= 60:
        parser.error("seconds must be in (0, 60]")
    rclpy.init()
    node = Node("shield_tf_ownership_probe")
    seen = set()
    samples = 0
    missing_gid = 0
    metadata_keys = set()

    def callback(topic):
        def receive(msg, info):
            nonlocal samples, missing_gid
            for transform in msg.transforms:
                if transform.header.frame_id == "map" and transform.child_frame_id == "odom":
                    samples += 1
                    metadata_keys.update(info.keys())
                    gid = info.get('publisher_gid')
                    if not gid or not any(gid):
                        missing_gid += 1
                    else:
                        seen.add((topic, bytes(gid).hex()))
        return receive

    subscriptions = []
    for topic, durability in (("/tf", DurabilityPolicy.VOLATILE),
                              ("/tf_static", DurabilityPolicy.TRANSIENT_LOCAL)):
        qos = QoSProfile(depth=100, reliability=ReliabilityPolicy.BEST_EFFORT,
                         durability=durability)
        subscriptions.append(node.create_subscription(TFMessage, topic, callback(topic), qos))
    try:
        deadline = time.monotonic() + args.seconds
        while rclpy.ok() and time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=0.1)
        endpoints = {}
        for topic in ("/tf", "/tf_static"):
            for endpoint in node.get_publishers_info_by_topic(topic):
                endpoints[(topic, bytes(endpoint.endpoint_gid).hex())] = (
                    endpoint.node_namespace.rstrip("/") + "/" + endpoint.node_name)
        observed = [{"topic": topic, "gid": gid, "node": endpoints.get((topic, gid))}
                    for topic, gid in sorted(seen)]
        print(json.dumps({"diagnostic_only": True, "motion_authorized": False,
                          "samples": samples, "observed_publishers": observed,
                          "missing_gid_samples": missing_gid,
                          "metadata_keys": sorted(metadata_keys),
                          "single_observed_dynamic_owner": missing_gid == 0 and len(observed) == 1
                          and observed[0]["topic"] == "/tf"
                          and observed[0]["node"] is not None,
                          "note": "Finite observation cannot prove exclusive future ownership."}, indent=2))
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
