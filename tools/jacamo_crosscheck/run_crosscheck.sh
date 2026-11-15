#!/usr/bin/env bash
# Run the JaCaMo cross-check: one fresh JVM per patient, trace gzipped in raw/.
# Usage: tools/jacamo_crosscheck/run_crosscheck.sh [pattern]   (default: all)
# The header records the commit and the number of modified files under src/.
set -uo pipefail
cd "$(dirname "$0")/../.."
mkdir -p tools/jacamo_crosscheck/raw
pat="${1:-*}"
for jcm in tools/jacamo_crosscheck/jcm/${pat}.jcm; do
  pid=$(basename "$jcm" .jcm)
  out="tools/jacamo_crosscheck/raw/${pid}.log"
  [ -f "${out}.gz" ] && continue          # resumable
  {
    echo "# scenario=${pid} label=crosscheck commit=$(git rev-parse --short HEAD) dirty=$(git status --porcelain -- src | wc -l)"
    echo "# started=$(date -Iseconds)"
  } > "$out"
  timeout "${CROSSCHECK_TIMEOUT:-400}" ./gradlew -q --console=plain runScenario -Pjcm="$jcm" >> "$out" 2>&1
  rc=$?
  echo "# exit=${rc} finished=$(date -Iseconds)" >> "$out"
  gzip -9 "$out"
  echo "$pid exit=$rc"
done
echo DONE
