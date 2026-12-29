#!/usr/bin/env bash
# Distributed by .github/ci/product-apt/sync.py. Select the exact SDK candidate
# from product-apt.sh's signed indexes. Ignore other repos and installed versions.
set -euo pipefail
package=${1:?package}
suite=${2:?suite}
case "$package:$suite" in
  libxgc-math-scene-dev:focal) target=0.6.0-12~focal bootstrap=0.6.0-12~focal ;;
  python3-xgc-math-geometry:focal) target=0.6.0-12~focal bootstrap=0.6.0-12~focal ;;
  *) exit 2 ;;
esac
source_list=${XGC2_APT_LIST_FILE:-/etc/apt/sources.list.d/xgc2.list}
candidate=$(LC_ALL=C apt-cache -o Dir::Etc::sourcelist="$source_list" -o Dir::Etc::sourceparts=- \
    -o Dir::Cache::pkgcache= -o Dir::Cache::srcpkgcache= -o Dir::State::status=/dev/null \
    policy "$package" | awk '$1 == "Candidate:" { print $2 }')
if [[ "$candidate" == "$target" ]]; then
  printf '%s\n' "$candidate"
  exit 0
fi
# A staged build cannot satisfy a new dependency with the production SDK.
if [[ -z "${XGC2_APT_OVERLAY_URL:-}" && -z "${XGC2_DEPENDENCY_SET_DIGEST:-}" &&
      "$candidate" == "$bootstrap" ]]; then
  printf '%s\n' "$candidate"
  exit 0
fi
echo "Expected $package=$target from signed indexes, found $candidate" >&2
exit 1
