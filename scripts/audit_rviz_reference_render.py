"""Check a real RViz screenshot pair for newly rendered reference-path pixels."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image


def teal(image):
    a = np.asarray(image, dtype=np.int16)
    r, g, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    return (g >= 115) & (b >= 90) & (g-r >= 65) & (b-r >= 50) & (np.abs(g-b) < 100)


def audit(before, after):
    a, b = (np.asarray(Image.open(path).convert("RGB")) for path in (before, after))
    if a.shape != b.shape or a.shape[0] < 480 or a.shape[1] < 640:
        raise ValueError("incompatible screenshot geometry")
    h, w = a.shape[:2]
    # Exclude left Displays sidebar, toolbar and bottom status bar.
    region = (slice(round(.16*h), round(.90*h)), slice(round(.32*w), round(.96*w)))
    new = teal(b[region]) & ~teal(a[region])
    y, x = np.where(new)
    count = len(x)
    extent = max(int(np.ptp(x)), int(np.ptp(y))) if count else 0
    return {"schema": "SHIELD_VIO_RVIZ_REFERENCE_RENDER_V1",
            "image_width": w, "image_height": h,
            "new_reference_color_pixels": count, "max_pixel_extent": extent,
            "minimum_pixels": 80, "minimum_extent_pixels": 60,
            "render_smoke_passed": bool(count >= 80 and extent >= 60),
            "claim_boundary": "Visual presence smoke test, not metric projection accuracy or live VIO.",
            "hardware": False, "estimated_path": False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("before", "after", "output"):
        p.add_argument("--"+name, type=Path, required=True)
    a = p.parse_args()
    report = audit(a.before, a.after)
    a.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps(report))
    if not report["render_smoke_passed"]:
        raise ValueError("reference path not visibly established in render region")


if __name__ == "__main__":
    main()
