#!/usr/bin/env bash
# Validates and publishes the Qbeast engine and its Blueprint to an OCI
# marketplace registry with the awc-marketplace CLI.
#
#   REGISTRY=registry.example.com NAMESPACE=awc-marketplace ./publish.sh          # dry run
#   REGISTRY=registry.example.com NAMESPACE=awc-marketplace ./publish.sh --push   # real push
#
# The engine publish copies the images and charts of imagecatalog.yaml and
# chartcatalog.yaml from the Qbeast registry into REGISTRY/NAMESPACE (skipping
# what mirror.sh already copied) and repoints the published catalogs at them.
# It needs a login to both registries (see mirror.sh for the Qbeast one).
#
# Env: AWC_MARKETPLACE (binary, default awc-marketplace), REGISTRY, NAMESPACE.
# Schema version 2: the manifests are v1alpha10, which schema version 1 rejects.
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AWC="${AWC_MARKETPLACE:-awc-marketplace}"
: "${REGISTRY:?set REGISTRY, the marketplace registry host}"
: "${NAMESPACE:?set NAMESPACE, the marketplace namespace}"
case "$REGISTRY/$NAMESPACE" in
  *example.invalid*|*replace-me*|*"<"*|*">"*)
    echo "Replace placeholder registry settings in a private working copy before publishing." >&2
    exit 1 ;;
esac
python3 - "$DIR" <<'PY'
import sys
from pathlib import Path
import yaml

root = Path(sys.argv[1])
for filename, key in (("imagecatalog.yaml", "images"), ("chartcatalog.yaml", "charts")):
    data = yaml.safe_load((root / filename).read_text())
    entries = (data.get("spec") or {}).get(key) or []
    if not entries or any(
        not entry.get(field) or any(marker in str(entry[field]).lower()
                                    for marker in ("example.invalid", "replace-me", "<", ">"))
        for entry in entries for field in ("registry", "repository")
    ):
        sys.exit("Replace placeholder catalog locations in a private working copy before publishing.")
PY
SCHEMA_VERSION=2
ENGINE="$(yq '.metadata.name' "$DIR/engine.yaml")"
# v1alpha10 engines carry no version: the engine is published under the
# Blueprint instance's minimumVersion, which the Blueprint publish requires.
VERSION="$(ENGINE="$ENGINE" yq '.spec.instances[] | select(.engine == strenv(ENGINE)) | .minimumVersion' "$DIR/blueprint.yaml")"
INSTANCES="$(yq '.spec.instances[] | [.name, .engine, .minimumVersion] | @tsv' "$DIR/blueprint.yaml")"
[ -n "$ENGINE" ] && [ -n "$VERSION" ] && [ -n "$INSTANCES" ] || {
  echo "Engine name, version and Blueprint instances are required." >&2
  exit 1
}
INSTANCE_ARGS=()
while IFS=$'\t' read -r instance engine version; do
  [ -n "$instance" ] && [ -n "$engine" ] && [ -n "$version" ] || {
    echo "Each Blueprint instance needs a name, engine and minimumVersion." >&2
    exit 1
  }
  INSTANCE_ARGS+=(--instance "$instance=$engine:$version")
done <<< "$INSTANCES"
[ "${#INSTANCE_ARGS[@]}" -gt 0 ] || { echo "Blueprint instances are missing." >&2; exit 1; }
PUSH=()
if [ "${1:-}" = "--push" ]; then PUSH=(--push); fi

echo "==> Linting"
"$AWC" lint --schema-version "$SCHEMA_VERSION" "$DIR"
"$AWC" lint --schema-version "$SCHEMA_VERSION" --blueprint "$DIR/blueprint.yaml"

echo "==> Publishing engine $ENGINE $VERSION"
"$AWC" publish --version "$VERSION" --namespace "$NAMESPACE" \
  --destination-registry "$REGISTRY" --schema-version "$SCHEMA_VERSION" \
  ${PUSH[@]+"${PUSH[@]}"} --force "$DIR"

echo "==> Publishing blueprint $(yq '.metadata.name' "$DIR/blueprint.yaml") $VERSION"
"$AWC" publish --version "$VERSION" --namespace "$NAMESPACE" \
  --destination-registry "$REGISTRY" --schema-version "$SCHEMA_VERSION" \
  --blueprint "$DIR/blueprint.yaml" \
  "${INSTANCE_ARGS[@]}" \
  ${PUSH[@]+"${PUSH[@]}"} --force

if [ "${#PUSH[@]}" -gt 0 ]; then
  "$AWC" catalog fetch --registry "$REGISTRY" --namespace "$NAMESPACE"
  echo "Pushed. The Console picks the new version up at its next catalog sync."
else
  echo "Dry run complete. Re-run with --push to publish."
fi
