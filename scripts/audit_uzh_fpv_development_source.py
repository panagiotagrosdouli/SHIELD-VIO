"""One prospectively designated UZH-FPV development-only sensor metadata audit."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import HTTPRedirectHandler, build_opener

import numpy as np

from scripts.convert_euroc_rosbag import _stamp_ns

SEQUENCE = "indoor_forward_5"
URL = "https://rpg.ifi.uzh.ch/datasets/uzh-fpv-newer-versions/v2/indoor_forward_5_snapdragon_with_gt.bag"
MAX_BYTES = 5 * 1024**3
TOPICS = {"/snappy_cam/stereo_l": "sensor_msgs/msg/Image",
          "/snappy_cam/stereo_r": "sensor_msgs/msg/Image",
          "/snappy_imu": "sensor_msgs/msg/Imu"}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("unexpected source redirect; review provenance")


def acquire(sequence, url, dest):
    if sequence != SEQUENCE or url != URL:
        raise ValueError("unregistered development source")
    digest = hashlib.sha256()
    size = 0
    with build_opener(NoRedirect()).open(url, timeout=60) as response:
        if response.geturl() != URL:
            raise ValueError("unexpected source URL")
        with dest.open("xb") as stream:
            while chunk := response.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_BYTES:
                    raise ValueError("download exceeds budget")
                digest.update(chunk)
                stream.write(chunk)
    if size < 1_000_000:
        raise ValueError("source unexpectedly small")
    return {"source_sha256": digest.hexdigest(), "source_bytes": size,
            "source_identity": "observed_unfrozen", "published_checksum_verified": False}


def summarize(timestamps):
    t = np.asarray(timestamps, dtype=np.int64)
    if t.ndim != 1 or len(t) < 2 or np.any(t < 0) or np.any(np.diff(t) <= 0):
        raise ValueError("sensor timestamps must be strictly increasing")
    dt = np.diff(t)
    med = float(np.median(dt))
    return {"count": len(t), "first_ns": int(t[0]), "last_ns": int(t[-1]),
            "median_rate_hz": 1e9 / med, "gap_count_over_3x_median": int((dt > 3*med).sum())}


def audit(path):
    from rosbags.highlevel import AnyReader
    stamps = {topic: [] for topic in TOPICS}
    encodings = {topic: set() for topic in TOPICS if "cam" in topic}
    with AnyReader([path]) as reader:
        connections = [c for c in reader.connections if c.topic in TOPICS]
        if len(connections) != 3 or {c.topic: c.msgtype for c in connections} != TOPICS:
            raise ValueError("missing or unexpected sensor connections")
        other = [{"topic": c.topic, "type": c.msgtype, "count": c.msgcount}
                 for c in reader.connections if c.topic not in TOPICS]
        for c, _, raw in reader.messages(connections=connections):
            msg = reader.deserialize(raw, c.msgtype)
            stamps[c.topic].append(_stamp_ns(msg.header))
            if c.topic in encodings:
                encodings[c.topic].add((int(msg.width), int(msg.height), str(msg.encoding)))
            else:
                w, a = msg.angular_velocity, msg.linear_acceleration
                if not np.isfinite([w.x, w.y, w.z, a.x, a.y, a.z]).all():
                    raise ValueError("nonfinite IMU")
    streams = {topic: summarize(t) for topic, t in stamps.items()}
    stereo = int(len(np.intersect1d(stamps["/snappy_cam/stereo_l"],
                                   stamps["/snappy_cam/stereo_r"])))
    return {"streams": streams, "stereo_exact_header_matches": stereo,
            "camera_formats": {k: sorted(v) for k, v in encodings.items()},
            "other_connection_metadata": other, "reference_messages_decoded": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    bag = args.output / "source.bag"
    report = {"sequence": SEQUENCE, "role": "development_metadata_only",
              "source_url": URL, "confirmatory": False, "training_authorized": False,
              "test_partition_loaded": False, "replay_executed": False}
    try:
        report.update(acquire(SEQUENCE, URL, bag))
        (args.output / "source_receipt.json").write_text(json.dumps(report, indent=2) + "\n")
        report.update(audit(bag))
        (args.output / "metadata_receipt.json").write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps(report, indent=2))
    except Exception as exc:
        report.update(error=str(exc), error_type=type(exc).__name__)
        (args.output / "failure.json").write_text(json.dumps(report, indent=2) + "\n")
        raise
    finally:
        bag.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
