#!/usr/bin/env bash
set -euo pipefail

# Only published product dependencies may be installed here. The versioned
# build image owns the compiler, official ROS packages, and Python toolchain.
: "${ROS_DISTRO:?ROS_DISTRO must be set in the build image}"
case "${ROS_DISTRO}" in
  noetic) suite=focal ;;
  *) echo "unsupported ROS_DISTRO: ${ROS_DISTRO}" >&2; exit 1 ;;
esac

bash "$(dirname "$0")/product-apt.sh" "$suite"
apt-get update -o Dir::Etc::sourcelist=sources.list.d/xgc2.list -o Dir::Etc::sourceparts=-
selected_math="$(bash "$(dirname "$0")/sdk-version.sh" libxgc-math-scene-dev "$suite")"
codec_version="$(bash "$(dirname "$0")/sdk-version.sh" python3-xgc-math-geometry "$suite")"
xrpc_version="$(bash "$(dirname "$0")/python-sdk.sh")"
apt-get install -y --no-install-recommends "libxgc-math-scene-dev=$selected_math" "python3-xgc-math-geometry=$codec_version" \
  "python3-xgc-xrpc=$xrpc_version"
test "$(dpkg-query -W -f='${Version}' python3-xgc-xrpc)" = "$xrpc_version"
test "$(dpkg-query -W -f='${Version}' libxgc-math-geometry-dev)" = "$selected_math"

math_version="$(dpkg-query -W -f='${Version}' libxgc-math-scene-dev)"
test "$math_version" = "$selected_math"
test "$(dpkg-query -W -f='${Version}' python3-xgc-math-geometry)" = "$codec_version"
dpkg --compare-versions "${math_version}" ge '0.6.0-12~focal'
test -f /usr/include/xgc_math/scene/ellipse_ring.hpp
