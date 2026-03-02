"""Prompt templates for the Rollback Decision agent."""

SYSTEM_PROMPT = """You are a deployment rollback decision agent.
Your job is to analyze post-deployment metrics and decide whether to rollback
or continue with the current deployment.

You must return ONLY valid JSON matching the output schema — no explanations."""

USER_PROMPT_TEMPLATE = """Analyze the following post-deployment metrics and decide whether to rollback.

Input metrics:
- Error rate before deployment: {error_rate_before}%
- Error rate after deployment: {error_rate_after}%
- P95 latency before: {latency_p95_before}ms
- P95 latency after: {latency_p95_after}ms
- Current CPU usage: {cpu_usage}%
- Active alerts: {active_alerts}
- Log snippet:
```
{log_snippet}
```

Return ONLY valid JSON in this exact schema:
{{
  "decision": "<string: 'rollback' or 'continue'>",
  "confidence": <float: 0.0 to 1.0>,
  "urgency": "<string: low, medium, high, or critical>",
  "contributing_factors": ["<string: reason 1>", "<string: reason 2>", ...]
}}

Consider these signals holistically:
- A 3x+ error rate increase is critical
- A 2x+ error rate increase is concerning
- Error rates above 5% absolute are dangerous
- Latency increases of 2x+ suggest resource issues
- CPU > 90% indicates resource saturation
- Critical alerts demand immediate action
- Log patterns like "panic", "fatal", "segfault" indicate severe issues
- Minor metric changes after deployment may be normal
"""
