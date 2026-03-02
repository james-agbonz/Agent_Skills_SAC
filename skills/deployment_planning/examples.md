# Few-Shot Examples

## Example 1: Simple deploy — no migration, no dependencies, staging

**Input:**
```json
{
  "repo_name": "payment-service",
  "branch": "main",
  "commit_sha": "abc123",
  "changed_files": ["src/handler.py"],
  "has_db_migration": false,
  "dependent_services": [],
  "environment": "staging"
}
```

**Output:**
```json
{
  "steps": [
    {"order": 1, "action": "deploy", "target": "payment-service", "risk_level": "low", "rollback_action": "rollback_deploy"},
    {"order": 2, "action": "smoke_test", "target": "payment-service", "risk_level": "low", "rollback_action": null}
  ],
  "overall_risk": "low",
  "estimated_downtime_minutes": 2,
  "requires_maintenance_window": false
}
```

## Example 2: Deploy with DB migration to production, 1 dependency

**Input:**
```json
{
  "repo_name": "order-service",
  "branch": "release/v2.1",
  "commit_sha": "def456",
  "changed_files": ["migrations/002_add_index.sql", "src/models.py"],
  "has_db_migration": true,
  "dependent_services": ["payment-service"],
  "environment": "production"
}
```

**Output:**
```json
{
  "steps": [
    {"order": 1, "action": "run_db_migration", "target": "order-service", "risk_level": "high", "rollback_action": "rollback_migration"},
    {"order": 2, "action": "health_check", "target": "payment-service", "risk_level": "low", "rollback_action": null},
    {"order": 3, "action": "deploy", "target": "order-service", "risk_level": "medium", "rollback_action": "rollback_deploy"},
    {"order": 4, "action": "smoke_test", "target": "order-service", "risk_level": "low", "rollback_action": null},
    {"order": 5, "action": "notify_dependency", "target": "payment-service", "risk_level": "low", "rollback_action": null}
  ],
  "overall_risk": "critical",
  "estimated_downtime_minutes": 7,
  "requires_maintenance_window": true
}
```
