#!/usr/bin/env bash
# shellcheck disable=SC2016
set -euo pipefail
# The grep probes intentionally check literal packaging expressions.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

cd "${REPO_ROOT}"

required_files=(
  ".xgc2/product.yml"
  "generators/cluttered_environment/package.xml"
  "generators/cluttered_environment/CMakeLists.txt"
  "runtime/scene_runtime/package.xml"
  "runtime/scene_runtime/CMakeLists.txt"
  "generators/mockamap/package.xml"
  "generators/mockamap/CMakeLists.txt"
  "sensors/world_lidar/package.xml"
  "sensors/world_lidar/CMakeLists.txt"
  ".xgc2/scripts/package_debs.sh"
  ".xgc2/scripts/check_installed_packages.sh"
  ".xgc2/scripts/run_in_build_container.sh"
  ".xgc2/scripts/install_published_products.sh"
  ".xgc2/scripts/python-sdk.sh"
  ".xgc2/scripts/test_package_debs.py"
  ".xgc2/scripts/bundle_gpl_source.py"
  ".xgc2/source-dist/ros-noetic-xgc-mockamap.BUILD.md"
)

for file in "${required_files[@]}"; do
  test -f "${file}" || {
    echo "missing required package file: ${file}" >&2
    exit 1
  }
done

grep -q '<name>cluttered_environment</name>' generators/cluttered_environment/package.xml
grep -q '<name>mockamap</name>' generators/mockamap/package.xml
grep -q '<name>xgc2_world_lidar</name>' sensors/world_lidar/package.xml
grep -q '^project(xgc2_world_lidar)' sensors/world_lidar/CMakeLists.txt
grep -q 'xgc2_world_lidar' .xgc2/product.yml
grep -Fq 'world_lidar_pkg="ros-noetic-xgc-world-lidar"' .xgc2/scripts/package_debs.sh
grep -q '^project(cluttered_environment)' generators/cluttered_environment/CMakeLists.txt
grep -q '^project(mockamap)' generators/mockamap/CMakeLists.txt
grep -q 'find_package(xgc_math REQUIRED CONFIG COMPONENTS geometry)' generators/cluttered_environment/CMakeLists.txt
grep -q 'pcl_ros' generators/mockamap/CMakeLists.txt
grep -q '^id: xgc-scene-generation$' .xgc2/product.yml
grep -q 'distribution: focal' .xgc2/product.yml
for workflow in .github/workflows/ci.yml .github/workflows/release.yml; do
  for cell in amd64-focal-noetic arm64-focal-noetic; do
    grep -Fq "name: ${cell}" "${workflow}"
  done
done
for script in .xgc2/scripts/*.sh; do bash -n "${script}"; done
grep -q 'cluttered_environment' .xgc2/product.yml
grep -q 'mockamap' .xgc2/product.yml
grep -q 'libxgc-math-scene-dev (>= 0.6.0-12~focal)' .xgc2/product.yml
grep -q 'ros-noetic-xgc-scene-generation' .xgc2/scripts/package_debs.sh
grep -Fq 'env_pkg="ros-noetic-xgc-cluttered-environment"' .xgc2/scripts/package_debs.sh
grep -Fq 'mockamap_pkg="ros-noetic-xgc-mockamap"' .xgc2/scripts/package_debs.sh
grep -Fq '${env_pkg} (= ${VERSION})' .xgc2/scripts/package_debs.sh
grep -Fq '${mockamap_pkg} (= ${VERSION})' .xgc2/scripts/package_debs.sh
grep -Fq "dpkg --compare-versions" .xgc2/scripts/check_installed_packages.sh
grep -Fq "0.6.0-12~focal" .xgc2/scripts/check_installed_packages.sh
if grep -Eq '^[[:space:]]*continue-on-error:[[:space:]]*true' .github/workflows/ci.yml; then
  echo "CI quality/test jobs must fail closed" >&2
  exit 1
fi

if find . \
  \( -path './.git' -o -path './.work' -o -path './build' -o -path './devel' -o -path './install' -o -path './vendored' \) -prune \
  -o -type f \( -name 'package.xml' -o -name 'CMakeLists.txt' \) -print |
  grep -E '^\./(convex_geometry|convex_geometry_environment)/' >/dev/null; then
  echo "legacy package metadata still exists under old package directories" >&2
  exit 1
fi

test ! -e xgc2_geometry_msgs || { echo "message source belongs to xgc-ros-msgs" >&2; exit 1; }

if grep -Eq 'xgc2_geometry_msgs|xgc-geometry-msgs|xgc-ros-msgs' \
    generators/cluttered_environment/{package.xml,CMakeLists.txt} \
    .xgc2/product.yml .xgc2/scripts/{install_published_products,package_debs}.sh; then
  echo "Only the ROS adapter consumes the geometry transport contract" >&2
  exit 1
fi
test -s LICENSES/MIT.txt
test -z "$(find LICENSES -iname '*GPL-2*' -print -quit)"
test ! -e sensors/world_lidar/cmake/world_lidar_gpu.cmake
test ! -e sensors/world_lidar/src/shared_cloud_gpu.cpp
test ! -e sensors/world_lidar/include/xgc2_world_lidar/shared_cloud_gpu.hpp
test ! -e sensors/world_lidar/config/gpu_spherical_nearest.yaml
test ! -e .xgc2/source-dist/ros-noetic-xgc-world-lidar.BUILD.md
! grep -Eq 'libxgc-sensing|libxgc2_world_lidar_cloud_gpu|xsim' .xgc2/product.yml contracts/index.json sensors/world_lidar/package.xml .xgc2/scripts/install_published_products.sh .xgc2/scripts/build_debs_in_docker.sh
! grep -Fq 'GPL-2.0' sensors/world_lidar/package.xml
test -s LICENSES/GPL-3.0-only.txt
test -s LICENSES/ZJU-FAST-Lab-GCOPTER-LICENSE.txt
test -s LICENSES/LicenseRef-XGC-NonCommercial-1.0.txt
python3 -m py_compile .xgc2/scripts/bundle_gpl_source.py .xgc2/scripts/test_package_debs.py
grep -Fq 'bundle_gpl_source.py' .xgc2/scripts/package_debs.sh
grep -Fq 'bundle_gpl_source.py' .xgc2/scripts/check_installed_packages.sh
for build_doc in .xgc2/source-dist/*.BUILD.md; do
  test -s "${build_doc}"
  ! grep -Eiq 'PENDING|\bTODO\b|LicenseRef-XGC-NonCommercial-1\.0' "${build_doc}"
done
echo "Package compliance check passed"
