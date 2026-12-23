#!/usr/bin/env python3
"""Development diagnostic: export stereo-only relative body poses, including missing edges."""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

from run_euroc import build_stereo_pnp_provider
from shield_vio.datasets.euroc import SynchronizedFrame, read_camera_frames
from shield_vio.experiments.stereo_pnp_visual_provider import relative_body_transform


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sequence_root", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    provider = build_stereo_pnp_provider(args.sequence_root, relative_pose=True)
    frames = read_camera_frames(args.sequence_root, camera="cam0")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    previous = None
    previous_timestamp = None
    with args.output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow([
            "previous_timestamp_ns", "current_timestamp_ns", "status",
            "inliers", "reprojection_rmse_px",
            *[f"t{i}{j}" for i in range(4) for j in range(4)],
        ])
        for frame in frames:
            left = cv2.imread(str(frame.image_path), cv2.IMREAD_GRAYSCALE)
            if left is None:
                raise FileNotFoundError(frame.image_path)
            right = provider.right_image_loader(SynchronizedFrame(frame=frame, imu_samples=()))
            current = provider.frontend.build_landmarks(left, right)
            if previous is not None:
                motion = provider.frontend.estimate_motion(previous, left)
                accepted = (
                    motion is not None
                    and motion.inlier_count >= provider.min_pnp_inliers
                    and np.isfinite(motion.reprojection_rmse_px)
                    and motion.reprojection_rmse_px <= provider.max_reprojection_rmse_px
                )
                transform = (
                    relative_body_transform(motion, provider.transform_body_camera)
                    if accepted else None
                )
                writer.writerow([
                    previous_timestamp, frame.timestamp_ns,
                    "accepted" if accepted else "missing",
                    "" if motion is None else motion.inlier_count,
                    "" if motion is None else motion.reprojection_rmse_px,
                    *(transform.ravel().tolist() if accepted else [""] * 16),
                ])
            previous = current
            previous_timestamp = frame.timestamp_ns


if __name__ == "__main__":
    main()
