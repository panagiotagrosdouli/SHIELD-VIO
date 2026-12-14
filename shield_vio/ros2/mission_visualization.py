"""Display the actual SDF chassis in the estimated base_link frame; no motion or truth input."""
import argparse
import math
import xml.etree.ElementTree as ET
from pathlib import Path


def visuals(world):
    model = ET.parse(world).getroot().find("world/model[@name='shield_lab_robot']")
    base = model.find("link[@name='base']")
    origin = [float(v) for v in base.findtext("pose").split()[:3]]
    result = []
    for link in model.findall("link"):
        link_pose = [float(v) for v in link.findtext("pose").split()]
        for v in link.findall("visual"):
            local = [float(x) for x in v.findtext("pose", "0 0 0 0 0 0").split()]
            if any(local[3:]) or (any(link_pose[3:]) and any(local[:3])):
                raise ValueError("unsupported nested visual transform")
            geom = v.find("geometry")
            if geom.find("box") is not None:
                kind, dims = "box", list(map(float, geom.findtext("box/size").split()))
            elif geom.find("cylinder") is not None:
                radius = float(geom.findtext("cylinder/radius"))
                kind, dims = "cylinder", [2*radius, 2*radius, float(geom.findtext("cylinder/length"))]
            elif geom.find("sphere") is not None:
                kind, dims = "sphere", [2*float(geom.findtext("sphere/radius"))]*3
            else:
                continue
            rgba = list(map(float, v.findtext("material/diffuse", "0.35 0.35 0.35 1").split()))
            xyz = [link_pose[i]+local[i]-origin[i] for i in range(3)]
            result.append((kind, dims, xyz, link_pose[3:], rgba))
    return result


def main():
    import rclpy
    from rclpy.parameter import Parameter
    from rclpy.qos import QoSProfile, DurabilityPolicy
    from visualization_msgs.msg import Marker, MarkerArray
    from std_msgs.msg import String
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--world", type=Path, required=True)
    args = p.parse_args()
    geometry = visuals(args.world)
    rclpy.init()
    node = rclpy.create_node("mission_visualization", parameter_overrides=[Parameter("use_sim_time", value=True)])
    pub = node.create_publisher(MarkerArray, "/mission/robot_visual", QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))
    state = "WAITING"

    def update(msg):
        nonlocal state
        state = msg.data

    node.create_subscription(String, "/mission/supervisor_state", update, 10)

    def publish():
        markers = []
        for i, (kind, dims, xyz, rpy, rgba) in enumerate(geometry):
            m = Marker()
            m.header.frame_id = "base_link"
            m.ns, m.id, m.action = "sdf_robot", i, Marker.ADD
            m.type = {"box":Marker.CUBE, "cylinder":Marker.CYLINDER, "sphere":Marker.SPHERE}[kind]
            m.pose.position.x, m.pose.position.y, m.pose.position.z = xyz
            roll, pitch, yaw = [v/2 for v in rpy]
            cr, sr, cp, sp, cy, sy = math.cos(roll), math.sin(roll), math.cos(pitch), math.sin(pitch), math.cos(yaw), math.sin(yaw)
            q = m.pose.orientation
            q.w, q.x, q.y, q.z = cr*cp*cy+sr*sp*sy, sr*cp*cy-cr*sp*sy, cr*sp*cy+sr*cp*sy, cr*cp*sy-sr*sp*cy
            m.scale.x, m.scale.y, m.scale.z = dims
            m.color.r, m.color.g, m.color.b, m.color.a = rgba
            m.frame_locked = True
            markers.append(m)
        arrow = Marker()
        arrow.header.frame_id = "base_link"
        arrow.ns, arrow.id, arrow.type = "heading", 0, Marker.ARROW
        arrow.pose.orientation.w = 1.
        arrow.pose.position.z = .15
        arrow.scale.x, arrow.scale.y, arrow.scale.z = .5, .08, .08
        arrow.color.r, arrow.color.g, arrow.color.b, arrow.color.a = 1., .7, .05, 1.
        arrow.frame_locked = True
        markers.append(arrow)
        label = Marker()
        label.header.frame_id = "base_link"
        label.ns, label.id, label.type = "state", 0, Marker.TEXT_VIEW_FACING
        label.pose.orientation.w = 1.
        label.pose.position.z = .45
        label.scale.z = .17
        label.color.r, label.color.g, label.color.b, label.color.a = 1., 1., 1., 1.
        label.text = "SHIELD | " + state
        label.frame_locked = True
        markers.append(label)
        pub.publish(MarkerArray(markers=markers))

    node.create_timer(.2, publish)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
