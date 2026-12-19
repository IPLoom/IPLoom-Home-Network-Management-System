#!/usr/bin/env bash
set -euo pipefail

# Bump IPLoom version everywhere (VERSION, ui/package.json, ui/package-lock.json, UI fallbacks).
# Does NOT commit or push automatically.
#
# Usage:
#   ./release.sh patch        # 1.0.3 -> 1.0.4
#   ./release.sh minor        # 1.0.3 -> 1.1.0
#   ./release.sh major        # 1.0.3 -> 2.0.0
#   ./release.sh 1.2.0        # set explicit version

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VERSION_FILE="$ROOT_DIR/VERSION"

if [ $# -ne 1 ]; then
  echo "Usage: ./release.sh <patch|minor|major|X.Y.Z>"
  exit 1
fi

CURRENT="$(tr -d '\r\n' < "$VERSION_FILE")"
IFS='.' read -r MAJOR MINOR PATCH <<< "$CURRENT"

ARG="${1#v}"
case "$ARG" in
  patch) NEW_VERSION="${MAJOR}.${MINOR}.$((PATCH + 1))" ;;
  minor) NEW_VERSION="${MAJOR}.$((MINOR + 1)).0" ;;
  major) NEW_VERSION="$((MAJOR + 1)).0.0" ;;
  *)
    if [[ ! "$ARG" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
      echo "Error: invalid version '$1' (expected patch, minor, major, or X.Y.Z)"
      exit 1
    fi
    NEW_VERSION="$ARG"
    ;;
esac

echo "Updating IPLoom version: $CURRENT -> $NEW_VERSION"

# 1. Root VERSION file
printf '%s\n' "$NEW_VERSION" > "$VERSION_FILE"

# 2. ui/package.json and ui/package-lock.json
node -e '
const fs = require("fs");
const ver = process.argv[1];
const pkgPath = process.argv[2];
const lockPath = process.argv[3];

const pkg = JSON.parse(fs.readFileSync(pkgPath, "utf8"));
pkg.version = ver;
fs.writeFileSync(pkgPath, JSON.stringify(pkg, null, 4) + "\n");

if (fs.existsSync(lockPath)) {
  const lock = JSON.parse(fs.readFileSync(lockPath, "utf8"));
  lock.version = ver;
  if (lock.packages && lock.packages[""]) {
    lock.packages[""].version = ver;
  }
  fs.writeFileSync(lockPath, JSON.stringify(lock, null, 2) + "\n");
}
' "$NEW_VERSION" "$ROOT_DIR/ui/package.json" "$ROOT_DIR/ui/package-lock.json"

# 3. UI fallback version strings
for f in "$ROOT_DIR/ui/src/components/Layout.vue" "$ROOT_DIR/ui/src/views/Login.vue"; do
  if [ -f "$f" ]; then
    sed -i -E "s/(VITE_APP_VERSION \|\| ')v[0-9]+\.[0-9]+\.[0-9]+(')/\1v${NEW_VERSION}\2/" "$f"
  fi
done

echo "Updated:"
echo "  - VERSION"
echo "  - ui/package.json"
echo "  - ui/package-lock.json"
echo "  - ui/src/components/Layout.vue"
echo "  - ui/src/views/Login.vue"
echo ""
echo "Next: review 'git diff', commit, and push to master to publish ghcr.io/iploom/iploom:${NEW_VERSION} + GitHub Release v${NEW_VERSION}."
