"""
Deterministic rollback decision — threshold-based rules.

Rules:
- Error rate after >= 3× error rate before → ROLLBACK (critical)
- Error rate after >= 2× error rate before → ROLLBACK (high)
- Error rate after > 5% absolute → ROLLBACK (high)
- Latency p95 after >= 3× before → ROLLBACK (high)
- Latency p95 after >= 2× before → ROLLBACK (medium)
- CPU > 90% → ROLLBACK (medium)
- CPU > 80% with error rate increase → ROLLBACK (medium)
- Any "critical" alert active → ROLLBACK (critical)
- Log snippet contains "panic" / "fatal" / "segfault" → ROLLBACK (critical)
- Otherwise → CONTINUE
"""

import re
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from schemas.rollback_decision import (
    RollbackDecisionInput,
    RollbackDecisionOutput,
    Decision,
    Urgency,
)


def decide_rollback(inp: RollbackDecisionInput) -> RollbackDecisionOutput:
    """Make a deterministic rollback/continue decision based on threshold rules."""
    factors = []
    should_rollback = False
    confidence = 1.0

    # Numeric urgency levels for proper comparison (string enum values compare wrong)
    _URGENCY_ORDER = {Urgency.LOW: 0, Urgency.MEDIUM: 1, Urgency.HIGH: 2, Urgency.CRITICAL: 3}
    urgency_level = 0  # starts at LOW

    def set_min_urgency(level: Urgency):
        nonlocal urgency_level
        urgency_level = max(urgency_level, _URGENCY_ORDER[level])

    error_ratio = (inp.error_rate_after / inp.error_rate_before) if inp.error_rate_before > 0 else (
        float("inf") if inp.error_rate_after > 0 else 1.0
    )
    latency_ratio = (inp.latency_p95_after / inp.latency_p95_before) if inp.latency_p95_before > 0 else (
        float("inf") if inp.latency_p95_after > 0 else 1.0
    )

    # Rule 1: Error rate 3x+ → critical rollback
    if error_ratio >= 3.0:
        factors.append(f"Error rate increased {error_ratio:.1f}x (from {inp.error_rate_before}% to {inp.error_rate_after}%)")
        should_rollback = True
        set_min_urgency(Urgency.CRITICAL)

    # Rule 2: Error rate 2x+ → high rollback
    elif error_ratio >= 2.0:
        factors.append(f"Error rate doubled (from {inp.error_rate_before}% to {inp.error_rate_after}%)")
        should_rollback = True
        set_min_urgency(Urgency.HIGH)

    # Rule 3: Absolute error rate > 5%
    if inp.error_rate_after > 5.0:
        factors.append(f"Error rate exceeds 5% threshold ({inp.error_rate_after}%)")
        should_rollback = True
        set_min_urgency(Urgency.HIGH)

    # Rule 4: Latency 3x+ → high rollback
    if latency_ratio >= 3.0:
        factors.append(f"P95 latency increased {latency_ratio:.1f}x (from {inp.latency_p95_before}ms to {inp.latency_p95_after}ms)")
        should_rollback = True
        set_min_urgency(Urgency.HIGH)

    # Rule 5: Latency 2x+ → medium rollback
    elif latency_ratio >= 2.0:
        factors.append(f"P95 latency doubled (from {inp.latency_p95_before}ms to {inp.latency_p95_after}ms)")
        should_rollback = True
        set_min_urgency(Urgency.MEDIUM)

    # Rule 6: CPU > 90%
    if inp.cpu_usage > 90:
        factors.append(f"CPU usage critically high ({inp.cpu_usage}%)")
        should_rollback = True
        set_min_urgency(Urgency.MEDIUM)

    # Rule 7: CPU > 80% with error increase
    elif inp.cpu_usage > 80 and error_ratio > 1.0:
        factors.append(f"High CPU ({inp.cpu_usage}%) combined with error rate increase")
        should_rollback = True
        set_min_urgency(Urgency.MEDIUM)

    # Rule 8: Critical alerts
    critical_alerts = [a for a in inp.active_alerts if "critical" in a.lower()]
    if critical_alerts:
        factors.append(f"Critical alerts active: {', '.join(critical_alerts)}")
        should_rollback = True
        set_min_urgency(Urgency.CRITICAL)

    # Rule 9: Fatal patterns in logs
    if inp.log_snippet and re.search(r"(panic|fatal|segfault|SIGSEGV)", inp.log_snippet, re.IGNORECASE):
        factors.append("Fatal error pattern detected in logs")
        should_rollback = True
        set_min_urgency(Urgency.CRITICAL)

    # Default: continue
    if not factors:
        factors.append("All metrics within acceptable thresholds")

    # Convert numeric level back to enum
    level_to_urgency = {v: k for k, v in _URGENCY_ORDER.items()}
    urgency = level_to_urgency[urgency_level]

    return RollbackDecisionOutput(
        decision=Decision.ROLLBACK if should_rollback else Decision.CONTINUE,
        confidence=confidence,
        urgency=urgency,
        contributing_factors=factors,
    )
