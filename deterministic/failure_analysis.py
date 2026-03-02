"""
Deterministic failure analysis — regex pattern matching on log content.

Patterns:
- ModuleNotFoundError / ImportError → dependency_error
- SyntaxError / IndentationError → syntax_error
- FAILED / AssertionError / pytest → test_failure
- TimeoutError / deadline exceeded → timeout
- MemoryError / OOM / killed → out_of_memory
- PermissionError / Access denied → permission_error
- ConnectionError / ECONNREFUSED / DNS → network_error
- FileNotFoundError (config) / KeyError (env) → configuration_error
- Docker / container / k8s errors → infrastructure_error
"""

import re
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from schemas.failure_analysis import (
    FailureAnalysisInput,
    FailureAnalysisOutput,
    FailureCategory,
)


# Pattern → (category, root_cause_template, recommended_action, is_flaky)
PATTERNS = [
    # --- Most specific patterns first ---

    (r"ModuleNotFoundError:\s+No module named '(\S+)'",
     FailureCategory.DEPENDENCY_ERROR,
     "Missing Python module: {match}",
     "Install the missing dependency: pip install {match}",
     False),

    (r"ImportError:\s+cannot import name '(\S+)'",
     FailureCategory.DEPENDENCY_ERROR,
     "Cannot import name: {match}",
     "Check dependency versions and update requirements.txt",
     False),

    (r"SyntaxError:\s+(.+)",
     FailureCategory.SYNTAX_ERROR,
     "Python syntax error: {match}",
     "Fix the syntax error in the changed files",
     False),

    (r"IndentationError:\s+(.+)",
     FailureCategory.SYNTAX_ERROR,
     "Indentation error: {match}",
     "Fix indentation in the affected file",
     False),

    (r"(MemoryError|OOMKilled|out of memory|Killed\s+signal 9)",
     FailureCategory.OOM,
     "Process ran out of memory",
     "Increase memory limits or optimize memory usage",
     False),

    (r"(PermissionError|Permission denied|Access denied|EACCES)",
     FailureCategory.PERMISSION_ERROR,
     "Insufficient permissions",
     "Check file/directory permissions and service account roles",
     False),

    (r"(TimeoutError|deadline exceeded|timed out)",
     FailureCategory.TIMEOUT,
     "Operation timed out",
     "Increase timeout or investigate slow operation",
     True),

    (r"(ConnectionError|ECONNREFUSED|ConnectionRefusedError|DNS resolution failed|getaddrinfo)",
     FailureCategory.NETWORK_ERROR,
     "Network connection failed",
     "Check service availability and network configuration",
     True),

    (r"(FileNotFoundError.*config|KeyError.*ENV|environment variable .+ not set)",
     FailureCategory.CONFIGURATION_ERROR,
     "Missing configuration",
     "Add the missing configuration file or environment variable",
     False),

    (r"(CrashLoopBackOff|ImagePullBackOff|ErrImagePull|pod[\s/]\S+\s+failed)",
     FailureCategory.INFRASTRUCTURE_ERROR,
     "Infrastructure/container error",
     "Check container images, resource limits, and cluster state",
     False),

    # --- Generic patterns last ---

    (r"(FAILED|AssertionError|assert .+ ==)",
     FailureCategory.TEST_FAILURE,
     "Test assertion failed",
     "Review and fix the failing test or the code under test",
     False),
]


def analyze_failure(inp: FailureAnalysisInput) -> FailureAnalysisOutput:
    """Analyze a build failure using pattern matching on the log snippet."""
    log = inp.log_snippet

    for pattern, category, cause_template, action, is_flaky in PATTERNS:
        m = re.search(pattern, log, re.IGNORECASE)
        if m:
            match_text = m.group(1) if m.lastindex else m.group(0)
            return FailureAnalysisOutput(
                failure_category=category,
                root_cause=cause_template.format(match=match_text),
                recommended_action=action.format(match=match_text),
                is_flaky=is_flaky,
                confidence=1.0,
            )

    # Fallback: use exit code heuristics
    if inp.exit_code == 137:
        return FailureAnalysisOutput(
            failure_category=FailureCategory.OOM,
            root_cause="Process killed with signal 9 (likely OOM)",
            recommended_action="Increase memory limits",
            is_flaky=False,
            confidence=0.8,
        )

    if inp.exit_code == 1 and inp.pipeline_stage == "test":
        return FailureAnalysisOutput(
            failure_category=FailureCategory.TEST_FAILURE,
            root_cause="Test stage exited with code 1",
            recommended_action="Review test output for assertion failures",
            is_flaky=False,
            confidence=0.6,
        )

    return FailureAnalysisOutput(
        failure_category=FailureCategory.UNKNOWN,
        root_cause=f"Unrecognized failure pattern (exit code {inp.exit_code})",
        recommended_action="Manually inspect the full build log",
        is_flaky=False,
        confidence=0.3,
    )
