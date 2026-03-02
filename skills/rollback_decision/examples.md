# Few-Shot Examples

## Example 1: Error rate 5x increase — critical rollback

**Input:**
```json
{
  "error_rate_before": 0.5,
  "error_rate_after": 2.5,
  "latency_p95_before": 200,
  "latency_p95_after": 250,
  "cpu_usage": 65,
  "active_alerts": [],
  "log_snippet": "500 Internal Server Error on /api/checkout"
}
```

**Reasoning:** error_ratio = 2.5 / 0.5 = 5.0, which is >= 3.0 → Rule 1 fires → rollback, urgency = critical.

**Output:**
```json
{
  "decision": "rollback",
  "confidence": 1.0,
  "urgency": "critical",
  "contributing_factors": ["Error rate increased 5.0x (from 0.5% to 2.5%)"]
}
```

## Example 2: All metrics healthy — continue

**Input:**
```json
{
  "error_rate_before": 0.1,
  "error_rate_after": 0.12,
  "latency_p95_before": 150,
  "latency_p95_after": 155,
  "cpu_usage": 45,
  "active_alerts": [],
  "log_snippet": "Service started successfully"
}
```

**Reasoning:** error_ratio = 1.2 (< 2.0), latency_ratio = 1.03 (< 2.0), cpu = 45 (<= 80), no alerts, no fatal log patterns. No rules fire → continue, urgency = low.

**Output:**
```json
{
  "decision": "continue",
  "confidence": 1.0,
  "urgency": "low",
  "contributing_factors": ["All metrics within acceptable thresholds"]
}
```
