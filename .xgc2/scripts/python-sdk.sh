#!/usr/bin/env bash
# SPDX-License-Identifier: LicenseRef-XGC-NonCommercial-1.0
# Read only the signed product index. Ignore installed and unrelated versions.
set -euo pipefail
list=${XGC2_APT_LIST_FILE:-/etc/apt/sources.list.d/xgc2.list}
candidate=$(LC_ALL=C apt-cache -o Dir::Etc::sourcelist="$list" -o Dir::Etc::sourceparts=- \
  -o Dir::Cache::pkgcache= -o Dir::Cache::srcpkgcache= -o Dir::State::status=/dev/null \
  policy python3-xgc-xrpc | awk '$1 == "Candidate:" {print $2}')
if [[ "$candidate" != 0.2.1-9~focal ]]; then
  echo "Expected python3-xgc-xrpc=0.2.1-9~focal, found $candidate" >&2
  exit 1
fi
printf '%s\n' "$candidate"
