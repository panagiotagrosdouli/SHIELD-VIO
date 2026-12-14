#!/usr/bin/env python3
"""Installed ROS 2 executable dispatch; the basename selects the existing node."""
from importlib import import_module
from pathlib import Path


def main():
    import sys
    name = Path(sys.argv[0]).name
    import_module("shield_vio.ros2." + name).main()


if __name__ == "__main__":
    main()
