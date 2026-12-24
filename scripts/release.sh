#!/usr/bin/env bash
set -euo pipefail

# Build and publish a GitHub release for Switch Control.
# Stages everything inside a temporary directory (mktemp -d) with trap cleanup EXIT,
# so nothing is ever written to dist/ or left on disk after a release finishes or fails.

MBEDTLS_ROOT=""
NOTES_FILE=""
DRY_RUN=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --mbedtls-root) MBEDTLS_ROOT="${2:-}"; shift 2 ;;
    --notes-file) NOTES_FILE="${2:-}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help)
      echo "usage: $0 --mbedtls-root <path> [--notes-file <file>] [--dry-run]"
      exit 0
      ;;
    *) echo "error: unknown option: $1" >&2; exit 2 ;;
  esac
done

if [[ -z "$MBEDTLS_ROOT" ]]; then
  echo "error: --mbedtls-root is required" >&2
  exit 2
fi

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

export PYTHONDONTWRITEBYTECODE=1
VERSION="$(python3 -c 'import sys; sys.path.insert(0, "scripts"); import assemble_release; print(assemble_release.VERSION)')"
TAG="v${VERSION}"
WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/switch-control-release-${VERSION}.XXXXXX")"
cleanup() {
  rm -rf "$WORK_DIR"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
export TMPDIR="$WORK_DIR"

OUT_DIR="$WORK_DIR/release"
python3 "$ROOT_DIR/scripts/assemble_release.py" "$OUT_DIR" --mbedtls-root "$MBEDTLS_ROOT"

ZIP_FILE="switch-control-${VERSION}.zip"
SOURCE_FILE="switch-control-${VERSION}-mbedtls-source.tar.gz"
python3 "$ROOT_DIR/scripts/dependency_source.py" "$MBEDTLS_ROOT" "$OUT_DIR/$SOURCE_FILE"
(cd "$OUT_DIR" && /usr/bin/shasum -a 256 "$ZIP_FILE" release.json "$SOURCE_FILE" > SHA256SUMS)
cat "$OUT_DIR/SHA256SUMS"

if [[ "$DRY_RUN" == "1" ]]; then
  echo "Dry run complete; temporary workspace will be removed on exit."
  exit 0
fi

if ! git rev-parse "$TAG" >/dev/null 2>&1; then
  git tag -a "$TAG" -m "Switch Control ${VERSION}"
  git push origin "$TAG"
fi

if [[ -n "$NOTES_FILE" ]]; then
  gh release create "$TAG" "$OUT_DIR/$ZIP_FILE" "$OUT_DIR/release.json" "$OUT_DIR/$SOURCE_FILE" "$OUT_DIR/SHA256SUMS" \
    --title "Switch Control ${VERSION}" \
    --notes-file "$NOTES_FILE"
else
  gh release create "$TAG" "$OUT_DIR/$ZIP_FILE" "$OUT_DIR/release.json" "$OUT_DIR/$SOURCE_FILE" "$OUT_DIR/SHA256SUMS" \
    --title "Switch Control ${VERSION}" \
    --generate-notes
fi
echo "Published GitHub release ${TAG}. Temporary release files will be removed on exit."
