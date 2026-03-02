# Comparative Study — Plain-Language Guide

## The --help Fix

The issue: you're typing `--help` by itself as a Windows command. It's actually a flag you pass to the Python script. The correct command is:

```
python exp_runner.py --help
```

You must be inside the `comparative_study` folder first:
```
cd comparative_study
python exp_runner.py --help
```

---

## What Is This Project Doing?

This project compares **two ways** of making the same decisions:

1. **Deterministic (rule-based)** — Traditional code with if/else rules. Same input always gives the same output. Like a calculator.
2. **Agent (AI-based)** — An LLM (like ChatGPT, Gemini, etc.) reads instructions and figures out the answer. May give slightly different answers each time.

The question we're answering: **"Can an AI agent make the same decisions as hard-coded rules?"**

---

## The 3 Skills (What They Do)

### Skill 1: Deployment Planning
**Everyday analogy:** You're moving to a new apartment. What order do you do things? Pack first, then hire movers, then move furniture, then unpack, then set up utilities. Some steps must happen before others, and some are riskier (moving the piano is riskier than moving clothes).

**What it actually does:** When new code is released, it figures out:
- What **steps** to take and in what **order** (update the database first? check other services? run tests?)
- How **risky** the whole thing is (low / medium / high / critical)
- How many **minutes of downtime** to expect
- Whether you need a **maintenance window** (scheduled downtime)

**Key rules:** Database changes always go first. Production is riskier than test environments. More than 3 dependent services = higher risk.

---

### Skill 2: Failure Analysis
**Everyday analogy:** Your car won't start. A mechanic looks at the symptoms — is the battery dead? Is the starter broken? Did you run out of gas? They diagnose what's wrong and tell you how to fix it.

**What it actually does:** When a software build fails, it reads the error log and figures out:
- **What category** of problem it is (missing library? bad code? ran out of memory? network down?)
- **What caused it** (the root cause)
- **How to fix it** (recommended action)
- **Is it flaky?** (will it maybe work if you just try again? Network errors often are, syntax errors never are)

There are **10 categories**: dependency error, syntax error, test failure, timeout, out of memory, permission error, network error, configuration error, infrastructure error, unknown.

---

### Skill 3: Rollback Decision
**Everyday analogy:** You changed the recipe at your restaurant. After serving the new dish for an hour, you check: are customers complaining more? Are wait times longer? Are orders being sent back? If things are worse, you go back to the old recipe. If things are fine, you keep the new one.

**What it actually does:** After deploying new code, it looks at live system health metrics and decides:
- **Rollback or continue?** (undo the deploy, or keep going)
- **How urgent?** (low / medium / high / critical)
- **Why?** (list of contributing factors)

**Key thresholds:** Error rate tripled = critical rollback. Error rate doubled = rollback. CPU above 90% = rollback. "panic" or "fatal" in logs = immediate rollback. Small changes = probably fine, continue.

---

## The 45 Test Cases (15 per Skill)

Each skill has **15 pre-written scenarios** that cover easy cases, hard cases, and tricky edge cases. Think of them as exam questions with known correct answers.

### Deployment Planning — 15 Cases
| Example | Scenario | Expected Answer |
|---------|----------|----------------|
| dp_01 | Simple deploy, no database changes, no dependencies | Low risk, no maintenance window |
| dp_02 | Database change + production + dependency | Critical risk, needs maintenance window |
| dp_07 | Database change + production + 5 dependencies | Critical risk, 13 steps needed |
| dp_12 | Exactly 3 dependencies (boundary test) | Medium risk (rule says >3 not >=3) |
| dp_15 | Dev environment, no migration, no dependencies | Low risk, simplest possible |

### Failure Analysis — 15 Cases
| Example | Scenario | Expected Answer |
|---------|----------|----------------|
| fa_01 | "ModuleNotFoundError: No module named 'pandas'" | Dependency error, not flaky |
| fa_05 | "TimeoutError: API call exceeded 30s deadline" | Timeout, IS flaky (might pass on retry) |
| fa_06 | Container killed for using too much memory | Out of memory, not flaky |
| fa_10 | Docker image failed to download | Infrastructure error, not flaky |
| fa_14 | Vague "Process exited with code 2" — no useful info | Unknown, not flaky |

### Rollback Decision — 15 Cases
| Example | Scenario | Expected Answer |
|---------|----------|----------------|
| rb_01 | Error rate jumped from 0.5% to 2.5% (5x increase) | Rollback, critical urgency |
| rb_02 | All metrics barely changed | Continue, low urgency |
| rb_05 | Critical database alert firing | Rollback, critical urgency |
| rb_12 | Errors went from 0% to 0.5% (was perfect, now not) | Rollback, critical urgency |
| rb_15 | Everything actually got better after deploy | Continue, low urgency |

---

## What Gets Measured When You Run an Experiment

When you run `python exp_runner.py --vendor gemini --runs 3`, the system asks the AI each test question 3 times and measures:

| Metric | What It Means |
|--------|---------------|
| **Decision Match** | Did the AI pick the same main answer as the rules? (e.g., "rollback" vs "continue") — **the most important metric** |
| **Correctness** | Did the AI get *all* the details right? (main answer + secondary fields) — 0% to 100% |
| **JSON Parse Rate** | Did the AI respond in proper structured format, or did it ramble? — 0% to 100% |
| **Consistency** | If you ask the same question 3 times, does it give the same answer every time? — 1.0 = always same, 0.2 = different every time |
| **Latency** | How long the AI took to respond (in milliseconds). Rules take <1ms. AI takes hundreds to thousands of ms. |
| **Tokens** | How many "words" the AI used (cost measurement — more tokens = more expensive) |

---

## How to Run It (Correct Commands)

First, always `cd` into the right folder:
```
cd comparative_study
```

Then:
```
python exp_runner.py --help                                          # See all options
python exp_runner.py --vendor gemini --runs 3                        # Test with Google Gemini, 3 tries each
python exp_runner.py --vendor gemini --runs 3 --skills rollback_decision  # Test only rollback skill
python exp_runner.py --vendor nvidia --model deepseek-ai/deepseek-v3.1 --runs 3  # NVIDIA with specific model
python exp_runner.py --vendor ollama --runs 5                        # Local Ollama
python exp_runner.py --vendor claude --runs 3                        # Anthropic Claude (paid)
python exp_runner.py --vendor gemini --sweep                         # Test at 5 different temperature settings
```

---

## Environment Variables

Set these before running (or add to a `.env` file):

| Vendor | Environment Variable | Required? |
|--------|---------------------|-----------|
| Ollama | None (runs locally) | No |
| Claude | `ANTHROPIC_API_KEY` | Yes |
| NVIDIA | `NVIDIA_API_KEY` | Yes |
| Gemini | `GOOGLE_GEMINI_API_KEY` | Yes |

---

## Project Structure

```
comparative_study/
├── exp_runner.py               # Main experiment runner
├── validate_fixtures.py        # Validates all 45 fixtures against deterministic implementations
├── EXPERIMENTS.md              # Auto-generated lab notebook
├── README.md                   # This file
│
├── agents/                     # LLM-based agent implementations
│   ├── base_agent.py           # Shared utilities (JSON parsing, skill loading, token tracking)
│   ├── vendor_factory.py       # Unified LLM provider interface (ollama, claude, nvidia, gemini)
│   ├── deployment_planning/    # Agent for deployment planning skill
│   ├── failure_analysis/       # Agent for failure analysis skill
│   └── rollback_decision/      # Agent for rollback decision skill
│
├── deterministic/              # Rule-based baseline implementations
│   ├── deployment_planning.py  # If/else rules for deployment planning
│   ├── failure_analysis.py     # Regex pattern matching for failure analysis
│   └── rollback_decision.py    # Threshold-based rules for rollback decisions
│
├── schemas/                    # Pydantic models for inputs/outputs
│   ├── deployment_planning.py
│   ├── failure_analysis.py
│   └── rollback_decision.py
│
├── skills/                     # SKILL.md system prompts (rules the agent reads)
│   ├── deployment_planning/
│   ├── failure_analysis/
│   └── rollback_decision/
│
├── fixtures/                   # 45 test cases (15 per skill)
│   ├── deployment_planning_cases.json
│   ├── failure_analysis_cases.json
│   └── rollback_decision_cases.json
│
└── results/                    # Experiment output JSON files
```
