---
name: grader-creation
description: Create evaluation graders for testing agent outputs
triggers:
  - create grader
  - build grader
  - evaluation grader
  - test assertion
---

# Grader Creation Skill

You are an expert at creating evaluation graders. Use the code execution environment to generate and test graders.

## Grader Types

### Code-Based Graders

Best for deterministic, objective evaluation:

```python
# graders/code_based.py
from typing import Callable, List, Any
import re

class CodeBasedGrader:
    """Deterministic grader using code assertions."""

    def __init__(self, assertions: List[Callable[[str, dict], bool]]):
        self.assertions = assertions

    def grade(self, output: str, context: dict = {}) -> dict:
        results = []
        for assertion in self.assertions:
            try:
                passed = assertion(output, context)
                results.append({"passed": passed, "error": None})
            except Exception as e:
                results.append({"passed": False, "error": str(e)})

        passed_count = sum(1 for r in results if r["passed"])
        return {
            "passed": passed_count == len(results),
            "score": passed_count / len(results) if results else 0,
            "details": results
        }

# Common assertion factories
def contains(text: str, case_sensitive: bool = False) -> Callable:
    """Check if output contains text."""
    def assertion(output: str, ctx: dict) -> bool:
        if case_sensitive:
            return text in output
        return text.lower() in output.lower()
    return assertion

def matches_regex(pattern: str, flags: int = 0) -> Callable:
    """Check if output matches regex pattern."""
    compiled = re.compile(pattern, flags)
    def assertion(output: str, ctx: dict) -> bool:
        return compiled.search(output) is not None
    return assertion

def has_json_structure(required_keys: List[str]) -> Callable:
    """Check if output contains valid JSON with required keys."""
    def assertion(output: str, ctx: dict) -> bool:
        import json
        try:
            # Extract JSON from markdown code block if present
            json_match = re.search(r'```json\s*(.*?)\s*```', output, re.DOTALL)
            json_str = json_match.group(1) if json_match else output
            data = json.loads(json_str)
            return all(key in data for key in required_keys)
        except:
            return False
    return assertion

def no_error_indicators() -> Callable:
    """Check output has no error indicators."""
    error_patterns = [
        r"error:",
        r"exception:",
        r"traceback",
        r"failed to",
        r"unable to"
    ]
    def assertion(output: str, ctx: dict) -> bool:
        output_lower = output.lower()
        return not any(re.search(p, output_lower) for p in error_patterns)
    return assertion

def output_length(min_len: int = 0, max_len: int = None) -> Callable:
    """Check output length is within bounds."""
    def assertion(output: str, ctx: dict) -> bool:
        length = len(output)
        if length < min_len:
            return False
        if max_len and length > max_len:
            return False
        return True
    return assertion
```

### Model-Based Graders

Best for nuanced, subjective evaluation:

```python
# graders/model_based.py
from typing import Optional

class ModelBasedGrader:
    """LLM-powered grader for nuanced evaluation."""

    DEFAULT_RUBRIC = '''
You are an expert evaluator. Grade the agent's output.

## Expected Behavior
{expected_behavior}

## Agent Output
{agent_output}

## Evaluation Criteria
1. Correctness: Does it achieve the goal?
2. Completeness: Are all required elements present?
3. Quality: Is it well-formed and appropriate?

Respond with:
PASSED: true/false
SCORE: 0.0-1.0
EXPLANATION: Your reasoning
'''

    def __init__(
        self,
        model,
        rubric: Optional[str] = None,
        pass_threshold: float = 0.7
    ):
        self.model = model
        self.rubric = rubric or self.DEFAULT_RUBRIC
        self.pass_threshold = pass_threshold

    def grade(self, output: str, expected_behavior: str, context: dict = {}) -> dict:
        prompt = self.rubric.format(
            expected_behavior=expected_behavior,
            agent_output=output,
            **context
        )

        response = self.model.invoke(prompt)
        return self._parse_response(response.content)

    def _parse_response(self, response: str) -> dict:
        import re

        passed_match = re.search(r"PASSED:\s*(true|false)", response, re.I)
        score_match = re.search(r"SCORE:\s*([\d.]+)", response)
        explanation_match = re.search(r"EXPLANATION:\s*(.+)", response, re.DOTALL)

        score = float(score_match.group(1)) if score_match else 0.0
        passed = passed_match.group(1).lower() == "true" if passed_match else score >= self.pass_threshold

        return {
            "passed": passed,
            "score": min(1.0, max(0.0, score)),
            "explanation": explanation_match.group(1).strip() if explanation_match else response
        }
```

### Composite Graders

Combine multiple graders:

```python
# graders/composite.py
from typing import List, Dict

class CompositeGrader:
    """Combine multiple graders with weights."""

    def __init__(self, graders: List[Dict]):
        """
        Args:
            graders: List of {"grader": Grader, "weight": float, "name": str}
        """
        self.graders = graders
        total_weight = sum(g["weight"] for g in graders)
        # Normalize weights
        for g in self.graders:
            g["weight"] /= total_weight

    def grade(self, output: str, context: dict = {}) -> dict:
        results = []
        total_score = 0.0

        for config in self.graders:
            grader = config["grader"]
            weight = config["weight"]

            result = grader.grade(output, context)
            result["name"] = config["name"]
            result["weight"] = weight
            results.append(result)

            total_score += result["score"] * weight

        return {
            "passed": total_score >= 0.7,
            "score": total_score,
            "grader_results": results
        }
```

## Grader Templates

### Tool Invocation Grader
```python
tool_grader = CodeBasedGrader([
    contains("tool_calls"),
    has_json_structure(["name", "arguments"]),
    no_error_indicators()
])
```

### Response Quality Grader
```python
quality_grader = CompositeGrader([
    {"name": "structure", "grader": CodeBasedGrader([
        output_length(min_len=50),
        no_error_indicators()
    ]), "weight": 0.3},
    {"name": "content", "grader": ModelBasedGrader(
        model=llm,
        rubric="Evaluate response quality..."
    ), "weight": 0.7}
])
```

### JSON Output Grader
```python
json_grader = CodeBasedGrader([
    has_json_structure(["findings", "summary"]),
    matches_regex(r'"category":\s*"(architecture|patterns|behavior)"'),
    output_length(min_len=100)
])
```

## Testing Graders

```python
# Test grader correctness
def test_grader():
    grader = CodeBasedGrader([
        contains("success"),
        no_error_indicators()
    ])

    # Should pass
    result = grader.grade("Operation completed successfully")
    assert result["passed"] == True
    assert result["score"] == 1.0

    # Should fail
    result = grader.grade("Error: operation failed")
    assert result["passed"] == False
    assert result["score"] == 0.0

if __name__ == "__main__":
    test_grader()
    print("All grader tests passed!")
```

## Output Format

```json
{
  "grader_config": {
    "name": "tool_invocation_grader",
    "type": "composite",
    "components": [
      {
        "name": "structure_check",
        "type": "code_based",
        "assertions": ["has_tool_calls", "valid_json"]
      },
      {
        "name": "quality_check",
        "type": "model_based",
        "rubric": "..."
      }
    ]
  }
}
```
