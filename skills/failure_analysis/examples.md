# Few-Shot Examples

## Example 1: Missing Python module (dependency_error, not flaky)

**Input:**
```json
{
  "build_id": "build-1001",
  "pipeline_stage": "build",
  "log_snippet": "Traceback (most recent call last):\n  File \"app.py\", line 3, in <module>\n    import pandas\nModuleNotFoundError: No module named 'pandas'",
  "exit_code": 1,
  "changed_files": ["app.py", "requirements.txt"]
}
```

**Output:**
```json
{
  "failure_category": "dependency_error",
  "root_cause": "Missing Python module: pandas",
  "recommended_action": "Install the missing dependency: pip install pandas",
  "is_flaky": false,
  "confidence": 1.0
}
```

## Example 2: Timeout in test suite (timeout, IS flaky)

**Input:**
```json
{
  "build_id": "build-1005",
  "pipeline_stage": "test",
  "log_snippet": "tests/test_integration.py::test_api_response FAILED\nTimeoutError: API call exceeded 30s deadline\nFailed: deadline exceeded after 30.01s",
  "exit_code": 1,
  "changed_files": ["src/api.py"]
}
```

**Output:**
```json
{
  "failure_category": "timeout",
  "root_cause": "Operation timed out",
  "recommended_action": "Increase timeout or investigate slow operation",
  "is_flaky": true,
  "confidence": 1.0
}
```
