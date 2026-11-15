#!/usr/bin/env bash
# Regression tests on the real Jason/CArtAgO runtime.
#   tests/rules_test.jcm        rule level (risk score, trend, deviation, tiers)
#   tests/coordinator_test.jcm  coordinator contract (idempotent retries, risk unavailable,
#                               episode correlation with concurrent alerts and late messages)
#   tests/context_transition_test.jcm  invalid transitions and monitoring continuity
#   tests/alert_handover_test.jcm      failed delivery across multiple handovers
#   tests/alert_peer_absent_test.jcm   failed delivery without the other monitor
#   tests/alert_delayed_completion_test.jcm  completion after handover
#   tests/opposite_alert_test.jcm     direction changes and outdoor confirmation
#   tests/opposite_delayed_test.jcm   delayed completion after direction reversal
#   tests/handover_timeout_test.jcm   hand-over delayed beyond the manager timeout
#   tests/handover_rapid_test.jcm     delayed hand-over and rapid return
#   tests/handover_lost_ack_test.jcm  take-over confirmation lost
#   tests/handover_merge_test.jcm     readings before the state arrives; late state merged
#   tests/monitor_restart_test.jcm    restarted monitor: its new alert is not taken for a retry
#   tests/dialogue_test.jcm           dialogue with the 112 on behalf of the patient (phase M)
# Usage: tests/run_tests.sh      (exit 0 only if every test passes)
set -uo pipefail
cd "$(dirname "$0")/.."
rc=0
for jcm in tests/rules_test.jcm tests/coordinator_test.jcm tests/context_transition_test.jcm \
  tests/alert_handover_test.jcm tests/alert_peer_absent_test.jcm tests/alert_delayed_completion_test.jcm \
  tests/opposite_alert_test.jcm tests/opposite_delayed_test.jcm \
  tests/handover_timeout_test.jcm tests/handover_rapid_test.jcm tests/handover_lost_ack_test.jcm \
  tests/handover_merge_test.jcm tests/monitor_restart_test.jcm tests/dialogue_test.jcm; do
  echo "== $jcm"
  if ! out=$(timeout --foreground "${TEST_TIMEOUT:-300}" ./gradlew -q --console=plain runScenario -Pjcm="$jcm" 2>&1); then
    echo "$out"
    echo "[TEST] runner failed for $jcm"
    rc=1
    continue
  fi
  echo "$out" | grep -E "\[TEST\]" | sed 's/^.*\[TEST\]/[TEST]/'
  summary=$(echo "$out" | grep -E "\[TEST\] SUMMARY" | tail -1)
  if [ -z "$summary" ]; then echo "[TEST] no summary: the test agent did not finish"; rc=1; continue; fi
  echo "$summary" | grep -q "failed=0" || rc=1
done
exit $rc
