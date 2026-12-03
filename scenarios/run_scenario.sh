#!/usr/bin/env bash
# Run one end-to-end scenario with the real JaCaMo agents, in a fresh JVM,
# and save the unedited console trace.
#
# Usage: scenarios/run_scenario.sh <scenario> <run-label>
#   e.g. scenarios/run_scenario.sh s2_controlled run1
#        scenarios/run_scenario.sh s2_controlled baseline_run1
#        scenarios/run_scenario.sh ablation/a1_s6_no_cbr abl_run1
# Output: scenario_results/raw/<scenario>_<run-label>.log
set -euo pipefail
cd "$(dirname "$0")/.."

scenario="$1"
label="$2"
jcm="scenarios/${scenario}.jcm"
# Scenarios in a subfolder (e.g. ablation/a1_s6_no_cbr) write their trace
# directly in scenario_results/raw/, named after the file only.
out="scenario_results/raw/$(basename "${scenario}")_${label}.log"

[ -f "$jcm" ] || { echo "No such scenario: $jcm" >&2; exit 2; }
mkdir -p scenario_results/raw

{
  echo "# scenario=${scenario} label=${label} commit=$(git rev-parse --short HEAD) dirty=$(git status --porcelain -- src | wc -l)"
  echo "# started=$(date -Iseconds)"
} > "$out"

# Safety timeout (default 180 s, override with SCENARIO_TIMEOUT=<seconds>):
# the driver stops the MAS itself after the last step.
set +e
timeout --foreground "${SCENARIO_TIMEOUT:-180}" ./gradlew -q --console=plain runScenario -Pjcm="$jcm" >> "$out" 2>&1
rc=$?
set -e
echo "# exit=${rc} finished=$(date -Iseconds)" >> "$out"
echo "$out (exit=${rc})"
