"""
Validate all test fixtures against deterministic implementations.

Checks that the expected values in each fixture JSON file match what the
deterministic function actually produces.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from schemas.deployment_planning import DeploymentPlanningInput
from schemas.failure_analysis import FailureAnalysisInput
from schemas.rollback_decision import RollbackDecisionInput

from deterministic.deployment_planning import plan_deployment
from deterministic.failure_analysis import analyze_failure
from deterministic.rollback_decision import decide_rollback


def validate_deployment_planning():
    """Validate deployment planning fixtures."""
    with open(os.path.join(os.path.dirname(__file__), "fixtures/deployment_planning_cases.json")) as f:
        cases = json.load(f)

    errors = []
    for case in cases:
        inp = DeploymentPlanningInput(**case["input"])
        result = plan_deployment(inp)
        expected = case["expected"]

        # Check overall_risk
        if result.overall_risk.value != expected["overall_risk"]:
            errors.append(f"  {case['id']} ({case['name']}): "
                          f"overall_risk: got '{result.overall_risk.value}', "
                          f"expected '{expected['overall_risk']}'")

        # Check requires_maintenance_window
        if result.requires_maintenance_window != expected["requires_maintenance_window"]:
            errors.append(f"  {case['id']} ({case['name']}): "
                          f"requires_maintenance_window: got {result.requires_maintenance_window}, "
                          f"expected {expected['requires_maintenance_window']}")

        # Check step_count
        actual_step_count = len(result.steps)
        if actual_step_count != expected["step_count"]:
            errors.append(f"  {case['id']} ({case['name']}): "
                          f"step_count: got {actual_step_count}, "
                          f"expected {expected['step_count']}")

    return errors


def validate_failure_analysis():
    """Validate failure analysis fixtures."""
    with open(os.path.join(os.path.dirname(__file__), "fixtures/failure_analysis_cases.json")) as f:
        cases = json.load(f)

    errors = []
    for case in cases:
        inp = FailureAnalysisInput(**case["input"])
        result = analyze_failure(inp)
        expected = case["expected"]

        # Check failure_category
        if result.failure_category.value != expected["failure_category"]:
            errors.append(f"  {case['id']} ({case['name']}): "
                          f"failure_category: got '{result.failure_category.value}', "
                          f"expected '{expected['failure_category']}'")

        # Check is_flaky
        if result.is_flaky != expected["is_flaky"]:
            errors.append(f"  {case['id']} ({case['name']}): "
                          f"is_flaky: got {result.is_flaky}, "
                          f"expected {expected['is_flaky']}")

    return errors


def validate_rollback_decision():
    """Validate rollback decision fixtures."""
    with open(os.path.join(os.path.dirname(__file__), "fixtures/rollback_decision_cases.json")) as f:
        cases = json.load(f)

    errors = []
    for case in cases:
        inp = RollbackDecisionInput(**case["input"])
        result = decide_rollback(inp)
        expected = case["expected"]

        # Check decision
        if result.decision.value != expected["decision"]:
            errors.append(f"  {case['id']} ({case['name']}): "
                          f"decision: got '{result.decision.value}', "
                          f"expected '{expected['decision']}'")

        # Check urgency
        if result.urgency.value != expected["urgency"]:
            errors.append(f"  {case['id']} ({case['name']}): "
                          f"urgency: got '{result.urgency.value}', "
                          f"expected '{expected['urgency']}'")

    return errors


def main():
    all_pass = True

    print("=" * 70)
    print("FIXTURE VALIDATION")
    print("=" * 70)

    # Deployment Planning
    print("\n[1/3] Deployment Planning (15 cases)")
    dp_errors = validate_deployment_planning()
    if dp_errors:
        all_pass = False
        print(f"  FAIL — {len(dp_errors)} mismatch(es):")
        for e in dp_errors:
            print(e)
    else:
        print("  PASS — all cases match")

    # Failure Analysis
    print("\n[2/3] Failure Analysis (15 cases)")
    fa_errors = validate_failure_analysis()
    if fa_errors:
        all_pass = False
        print(f"  FAIL — {len(fa_errors)} mismatch(es):")
        for e in fa_errors:
            print(e)
    else:
        print("  PASS — all cases match")

    # Rollback Decision
    print("\n[3/3] Rollback Decision (15 cases)")
    rb_errors = validate_rollback_decision()
    if rb_errors:
        all_pass = False
        print(f"  FAIL — {len(rb_errors)} mismatch(es):")
        for e in rb_errors:
            print(e)
    else:
        print("  PASS — all cases match")

    # Summary
    total_errors = len(dp_errors) + len(fa_errors) + len(rb_errors)
    print(f"\n{'=' * 70}")
    if all_pass:
        print(f"ALL 45 CASES PASS")
    else:
        print(f"FAILED: {total_errors} mismatch(es) across 45 cases")
    print(f"{'=' * 70}")

    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
