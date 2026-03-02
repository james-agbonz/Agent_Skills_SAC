"""
Deterministic deployment planning — rule-based step ordering.

Rules:
1. If has_db_migration → run migration first (high risk)
2. Run health checks on dependent services
3. Deploy the service
4. Run smoke tests
5. If dependent services exist → notify them

Risk escalation:
- DB migration → HIGH
- >3 dependent services → MEDIUM
- Production environment → +1 risk level
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from schemas.deployment_planning import (
    DeploymentPlanningInput,
    DeploymentPlanningOutput,
    DeploymentStep,
    RiskLevel,
)


def _escalate_risk(base: RiskLevel, environment: str) -> RiskLevel:
    """Escalate risk level for production environments."""
    levels = [RiskLevel.LOW, RiskLevel.MEDIUM, RiskLevel.HIGH, RiskLevel.CRITICAL]
    idx = levels.index(base)
    if environment == "production" and idx < len(levels) - 1:
        return levels[idx + 1]
    return base


def plan_deployment(inp: DeploymentPlanningInput) -> DeploymentPlanningOutput:
    """Generate a deterministic deployment plan based on if-else rules."""
    steps = []
    order = 1
    overall_risk = RiskLevel.LOW
    downtime = 0

    # Step 1: DB migration (if needed)
    if inp.has_db_migration:
        steps.append(DeploymentStep(
            order=order,
            action="run_db_migration",
            target=inp.repo_name,
            risk_level=RiskLevel.HIGH,
            rollback_action="rollback_migration",
        ))
        order += 1
        overall_risk = RiskLevel.HIGH
        downtime += 5

    # Step 2: Health checks on dependent services
    for svc in inp.dependent_services:
        steps.append(DeploymentStep(
            order=order,
            action="health_check",
            target=svc,
            risk_level=RiskLevel.LOW,
            rollback_action=None,
        ))
        order += 1

    # Risk escalation for many dependencies
    if len(inp.dependent_services) > 3:
        if overall_risk == RiskLevel.LOW:
            overall_risk = RiskLevel.MEDIUM

    # Step 3: Deploy the service
    deploy_risk = RiskLevel.MEDIUM if inp.has_db_migration else RiskLevel.LOW
    steps.append(DeploymentStep(
        order=order,
        action="deploy",
        target=inp.repo_name,
        risk_level=deploy_risk,
        rollback_action="rollback_deploy",
    ))
    order += 1
    downtime += 2

    # Step 4: Smoke tests
    steps.append(DeploymentStep(
        order=order,
        action="smoke_test",
        target=inp.repo_name,
        risk_level=RiskLevel.LOW,
        rollback_action=None,
    ))
    order += 1

    # Step 5: Notify dependent services
    for svc in inp.dependent_services:
        steps.append(DeploymentStep(
            order=order,
            action="notify_dependency",
            target=svc,
            risk_level=RiskLevel.LOW,
            rollback_action=None,
        ))
        order += 1

    # Escalate overall risk for production
    overall_risk = _escalate_risk(overall_risk, inp.environment)
    requires_maintenance = inp.has_db_migration and inp.environment == "production"

    return DeploymentPlanningOutput(
        steps=steps,
        overall_risk=overall_risk,
        estimated_downtime_minutes=downtime,
        requires_maintenance_window=requires_maintenance,
    )
