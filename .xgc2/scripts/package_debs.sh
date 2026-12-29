#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

INSTALL_ROOT=""
OUTPUT_DIR=""
ROS_DISTRO="${ROS_DISTRO:-noetic}"
SELECTED_PACKAGES=()

product_version() {
  awk '/^version:/ {print $2; exit}' "${REPO_ROOT}/.xgc2/product.yml"
}

VERSION="${PACKAGE_VERSION:-$(product_version)}"
if [[ -z "${VERSION}" ]]; then
  echo "package version is missing; set PACKAGE_VERSION or .xgc2/product.yml version" >&2
  exit 1
fi

env_pkg="ros-noetic-xgc-cluttered-environment"
mockamap_pkg="ros-noetic-xgc-mockamap"
scene_pkg="ros-noetic-xgc-scene-runtime"
world_lidar_pkg="ros-noetic-xgc-world-lidar"
meta_pkg="ros-noetic-xgc-scene-generation"

is_valid_package() {
  case "$1" in
    "${env_pkg}"|"${mockamap_pkg}"|"${scene_pkg}"|"${world_lidar_pkg}"|"${meta_pkg}") return 0 ;;
    *) return 1 ;;
  esac
}

should_build_package() {
  local target="$1"
  if [[ "${#SELECTED_PACKAGES[@]}" -eq 0 ]]; then
    return 0
  fi
  local selected
  for selected in "${SELECTED_PACKAGES[@]}"; do
    if [[ "${selected}" == "${target}" ]]; then
      return 0
    fi
  done
  return 1
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --install-root)
      INSTALL_ROOT="$2"
      shift 2
      ;;
    --output-dir)
      OUTPUT_DIR="$2"
      shift 2
      ;;
    --package)
      if ! is_valid_package "$2"; then
        echo "unknown package: $2" >&2
        exit 1
      fi
      SELECTED_PACKAGES+=("$2")
      shift 2
      ;;
    *)
      echo "unknown argument: $1" >&2
      exit 1
      ;;
  esac
done

if [[ -z "${INSTALL_ROOT}" || -z "${OUTPUT_DIR}" ]]; then
  echo "--install-root and --output-dir are required" >&2
  exit 1
fi

case "${ROS_DISTRO}" in
  noetic) ;;
  *) echo "unsupported ROS_DISTRO: ${ROS_DISTRO}" >&2; exit 1 ;;
esac

ARCH="$(dpkg --print-architecture)"
PREFIX="/opt/ros/${ROS_DISTRO}"
PREFIX_ROOT="${INSTALL_ROOT}${PREFIX}"
BUILD_DIR="$(mktemp -d)"

cleanup() {
  rm -rf "${BUILD_DIR}"
}
trap cleanup EXIT

mkdir -p "${OUTPUT_DIR}"
rm -f "${OUTPUT_DIR}"/*.deb

copy_path() {
  local src="$1"
  local dst_root="$2"
  if [[ -e "${src}" ]]; then
    mkdir -p "${dst_root}$(dirname "${src#${INSTALL_ROOT}}")"
    cp -a "${src}" "${dst_root}${src#${INSTALL_ROOT}}"
  fi
}

write_copyright() {
  local pkg_root="$1"
  local package="$2"
  local doc_dir="${pkg_root}/usr/share/doc/${package}"
  local mit_lic="${REPO_ROOT}/LICENSES/MIT.txt"
  local gpl3_lic="${REPO_ROOT}/LICENSES/GPL-3.0-only.txt"
  local gcopter_lic="${REPO_ROOT}/LICENSES/ZJU-FAST-Lab-GCOPTER-LICENSE.txt"
  local cluttered_lic="${REPO_ROOT}/generators/cluttered_environment/LICENSE"
  local mockamap_notice="${REPO_ROOT}/generators/mockamap/NOTICE"
  local perlin_hdr="${REPO_ROOT}/generators/mockamap/include/perlinnoise.hpp"

  mkdir -p "${doc_dir}"
  case "${package}" in
    ros-noetic-xgc-scene-runtime)
      test -s "${mit_lic}" || { echo "missing required license file: ${mit_lic}" >&2; exit 1; }
      {
        printf 'Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/\n'
        printf 'Upstream-Name: xgc2_scene_runtime\n'
        printf 'Source: https://github.com/XGroundControl/xgc-scene-generation\n\n'
        printf 'Files: *\n'
        printf 'Copyright: 2026 XGC Team\n'
        printf 'License: MIT\n\n'
        tr -d '\r' < "${mit_lic}"
      } > "${doc_dir}/copyright"
      ;;
    ros-noetic-xgc-world-lidar)
      test -s "${mit_lic}" || { echo "missing required license file: ${mit_lic}" >&2; exit 1; }
      {
        printf 'Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/\n'
        printf 'Upstream-Name: xgc2_world_lidar\n'
        printf 'Source: https://github.com/XGroundControl/xgc-scene-generation\n\n'
        printf 'Files: *\n'
        printf 'Copyright: 2026 XGC Team\n'
        printf 'License: MIT\n\n'
        tr -d '\r' < "${mit_lic}"
      } > "${doc_dir}/copyright"
      ;;
    ros-noetic-xgc-cluttered-environment)
      test -s "${gcopter_lic}" || { echo "missing required license file: ${gcopter_lic}" >&2; exit 1; }
      if [[ ! -s "${cluttered_lic}" ]]; then
        echo "missing verified license file generators/cluttered_environment/LICENSE; refusing to package ${package}" >&2
        exit 1
      fi
      {
        printf 'Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/\n'
        printf 'Upstream-Name: cluttered_environment\n\n'
        printf 'Files: *\n'
        printf 'License: MIT\n\n'
        tr -d '\r' < "${cluttered_lic}"
        printf '\nFiles: build-dependency xgc_math/geometry/geo_utils.hpp\n'
        printf 'Source: https://github.com/ZJU-FAST-Lab/GCOPTER\n'
        printf 'Copyright: 2021 Zhepei Wang (wangzhepei@live.com) and Fei Gao (fgaoaa@zju.edu.cn)\n'
        printf 'Comment: Header-only geometry utility used at build time via libxgc-math-geometry-dev; quickhull.hpp is public domain (Antti Kuukka).\n'
        printf 'License: MIT\n\n'
        tr -d '\r' < "${gcopter_lic}"
      } > "${doc_dir}/copyright"
      ;;
    ros-noetic-xgc-mockamap)
      test -s "${gpl3_lic}" || { echo "missing required license file: ${gpl3_lic}" >&2; exit 1; }
      if [[ ! -s "${mockamap_notice}" ]]; then
        echo "missing verified notice file generators/mockamap/NOTICE; refusing to package ${package}" >&2
        exit 1
      fi
      test -s "${perlin_hdr}" || { echo "missing required attribution header: ${perlin_hdr}" >&2; exit 1; }
      {
        printf 'Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/\n'
        printf 'Upstream-Name: mockamap\n'
        printf 'Source: https://github.com/HKUST-Aerial-Robotics/mockamap\n'
        printf 'Copyright: William.Wu (HKUST-Aerial-Robotics/mockamap contributors)\n'
        printf 'Comment: Ported to ROS Noetic with configurable frame_id by XGC Team.\n'
        printf 'Corresponding-Source: /usr/share/xgc2/gpl-source/ros-noetic-xgc-mockamap/ros-noetic-xgc-mockamap_%s_source.tar.gz (BUILD.md, SOURCE-MANIFEST.json, SOURCE-SHA256SUMS)\n\n' "${VERSION}"
        tr -d '\r' < "${mockamap_notice}"
        printf '\nFiles: include/perlinnoise.hpp src/perlinnoise.cpp\n'
        sed -n '7,9p' "${perlin_hdr}" | tr -d '\r'
        printf '\nFiles: *\n'
        printf 'License: GPL-3.0-only\n\n'
        tr -d '\r' < "${gpl3_lic}"
      } > "${doc_dir}/copyright"
      ;;
    ros-noetic-xgc-scene-generation)
      test -s "${mit_lic}" || { echo "missing required license file: ${mit_lic}" >&2; exit 1; }
      test -s "${gcopter_lic}" || { echo "missing required license file: ${gcopter_lic}" >&2; exit 1; }
      test -s "${gpl3_lic}" || { echo "missing required license file: ${gpl3_lic}" >&2; exit 1; }
      if [[ ! -s "${cluttered_lic}" || ! -s "${mockamap_notice}" ]]; then
        echo "missing verified license/notice files for scene-generation member packages (generators/cluttered_environment/LICENSE, generators/mockamap/NOTICE); refusing to package ${package}" >&2
        exit 1
      fi
      test -s "${perlin_hdr}" || { echo "missing required attribution header: ${perlin_hdr}" >&2; exit 1; }
      {
        printf 'Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/\n'
        printf 'Upstream-Name: xgc-scene-generation\n\n'
        printf 'Files: ros-noetic-xgc-scene-runtime\n'
        printf 'Copyright: 2026 XGC Team\n'
        printf 'License: MIT\n\n'
        tr -d '\r' < "${mit_lic}"
        printf '\nFiles: ros-noetic-xgc-cluttered-environment\n'
        printf 'License: MIT\n\n'
        tr -d '\r' < "${cluttered_lic}"
        printf '\nFiles: build-dependency xgc_math/geometry/geo_utils.hpp\n'
        printf 'Source: https://github.com/ZJU-FAST-Lab/GCOPTER\n'
        printf 'Copyright: 2021 Zhepei Wang (wangzhepei@live.com) and Fei Gao (fgaoaa@zju.edu.cn)\n'
        printf 'License: MIT\n\n'
        tr -d '\r' < "${gcopter_lic}"
        printf '\nFiles: ros-noetic-xgc-mockamap\n'
        printf 'Source: https://github.com/HKUST-Aerial-Robotics/mockamap\n'
        printf 'Copyright: William.Wu (HKUST-Aerial-Robotics/mockamap contributors)\n'
        printf 'Comment: Ported to ROS Noetic with configurable frame_id by XGC Team.\n'
        printf 'Corresponding-Source: Provided by ros-noetic-xgc-mockamap at /usr/share/xgc2/gpl-source/ros-noetic-xgc-mockamap/ros-noetic-xgc-mockamap_%s_source.tar.gz\n' "${VERSION}"
        printf 'License: GPL-3.0-only\n\n'
        tr -d '\r' < "${mockamap_notice}"
        printf '\n'
        sed -n '7,9p' "${perlin_hdr}" | tr -d '\r'
        printf '\n'
        tr -d '\r' < "${gpl3_lic}"
      } > "${doc_dir}/copyright"
      ;;
    *)
      echo "unknown scene-generation package for copyright: ${package}" >&2
      exit 2
      ;;
  esac
  chmod 0644 "${doc_dir}/copyright"
  test -s "${doc_dir}/copyright"
}

bundle_package_gpl_source() {
  local pkg_root="$1"
  local package="$2"
  local bundler="${SCRIPT_DIR}/bundle_gpl_source.py"
  local source_dist_dir="${REPO_ROOT}/.xgc2/source-dist"

  case "${package}" in
    ros-noetic-xgc-mockamap)
      python3 "${bundler}" bundle \
        --pkg-root "${pkg_root}" \
        --package "${package}" \
        --version "${VERSION}" \
        --source-dir "${REPO_ROOT}/generators/mockamap" \
        --source-name mockamap \
        --upstream-url "https://github.com/HKUST-Aerial-Robotics/mockamap" \
        --build-doc "${source_dist_dir}/ros-noetic-xgc-mockamap.BUILD.md" \
        --license-spdx "GPL-3.0-only" \
        --license-file "GPL-3.0-only.txt=${REPO_ROOT}/LICENSES/GPL-3.0-only.txt" \
        --require-source-file "NOTICE" \
        --require-source-file "CMakeLists.txt" \
        --require-source-file "package.xml" \
        --require-source-file "include/maps.hpp" \
        --require-source-file "include/perlinnoise.hpp" \
        --require-source-file "src/mockamap.cpp" \
        --require-source-file "src/maps.cpp" \
        --require-source-file "src/perlinnoise.cpp" \
        --build-dep "build-essential" \
        --build-dep "cmake (>= 3.0.2)" \
        --build-dep "clang-10" \
        --build-dep "ros-noetic-catkin" \
        --build-dep "ros-noetic-roscpp" \
        --build-dep "ros-noetic-sensor-msgs" \
        --build-dep "ros-noetic-pcl-ros" \
        --build-dep "ros-noetic-pcl-conversions" \
        --runtime-dep "ros-noetic-roscpp" \
        --runtime-dep "ros-noetic-sensor-msgs" \
        --runtime-dep "ros-noetic-pcl-ros" \
        --runtime-dep "ros-noetic-pcl-conversions"
      ;;
    *)
      ;;
  esac
}

write_control() {
  local pkg_root="$1"
  local package="$2"
  local depends="$3"
  local description="$4"

  mkdir -p "${pkg_root}/DEBIAN" "${pkg_root}/usr/share/doc/${package}"
  cat > "${pkg_root}/DEBIAN/control" <<CONTROL_EOF
Package: ${package}
Version: ${VERSION}
Section: misc
Priority: optional
Architecture: ${ARCH}
Maintainer: XGroundControl Maintainers <apt@xgroundcontrol.com>
Depends: ${depends}
Description: ${description}
CONTROL_EOF
  printf '%s package\n' "${package}" > "${pkg_root}/usr/share/doc/${package}/README"
  write_copyright "${pkg_root}" "${package}"
  chmod 0755 "${pkg_root}/DEBIAN"
}

copy_ros_package_paths() {
  local ros_pkg="$1"
  local dst_root="$2"

  copy_path "${PREFIX_ROOT}/share/${ros_pkg}" "${dst_root}"
  copy_path "${PREFIX_ROOT}/include/${ros_pkg}" "${dst_root}"
  copy_path "${PREFIX_ROOT}/lib/${ros_pkg}" "${dst_root}"
  copy_path "${PREFIX_ROOT}/lib/lib${ros_pkg}.a" "${dst_root}"
  if [[ "$ros_pkg" == xgc2_world_lidar ]]; then
    local cpu_lib="${PREFIX_ROOT}/lib/libxgc2_world_lidar.a"
    local legacy_gpu="${PREFIX_ROOT}/lib/libxgc2_world_lidar_cloud_gpu.a"
    test -s "$cpu_lib" || { echo "missing installed CPU library: $cpu_lib" >&2; exit 1; }
    test ! -e "$legacy_gpu" || { echo "legacy GPU archive must not be packaged: $legacy_gpu" >&2; exit 1; }
  fi
  copy_path "${PREFIX_ROOT}/lib/pkgconfig/${ros_pkg}.pc" "${dst_root}"
  copy_path "${PREFIX_ROOT}/lib/python2.7/dist-packages/${ros_pkg}" "${dst_root}"
  copy_path "${PREFIX_ROOT}/lib/python3/dist-packages/${ros_pkg}" "${dst_root}"
  copy_path "${PREFIX_ROOT}/share/gennodejs/ros/${ros_pkg}" "${dst_root}"
  copy_path "${PREFIX_ROOT}/share/common-lisp/ros/${ros_pkg}" "${dst_root}"
  copy_path "${PREFIX_ROOT}/share/roseus/ros/${ros_pkg}" "${dst_root}"
}

build_ros_package_deb() {
  local package="$1"
  local ros_pkg="$2"
  local depends="$3"
  local description="$4"

  local pkg_root="${BUILD_DIR}/${package}"
  rm -rf "${pkg_root}"
  mkdir -p "${pkg_root}"

  test -f "${PREFIX_ROOT}/share/${ros_pkg}/package.xml" || {
    echo "missing installed ROS package: ${ros_pkg}" >&2; exit 1;
  }
  copy_ros_package_paths "${ros_pkg}" "${pkg_root}"
  write_control "${pkg_root}" "${package}" "${depends}" "${description}"
  bundle_package_gpl_source "${pkg_root}" "${package}"
  fakeroot dpkg-deb --build "${pkg_root}" "${OUTPUT_DIR}/${package}_${VERSION}_${ARCH}.deb" >/dev/null
}

if should_build_package "${env_pkg}"; then
  build_ros_package_deb \
    "${env_pkg}" \
    "cluttered_environment" \
    "ros-noetic-roscpp, ros-noetic-rospy, ros-noetic-geometry-msgs, ros-noetic-std-msgs, ros-noetic-visualization-msgs, ros-noetic-tf2, ros-noetic-tf2-geometry-msgs, ros-noetic-tf2-ros, python3-yaml" \
    "XGC2 cluttered simulation environment manager"
fi

if should_build_package "${mockamap_pkg}"; then
  build_ros_package_deb \
    "${mockamap_pkg}" \
    "mockamap" \
    "ros-noetic-roscpp, ros-noetic-sensor-msgs, ros-noetic-pcl-ros, ros-noetic-pcl-conversions" \
    "XGC2 procedural point-cloud map generator"
fi

if should_build_package "${scene_pkg}"; then
  build_ros_package_deb \
    "${scene_pkg}" \
    "xgc2_scene_runtime" \
    "python3-xgc-math-geometry (>= 0.6.0-12~focal), python3-yaml, python3-xgc-xrpc (>= 0.2.1-9~focal)" \
    "XGC2 pure Python scene authoring and golden-reference tools"
fi

if should_build_package "${world_lidar_pkg}"; then
  build_ros_package_deb \
    "${world_lidar_pkg}" \
    "xgc2_world_lidar" \
    "libxgc-math-scene-dev (>= 0.6.0-12~focal)" \
    "XGC2 numerical world-frame lidar and surface-sampling library"
fi

if should_build_package "${meta_pkg}"; then
  meta_root="${BUILD_DIR}/${meta_pkg}"
  rm -rf "${meta_root}"
  mkdir -p "${meta_root}"
  write_control \
    "${meta_root}" \
    "${meta_pkg}" \
    "${scene_pkg} (= ${VERSION}), ${env_pkg} (= ${VERSION}), ${mockamap_pkg} (= ${VERSION})" \
    "XGC2 scene generation package set"
  fakeroot dpkg-deb --build "${meta_root}" "${OUTPUT_DIR}/${meta_pkg}_${VERSION}_${ARCH}.deb" >/dev/null
fi

find "${OUTPUT_DIR}" -maxdepth 1 -type f -name '*.deb' -print | sort
