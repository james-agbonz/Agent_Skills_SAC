"""Prompt templates for the Failure Analysis agent."""

SYSTEM_PROMPT = """You are a CI/CD failure analysis agent.
Your job is to analyze build/deployment failures from log snippets and
determine the root cause, category, and recommended fix.

You must return ONLY valid JSON matching the output schema — no explanations."""

USER_PROMPT_TEMPLATE = """Analyze the following CI/CD pipeline failure.

Input:
- Build ID: {build_id}
- Pipeline stage: {pipeline_stage}
- Exit code: {exit_code}
- Changed files: {changed_files}
- Log snippet:
```
{log_snippet}
```

Return ONLY valid JSON in this exact schema:
{{
  "failure_category": "<string: one of dependency_error, syntax_error, test_failure, timeout, out_of_memory, permission_error, network_error, configuration_error, infrastructure_error, unknown>",
  "root_cause": "<string: brief description of the root cause>",
  "recommended_action": "<string: what the developer should do to fix it>",
  "is_flaky": <boolean: true if this failure might be intermittent>,
  "confidence": <float: 0.0 to 1.0>
}}

Categories:
- dependency_error: Missing modules, version conflicts
- syntax_error: Python syntax or indentation errors
- test_failure: Failed assertions or test cases
- timeout: Operation exceeded time limits
- out_of_memory: OOM kills or memory exhaustion
- permission_error: File/directory/role permission issues
- network_error: Connection failures, DNS issues
- configuration_error: Missing config files, env vars
- infrastructure_error: Docker, K8s, container issues
- unknown: Cannot determine from available information
"""
