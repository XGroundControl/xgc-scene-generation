#!/usr/bin/env bash
set -euo pipefail

ROS_DISTRO="${ROS_DISTRO:-noetic}"
set +u
# shellcheck source=/dev/null
source "/opt/ros/${ROS_DISTRO}/setup.bash"
set -u

[[ "${ROS_DISTRO}" == noetic ]] || { echo "unsupported ROS_DISTRO: ${ROS_DISTRO}" >&2; exit 1; }

version="$(awk '/^version:/ {print $2; exit}' "$(dirname "$0")/../product.yml")"
for package in scene-generation scene-runtime cluttered-environment mockamap world-lidar; do
  test "$(dpkg-query -W -f='${Status} ${Version}' "ros-noetic-xgc-$package")" = "install ok installed $version"
done
/usr/lib/xgc/xrpc/python/bin/python3 -c "from xgc2_scene_runtime import xrpc_service; from xgc_xrpc.http import Client"
scene_generator="/opt/ros/${ROS_DISTRO}/lib/xgc2_scene_runtime/scene_generate.py"
test -x "${scene_generator}"
python3 - "${scene_generator}" <<'PY_SCENE_SOURCES'
import json
import subprocess
import sys
from xgc2_scene_runtime.scene_sources import SOURCE_CATALOG
assert json.loads(subprocess.check_output([sys.argv[1], "--describe"])) == SOURCE_CATALOG
PY_SCENE_SOURCES
test ! -e "/opt/ros/noetic/lib/xgc2_scene_runtime/scene_node"
test ! -e "/opt/ros/noetic/lib/xgc2_scene_runtime/scene_prepare.py"
test ! -e "/opt/ros/noetic/share/xgc2_scene_runtime/launch/scene.launch"
python3 - <<'PY_CHECK'
from xgc_math.geometry import encode_geometry, decode_geometry
assert decode_geometry(*encode_geometry({"type": "ring", "radii": [3, 1], "tubeRadius": .8})) == {"type": "ring", "radii": [3, 1], "tubeRadius": .8}
from xgc2_scene_runtime.store import SceneStore
PY_CHECK
test "$(rospack find xgc2_world_lidar)" = "/opt/ros/${ROS_DISTRO}/share/xgc2_world_lidar"
test ! -e "/opt/ros/${ROS_DISTRO}/lib/xgc2_world_lidar/world_lidar_node"
test ! -e "/opt/ros/${ROS_DISTRO}/share/xgc2_world_lidar/launch/world_lidar.launch"
test -f "/opt/ros/${ROS_DISTRO}/lib/libxgc2_world_lidar.a"
test -f "/opt/ros/${ROS_DISTRO}/include/xgc2_world_lidar/world_lidar.h"
test ! -e "/opt/ros/${ROS_DISTRO}/lib/libxgc2_world_lidar_cloud_gpu.a"
test ! -e "/opt/ros/${ROS_DISTRO}/include/xgc2_world_lidar/shared_cloud_gpu.hpp"
wl_depends="$(dpkg-query -W -f='${Depends}' ros-noetic-xgc-world-lidar)"
if grep -Eq 'libxgc-sensing-|libpcl-dev' <<<"${wl_depends}"; then
  echo "ros-noetic-xgc-world-lidar must remain pure CPU without sensing or PCL dependencies" >&2
  exit 1
fi
# Link the installed CPU library and verify explicit GPU metadata requests fail closed.
probe="$(mktemp -d)"
trap 'rm -rf "$probe"' EXIT
cat >"$probe/client.cpp" <<'CPP'
#include <cassert>
#include <stdexcept>
#include <string>
#include <xgc2_world_lidar/sensor_metadata.hpp>
#include <xgc2_world_lidar/world_lidar.h>
int main() {
  xgc2_world_lidar::WorldLidar cpu(xgc2_world_lidar::SensorConfig{});
  xgc2_world_lidar::SensorMetadata m;
  m.observation_model = "crop_through";
  m.backend = "cpu";
  m.prevoxel_leaf_m = {{0.1f, 0.1f, 0.1f}};
  m.range_m = 5.0;
  m.publish_rate_hz = 10.0;
  m.frame_id = "world";
  m.stamp_policy = "pose";
  xgc2_world_lidar::validateSensorMetadata(m);
  bool rejected_cpu_api = false;
  auto gpu = m;
  gpu.backend = "gpu";
  try {
    xgc2_world_lidar::validateSensorMetadata(gpu);
  } catch (const std::invalid_argument& err) {
    rejected_cpu_api = std::string(err.what()).find("GPU backend is unavailable") != std::string::npos;
  }
  assert(rejected_cpu_api);
  bool rejected_gpu_api = false;
  try {
    xgc2_world_lidar::validateGpuSensorMetadata(gpu);
  } catch (const std::invalid_argument& err) {
    rejected_gpu_api = std::string(err.what()).find("GPU backend is unavailable") != std::string::npos;
  }
  assert(rejected_gpu_api);
}
CPP
cat >"$probe/CMakeLists.txt" <<'CMAKE'
cmake_minimum_required(VERSION 3.16)
project(InstalledCloudClient)
find_package(xgc_math REQUIRED CONFIG COMPONENTS scene)
find_package(Threads REQUIRED)
add_executable(client client.cpp)
target_compile_features(client PRIVATE cxx_std_17)
target_include_directories(client PRIVATE "${ROS_PREFIX}/include")
target_link_libraries(client PRIVATE
  "${ROS_PREFIX}/lib/libxgc2_world_lidar.a" xgc_math::scene Threads::Threads)
CMAKE
cmake -S "$probe" -B "$probe/build" -DROS_PREFIX="/opt/ros/$ROS_DISTRO"
cmake --build "$probe/build"
"$probe/build/client"
dpkg -s python3-xgc-math-geometry libxgc-math-scene-dev >/dev/null
math_version="$(dpkg-query -W -f='${Version}' libxgc-math-scene-dev)"
dpkg --compare-versions "${math_version}" ge '0.6.0-12~focal'

test "$(rospack find cluttered_environment)" = "/opt/ros/${ROS_DISTRO}/share/cluttered_environment"
test "$(rospack find mockamap)" = "/opt/ros/${ROS_DISTRO}/share/mockamap"
test -f "/usr/include/xgc_math/geometry/math_helpers.h"
test -f "/usr/include/xgc_math/geometry/collision/distance_gjk_query.h"
test -x "/opt/ros/${ROS_DISTRO}/lib/cluttered_environment/cluttered_environment_node"
test -x "/opt/ros/${ROS_DISTRO}/lib/cluttered_environment/velocity_commander.py"
test -x "/opt/ros/${ROS_DISTRO}/lib/mockamap/mockamap_node"
for demo in maze2d maze3d mockamap post2d; do
  default_nodes="$(roslaunch --nodes mockamap "$demo.launch")"
  display_nodes="$(roslaunch --nodes mockamap "$demo.launch" with_rviz:=true)"
  grep -Fxq /mockamap_node <<<"$default_nodes"
  if grep -Fxq /rviz <<<"$default_nodes"; then exit 1; fi
  grep -Fxq /rviz <<<"$display_nodes"
done

while IFS= read -r file; do
  if ! file -b "${file}" | grep -q '^ELF'; then
    continue
  fi
  if ! ldd "${file}" | awk '/not found/ {missing=1} END {exit missing ? 1 : 0}'; then
    echo "missing shared library dependency in ${file}" >&2
    ldd "${file}" >&2 || true
    exit 1
  fi
done < <(find "/opt/ros/${ROS_DISTRO}/lib/cluttered_environment" -type f 2>/dev/null | sort -u)

while IFS= read -r file; do
  if ! file -b "${file}" | grep -q '^ELF'; then
    continue
  fi
  if ! ldd "${file}" | awk '/not found/ {missing=1} END {exit missing ? 1 : 0}'; then
    echo "missing shared library dependency in ${file}" >&2
    ldd "${file}" >&2 || true
    exit 1
  fi
done < <(find "/opt/ros/${ROS_DISTRO}/lib/mockamap" -type f 2>/dev/null | sort -u)

for package in scene-generation scene-runtime cluttered-environment mockamap world-lidar; do
  cp_file="/usr/share/doc/ros-noetic-xgc-${package}/copyright"
  test -s "${cp_file}"
  ! grep -Eiq 'PENDING|\bTODO\b|LicenseRef-XGC-NonCommercial-1\.0' "${cp_file}"
done
grep -Fq 'MIT License' /usr/share/doc/ros-noetic-xgc-scene-runtime/copyright
grep -Fq 'MIT License' /usr/share/doc/ros-noetic-xgc-world-lidar/copyright
! grep -Eiq 'GPL-2\.0|shared_cloud_gpu|libxgc2_world_lidar_cloud_gpu' /usr/share/doc/ros-noetic-xgc-world-lidar/copyright
grep -Fq 'MIT License' /usr/share/doc/ros-noetic-xgc-cluttered-environment/copyright
grep -Fq 'Zhepei Wang' /usr/share/doc/ros-noetic-xgc-cluttered-environment/copyright
grep -Fq 'Version 3, 29 June 2007' /usr/share/doc/ros-noetic-xgc-mockamap/copyright
grep -Fq 'KEN PERLIN' /usr/share/doc/ros-noetic-xgc-mockamap/copyright
python3 "$(dirname "$0")/bundle_gpl_source.py" verify \
  --root / \
  --package ros-noetic-xgc-mockamap \
  --version "${version}" \
  --forbid-path-substring world_lidar \
  --forbid-path-substring cluttered_environment \
  --forbid-path-substring xgc2_scene_runtime
grep -Fq '/usr/share/xgc2/gpl-source/ros-noetic-xgc-mockamap/' /usr/share/doc/ros-noetic-xgc-mockamap/copyright
for non_gpl in scene-runtime world-lidar cluttered-environment scene-generation; do
  test ! -e "/usr/share/xgc2/gpl-source/ros-noetic-xgc-${non_gpl}"
done
echo "Installed package check passed"
