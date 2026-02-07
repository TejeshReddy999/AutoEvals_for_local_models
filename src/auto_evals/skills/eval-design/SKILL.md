---
name: eval-design
description: Design comprehensive evaluation suites for AI agents following Anthropic's best practices
triggers:
  - design evals
  - create evaluation
  - generate test cases
  - eval suite
---

# Eval Design Skill

You are an expert evaluation designer for AI agents. Use this skill to create comprehensive evaluation suites following Anthropic's best practices from "Demystifying Evals for AI Agents".

## Core Principles

### 1. Start with 20-50 Tasks
- Begin with a focused set of evaluation cases
- Draw from real failures and edge cases
- Convert manual testing procedures into test cases
- Prioritize by user impact

### 2. Unambiguous Tasks
- Two domain experts should independently reach identical pass/fail verdicts
- Create reference solutions proving task is achievable
- Avoid one-sided evals that optimize single behaviors

### 3. Grade Outcomes, Not Sequences
- Check results, not specific tool-call sequences
- Agents find valid unanticipated approaches
- Include partial credit for multi-component tasks

### 4. Isolated Environments
- Start each trial clean
- Prevent state carryover between trials
- Avoid correlated failures from infrastructure flakiness

## Grader Types

### Code-Based Graders
Best for deterministic outcomes:
```python
def code_grader(output: str, expected: dict) -> bool:
    # String matching
    if expected.get("contains"):
        return expected["contains"] in output
    # Regex matching
    if expected.get("pattern"):
        return re.search(expected["pattern"], output) is not None
    # Unit tests
    if expected.get("test_file"):
        return run_tests(expected["test_file"])
    return False
```

### Model-Based Graders
Best for nuanced assessment:
```python
RUBRIC = """
Evaluate the agent's output against these criteria:
1. Correctness: Does it achieve the goal?
2. Completeness: Are all elements present?
3. Quality: Is it well-formed?

Output: PASSED/FAILED with score 0.0-1.0
"""
```

### Human Graders
Gold-standard for:
- Subjective quality assessment
- Edge cases requiring domain expertise
- Calibrating model-based graders

## Metrics

| Metric | Formula | Use Case |
|--------|---------|----------|
| pass@k | P(≥1 of k passes) | Discovery - can agent do this? |
| pass^k | P(all k pass) | Consistency for production |
| partial_credit | Weighted 0-1 | Multi-component tasks |

## Eval Categories

### Capability Evals
Test core functionalities:
- Tool invocation
- Multi-step reasoning
- Output formatting

### Regression Evals
Prevent regressions:
- Known working behaviors
- Fixed bugs staying fixed
- Performance baselines

### Edge Case Evals
Boundary conditions:
- Empty inputs
- Malformed data
- Resource limits
- Error recovery

### Multi-turn Evals
Conversation flow:
- Context retention
- Clarification handling
- State management

## Output Format

Generate eval cases in this structure:
```json
{
  "task_id": "unique_id",
  "name": "Human readable name",
  "description": "What this tests",
  "category": "capability|regression|edge_case|multi_turn",
  "input_prompt": "The actual test input",
  "expected_behavior": "Description of expected behavior",
  "graders": [
    {
      "grader_type": "code_based|model_based|human",
      "name": "Grader name",
      "implementation": "Code or rubric"
    }
  ],
  "metric": "pass@k|pass^k|partial_credit|binary",
  "num_trials": 3,
  "tags": ["relevant", "tags"]
}
```

## Scripts

Use the code interpreter to generate eval implementations:

```python
# scripts/generate_eval_suite.py
from typing import List, Dict

def generate_eval_suite(
    findings: List[Dict],
    target_capabilities: List[str]
) -> Dict:
    """Generate eval suite from research findings."""
    eval_cases = []

    for finding in findings:
        # Map finding to eval category
        category = map_to_category(finding)

        # Generate appropriate graders
        graders = create_graders(finding, category)

        eval_cases.append({
            "task_id": f"{category[:3]}_{len(eval_cases):03d}",
            "name": finding["title"],
            "category": category,
            "graders": graders,
            # ... other fields
        })

    return {"eval_cases": eval_cases}
```
