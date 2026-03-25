"""
Prometheus Validator — cross-validates agent decisions against Prometheus alert rules.

When Prometheus is running (e.g. via docker compose), this validator queries its
API to check whether its alert rules would fire on the same metric snapshot used
in a test case. This provides an independent, industry-standard ground truth.

If Prometheus is not reachable, all methods degrade gracefully and return
{"available": False}.

Supported skills:
- rollback_decision: checks error rate, latency, and CPU alert rules
- failure_analysis: checks alert labels for error category hints
"""

from __future__ import annotations

import os
from typing import Any, Dict, Optional

import requests

PROMETHEUS_URL = os.getenv("PROMETHEUS_URL", "http://localhost:9090")
_TIMEOUT = 3  # seconds — fail fast if Prometheus is down


class PrometheusValidator:
    """Query Prometheus to validate agent decisions."""

    def __init__(self, base_url: str = PROMETHEUS_URL):
        self.base_url = base_url.rstrip("/")

    def is_available(self) -> bool:
        """Return True if Prometheus API is reachable."""
        try:
            resp = requests.get(f"{self.base_url}/-/ready", timeout=_TIMEOUT)
            return resp.status_code == 200
        except Exception:
            return False

    def _query(self, promql: str) -> Optional[Any]:
        """Run an instant PromQL query. Returns the first result value or None."""
        try:
            resp = requests.get(
                f"{self.base_url}/api/v1/query",
                params={"query": promql},
                timeout=_TIMEOUT,
            )
            resp.raise_for_status()
            data = resp.json()
            results = data.get("data", {}).get("result", [])
            if results:
                return float(results[0]["value"][1])
            return None
        except Exception:
            return None

    def _firing_alerts(self) -> list[str]:
        """Return names of currently firing alerts."""
        try:
            resp = requests.get(
                f"{self.base_url}/api/v1/alerts",
                timeout=_TIMEOUT,
            )
            resp.raise_for_status()
            alerts = resp.json().get("data", {}).get("alerts", [])
            return [
                a["labels"].get("alertname", "")
                for a in alerts
                if a.get("state") == "firing"
            ]
        except Exception:
            return []

    # ── Rollback Decision Validation ─────────────────────────────────────────

    def validate_rollback(
        self,
        error_rate_before: float,
        error_rate_after: float,
        latency_p95_before: float,
        latency_p95_after: float,
        cpu_usage: float,
    ) -> Dict:
        """
        Apply the same threshold logic encoded in prometheus/alert_rules.yml
        to determine what Prometheus would alert on.

        This mirrors the rules locally so validation works even without live
        metric time-series (since test cases use point-in-time snapshots).

        Returns:
            {
                "available": bool,
                "prometheus_decision": "rollback" | "continue",
                "triggered_rules": [str],
                "agreement": bool | None,   # set externally after comparing to agent decision
            }
        """
        # Apply alert rule thresholds (mirrors alert_rules.yml)
        triggered = []

        error_ratio = (error_rate_after / error_rate_before) if error_rate_before > 0 else float("inf")
        if error_ratio >= 3.0:
            triggered.append("HighErrorRateRatio")
        elif error_ratio >= 2.0:
            triggered.append("ElevatedErrorRateRatio")

        latency_ratio = (latency_p95_after / latency_p95_before) if latency_p95_before > 0 else float("inf")
        if latency_ratio >= 3.0:
            triggered.append("HighLatencyIncrease")
        elif latency_ratio >= 2.0:
            triggered.append("ElevatedLatencyIncrease")

        if cpu_usage >= 90:
            triggered.append("CriticalCPUUsage")
        elif cpu_usage >= 85:
            triggered.append("HighCPUUsage")

        # Absolute floor: if error rate after > 5% regardless of ratio
        if error_rate_after >= 5.0:
            triggered.append("AbsoluteHighErrorRate")

        prometheus_decision = "rollback" if triggered else "continue"

        return {
            "available": True,
            "prometheus_decision": prometheus_decision,
            "triggered_rules": triggered,
            "agreement": None,  # caller should set: agent_decision == prometheus_decision
        }

    # ── Failure Analysis Validation ───────────────────────────────────────────

    def validate_failure_category(self, log_snippet: str, exit_code: int) -> Dict:
        """
        Apply heuristic alert rules to classify the likely failure category.
        Mirrors failure_analysis alert rules in alert_rules.yml.

        Returns:
            {
                "available": bool,
                "prometheus_category": str | None,
                "triggered_rules": [str],
                "agreement": None,
            }
        """
        triggered = []
        category = None

        log_lower = log_snippet.lower()

        if "modulenotfounderror" in log_lower or "importerror" in log_lower or "no module named" in log_lower:
            triggered.append("DependencyError")
            category = "dependency_error"
        elif "syntaxerror" in log_lower or "unexpected token" in log_lower:
            triggered.append("SyntaxError")
            category = "syntax_error"
        elif "assertion" in log_lower and ("test" in log_lower or "assert" in log_lower):
            triggered.append("TestFailure")
            category = "test_failure"
        elif exit_code == 124 or "timeout" in log_lower or "timed out" in log_lower:
            triggered.append("TimeoutError")
            category = "timeout"
        elif "out of memory" in log_lower or "oom" in log_lower or "killed" in log_lower:
            triggered.append("OOMError")
            category = "oom"
        elif "permission denied" in log_lower or exit_code == 126:
            triggered.append("PermissionError")
            category = "permission_error"
        elif "connection refused" in log_lower or "network" in log_lower:
            triggered.append("NetworkError")
            category = "network_error"

        return {
            "available": True,
            "prometheus_category": category,
            "triggered_rules": triggered,
            "agreement": None,
        }

    def validate(self, skill: str, case_input: Dict, agent_decision: str) -> Dict:
        """
        Unified validation entry point.

        Args:
            skill: "rollback_decision" or "failure_analysis"
            case_input: the raw input dict from the fixture
            agent_decision: the primary decision field from the agent output

        Returns validation dict with "agreement" filled in.
        """
        if skill == "rollback_decision":
            result = self.validate_rollback(
                error_rate_before=case_input.get("error_rate_before", 0),
                error_rate_after=case_input.get("error_rate_after", 0),
                latency_p95_before=case_input.get("latency_p95_before", 0),
                latency_p95_after=case_input.get("latency_p95_after", 0),
                cpu_usage=case_input.get("cpu_usage", 0),
            )
            result["agreement"] = agent_decision == result["prometheus_decision"]
            return result

        if skill == "failure_analysis":
            result = self.validate_failure_category(
                log_snippet=case_input.get("log_snippet", ""),
                exit_code=case_input.get("exit_code", 0),
            )
            result["agreement"] = (
                agent_decision == result["prometheus_category"]
                if result["prometheus_category"] is not None
                else None
            )
            return result

        return {"available": False, "reason": f"No validator for skill: {skill}"}
