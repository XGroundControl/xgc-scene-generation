# Building `ros-noetic-xgc-mockamap` from Corresponding Source

This archive contains the complete corresponding source for the `mockamap`
package (`ros-noetic-xgc-mockamap`) on Ubuntu 20.04 (Focal) / ROS Noetic.
No unrelated packages or repository history are included.

## Licensing and Attribution

- Package license: `GPL-3.0-only` (`LICENSES/GPL-3.0-only.txt`).
- Upstream project: `https://github.com/HKUST-Aerial-Robotics/mockamap`.
- See `NOTICE` and the file headers in `include/perlinnoise.hpp` and
  `src/perlinnoise.cpp` for upstream and Ken Perlin attribution notices.

## Build Dependencies (Ubuntu 20.04 Focal / ROS Noetic)

- `build-essential`
- `cmake (>= 3.0.2)`
- `clang-10` (or another C++17 compiler such as `g++`)
- `ros-noetic-catkin`
- `ros-noetic-roscpp`
- `ros-noetic-sensor-msgs`
- `ros-noetic-pcl-ros`
- `ros-noetic-pcl-conversions`
- Transitive system development packages: `libpcl-dev`, `libeigen3-dev`

## Runtime Dependencies

- `ros-noetic-roscpp`
- `ros-noetic-sensor-msgs`
- `ros-noetic-pcl-ros`
- `ros-noetic-pcl-conversions`

## Catkin Install Rebuild

```bash
SRC_DIR="$(pwd)"
WS="$(mktemp -d)"
mkdir -p "${WS}/src"
ln -s "${SRC_DIR}" "${WS}/src/mockamap"
source /opt/ros/noetic/setup.bash
export CC=clang-10 CXX=clang++-10
(
  cd "${WS}"
  DESTDIR="${WS}/install-root" catkin_make install \
    -DCMAKE_INSTALL_PREFIX=/opt/ros/noetic \
    -DCMAKE_BUILD_TYPE=Release \
    -DCATKIN_ENABLE_TESTING=OFF
)
ls -la "${WS}/install-root/opt/ros/noetic/lib/mockamap/mockamap_node"
```
