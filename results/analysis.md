# Comparative Study Analysis Report
Generated from 2 vendor(s), 20 model-skill combinations.

## 1. Model Ranking (Composite Score)

**Weights**: α=0.7 (correctness) β=0.1 (latency) γ=0.1 (cost) δ=0.1 (CO2)

### 1a. Few-Shot Rankings

| Rank | Vendor/Model | Correctness | Decision Match | Latency (ms) | Cost (USD/call) | CO2 (ng/call) | Composite |
|------|-------------|-------------|----------------|------------|-----------------|---------------|----------|
| 1 | nvidia/qwen/qwen3-235b-a22b | 100.0% | 100.0% | 4,492 | $0.002065 | 204.33 | 0.663 |
| 2 | nvidia/openai/gpt-oss-120b | 100.0% | 100.0% | 3,694 | $0.002651 | 176.67 | 0.661 |
| 3 | zen/gpt-5-codex | 99.3% | 99.3% | 5,432 | $0.005764 | 252.67 | 0.572 |
| 4 | zen/gpt-5-nano | 100.0% | 100.0% | 10,427 | $0.008351 | 436.67 | 0.545 |
| 5 | nvidia/mistralai/devstral-2-123b-instruct-2512 | 97.4% | 97.0% | 2,596 | $0.002268 | 138.67 | 0.538 |
| 6 | zen/big-pickle | 98.2% | 96.3% | 11,717 | $0.000000 | 502.33 | 0.532 |
| 7 | zen/claude-sonnet-4-5 | 98.2% | 98.5% | 3,195 | $0.006466 | 159.67 | 0.523 |
| 8 | nvidia/google/gemma-2-27b-it | 95.5% | 95.6% | 4,004 | $0.000393 | 198.33 | 0.450 |
| 9 | nvidia/deepseek-ai/deepseek-v3.2 | 91.1% | 91.1% | 15,117 | $0.000303 | 696.33 | 0.129 |
| 10 | nvidia/nvidia/llama-3.3-nemotron-super-49b-v1 | 90.0% | 91.1% | 7,676 | $0.000365 | 321.33 | 0.038 |
| 11 | nvidia/mistralai/mistral-small-24b-instruct | 86.7% | 86.7% | 5,027 | $0.000532 | 223.33 | -0.022 |

### 1b. Zero-Shot Rankings

| Rank | Vendor/Model | Correctness | Decision Match | Latency (ms) | Cost (USD/call) | CO2 (ng/call) | Composite |
|------|-------------|-------------|----------------|------------|-----------------|---------------|----------|
| 1 | nvidia/openai/gpt-oss-120b | 100.0% | 100.0% | 4,469 | $0.001613 | 207.00 | 0.660 |
| 2 | nvidia/qwen/qwen3-235b-a22b | 100.0% | 100.0% | 8,344 | $0.001560 | 362.67 | 0.629 |
| 3 | zen/big-pickle | 98.2% | 97.0% | 11,488 | $0.000000 | 482.00 | 0.527 |
| 4 | zen/gpt-5-nano | 100.0% | 100.0% | 11,198 | $0.008676 | 475.00 | 0.523 |
| 5 | nvidia/mistralai/devstral-2-123b-instruct-2512 | 95.5% | 95.6% | 3,385 | $0.001540 | 163.67 | 0.440 |
| 6 | nvidia/nvidia/llama-3.3-nemotron-super-49b-v1 | 88.9% | 91.1% | 2,442 | $0.000266 | 127.00 | 0.062 |
| 7 | nvidia/mistralai/mistral-small-24b-instruct | 87.8% | 86.7% | 5,240 | $0.000359 | 233.67 | 0.031 |
| 8 | nvidia/google/gemma-2-27b-it | 88.9% | 88.9% | 4,600 | $0.000264 | 208.67 | -0.003 |
| 9 | nvidia/deepseek-ai/deepseek-v3.2 | 86.7% | 86.7% | 14,846 | $0.000237 | 595.67 | -0.104 |

## 2. Best Model per Metric

- **Best correctness**: nvidia/qwen/qwen3-235b-a22b
- **Best decision match**: nvidia/qwen/qwen3-235b-a22b
- **Lowest latency**: nvidia/mistralai/devstral-2-123b-instruct-2512
- **Lowest CO2/call**: nvidia/mistralai/devstral-2-123b-instruct-2512
- **Lowest cost/call**: zen/big-pickle

## 3. Temperature Sensitivity

Correctness std dev across temperatures (lower = more stable):

| Vendor/Model | Temperatures | Correctness Std | Range |
|-------------|-------------|-----------------|-------|
| nvidia/qwen/qwen3-235b-a22b | [0.0, 0.3, 0.5, 0.7, 1.0] | 0.0000 | 0.0000 |
| nvidia/openai/gpt-oss-120b | [0.0, 0.3, 0.5, 0.7, 1.0] | 0.0000 | 0.0000 |
| zen/gpt-5-codex | [0.0, 0.3, 0.5, 0.7, 1.0] | 0.0033 | 0.0073 |
| zen/gpt-5-nano | [0.0, 0.3, 0.5, 0.7, 1.0] | 0.0049 | 0.0110 |
| nvidia/google/gemma-2-27b-it | [0.0, 0.3, 0.5, 0.7, 1.0] | 0.0092 | 0.0220 |
| zen/claude-sonnet-4-5 | [0.0, 0.3, 0.5, 0.7, 1.0] | 0.0095 | 0.0223 |
| nvidia/deepseek-ai/deepseek-v3.2 | [0.0, 0.3, 0.5, 0.7, 1.0] | 0.0097 | 0.0260 |
| nvidia/mistralai/devstral-2-123b-instruct-2512 | [0.0, 0.3, 0.5, 0.7, 1.0] | 0.0145 | 0.0370 |
| nvidia/mistralai/mistral-small-24b-instruct | [0.0, 0.3, 0.5, 0.7, 1.0] | 0.0309 | 0.0780 |
| nvidia/nvidia/llama-3.3-nemotron-super-49b-v1 | [0.0, 0.3, 0.5, 0.7, 1.0] | 0.0309 | 0.0630 |
| zen/big-pickle | [0.0, 0.3, 0.5, 0.7, 1.0] | 0.5332 | 0.9927 |

## 4. Case Difficulty Ranking

Cases ranked by avg correctness across all models (lowest = hardest):

| Skill | Case | Avg Correctness | Models Tested |
|-------|------|----------------|---------------|
| rollback_decision | Latency exactly 2x (boundary) | 68.5% | 55 |
| rollback_decision | Error rate exactly 2x (boundary) | 71.2% | 55 |
| rollback_decision | Error rate > 5% absolute | 74.5% | 55 |
| deployment_planning | Deploy with 4 dependent services | 77.0% | 55 |
| rollback_decision | Zero baseline error rate, small increase | 77.9% | 55 |
| rollback_decision | CPU 85% with slight error increase | 84.8% | 55 |
| deployment_planning | Deploy with 3 dependencies (boundary case) | 90.3% | 55 |
| rollback_decision | Error rate 5x increase â€” critical rollback | 90.9% | 55 |
| deployment_planning | Production deploy with 2 dependencies, no migration | 91.8% | 55 |
| deployment_planning | Frontend deploy with no backend dependencies | 93.6% | 55 |
| rollback_decision | CPU at 95% | 93.6% | 55 |
| rollback_decision | Multiple critical alerts with moderate metrics | 94.5% | 55 |
| rollback_decision | Improved metrics after deploy â€” continue | 94.5% | 55 |
| deployment_planning | Migration only, no code changes, staging | 94.8% | 55 |
| deployment_planning | Hotfix to production with migration | 95.5% | 55 |

## 5. Per-Field Failure Analysis

Output fields ranked by failure rate across all models:

| Field | Avg Score | Fail Rate | Observations |
|-------|-----------|-----------|---------------|
| urgency | 85.6% | 14.4% | 1434 |
| decision | 90.9% | 9.1% | 1434 |
| overall_risk | 94.5% | 5.5% | 1443 |
| requires_maintenance_window | 100.0% | 0.0% | 1443 |
| is_flaky | 100.0% | 0.0% | 1440 |
| failure_category | 100.0% | 0.0% | 1440 |

## 6. Reward Weight Sensitivity

How does model ranking change under different operator priorities? (Top 3 per scenario)

- **Accuracy-first (α=0.8, β=0.1, γ=0.05, δ=0.05)**: nvidia/openai/gpt-oss-120b > nvidia/qwen/qwen3-235b-a22b > nvidia/openai/gpt-oss-120b
- **Speed-first   (α=0.2, β=0.6, γ=0.1, δ=0.1)**: nvidia/openai/gpt-oss-120b > nvidia/qwen/qwen3-235b-a22b > nvidia/openai/gpt-oss-120b
- **Cost-first    (α=0.2, β=0.1, γ=0.6, δ=0.1)**: zen/big-pickle > zen/big-pickle > nvidia/google/gemma-2-27b-it
- **Green-first   (α=0.2, β=0.1, γ=0.1, δ=0.6)**: nvidia/mistralai/devstral-2-123b-instruct-2512 > nvidia/openai/gpt-oss-120b > nvidia/qwen/qwen3-235b-a22b
- **Balanced      (α=0.5, β=0.2, γ=0.15, δ=0.15)**: nvidia/openai/gpt-oss-120b > nvidia/qwen/qwen3-235b-a22b > nvidia/openai/gpt-oss-120b

## 7. Few-Shot vs Zero-Shot Delta

How much does each model benefit from few-shot examples? Delta = few-shot correctness − zero-shot correctness.
Positive = model benefits from examples; near-zero = self-sufficient; negative = examples may hurt.

| Model | FS Correct | ZS Correct | Delta | FS Reward | ZS Reward | Reward Δ |
|-------|-----------|-----------|-------|-----------|-----------|----------|
| nvidia/google/gemma-2-27b-it | 95.5% | 88.9% | +6.6% | 0.450 | -0.003 | +0.453 |
| nvidia/deepseek-ai/deepseek-v3.2 | 91.1% | 86.7% | +4.5% | 0.129 | -0.104 | +0.233 |
| nvidia/mistralai/devstral-2-123b-instruct-2512 | 97.4% | 95.5% | +1.9% | 0.538 | 0.440 | +0.098 |
| nvidia/nvidia/llama-3.3-nemotron-super-49b-v1 | 90.0% | 88.9% | +1.1% | 0.038 | 0.062 | -0.024 |
| nvidia/openai/gpt-oss-120b | 100.0% | 100.0% | +0.0% | 0.661 | 0.660 | +0.001 |
| zen/big-pickle | 98.2% | 98.2% | +0.0% | 0.532 | 0.527 | +0.006 |
| nvidia/qwen/qwen3-235b-a22b | 100.0% | 100.0% | +0.0% | 0.663 | 0.629 | +0.035 |
| zen/gpt-5-nano | 100.0% | 100.0% | +0.0% | 0.545 | 0.523 | +0.022 |
| nvidia/mistralai/mistral-small-24b-instruct | 86.7% | 87.8% | -1.1% | -0.022 | 0.031 | -0.053 |
| zen/claude-sonnet-4-5 | 98.2% | N/A | N/A | 0.523 | N/A | N/A |
| zen/gpt-5-codex | 99.3% | N/A | N/A | 0.572 | N/A | N/A |

### Few-Shot Benefit Analysis

Models ranked by correctness gain from few-shot examples (highest delta first):

1. **nvidia/google/gemma-2-27b-it** — Δ=+6.6% (gains from examples)
2. **nvidia/deepseek-ai/deepseek-v3.2** — Δ=+4.5% (gains from examples)
3. **nvidia/mistralai/devstral-2-123b-instruct-2512** — Δ=+1.9% (gains from examples)
4. **nvidia/nvidia/llama-3.3-nemotron-super-49b-v1** — Δ=+1.1% (gains from examples)
5. **nvidia/openai/gpt-oss-120b** — Δ=+0.0% (is self-sufficient from examples)
6. **zen/big-pickle** — Δ=+0.0% (is self-sufficient from examples)
7. **nvidia/qwen/qwen3-235b-a22b** — Δ=+0.0% (is self-sufficient from examples)
8. **zen/gpt-5-nano** — Δ=+0.0% (is self-sufficient from examples)
9. **nvidia/mistralai/mistral-small-24b-instruct** — Δ=-1.1% (loses from examples)

