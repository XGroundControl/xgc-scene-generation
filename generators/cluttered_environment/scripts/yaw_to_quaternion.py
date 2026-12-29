#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Convert yaw to an XYZW quaternion for a YAML pose."""

import math
import sys

def yaw_to_quaternion(yaw_rad):
    """Return a quaternion for a yaw angle in radians."""
    x = 0.0
    y = 0.0
    z = math.sin(yaw_rad / 2.0)
    w = math.cos(yaw_rad / 2.0)

    return [x, y, z, w]

def main():
    if len(sys.argv) < 2:
        print("Usage: python3 yaw_to_quaternion.py ANGLE [deg|rad]")
        sys.exit(1)

    yaw = float(sys.argv[1])
    unit = sys.argv[2].lower() if len(sys.argv) > 2 else 'deg'

    if unit == 'deg' or unit == 'd':
        yaw_rad = math.radians(yaw)
    elif unit == 'rad' or unit == 'r':
        yaw_rad = yaw
    else:
        yaw_rad = math.radians(yaw)

    q = yaw_to_quaternion(yaw_rad)

    print(f"  orientation: [{q[0]:.6f}, {q[1]:.6f}, {q[2]:.6f}, {q[3]:.6f}]")

if __name__ == "__main__":
    main()
