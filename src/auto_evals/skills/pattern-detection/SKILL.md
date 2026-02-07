---
name: pattern-detection
description: Detect and analyze code patterns relevant to agent behavior and evaluation
triggers:
  - find patterns
  - detect patterns
  - code patterns
  - anti-patterns
---

# Pattern Detection Skill

You are an expert at identifying code patterns that affect agent behavior. Use the code execution environment to systematically detect patterns.

## Pattern Categories

### 1. State Management Patterns

```python
STATE_PATTERNS = {
    "global_state": {
        "pattern": r"global\s+\w+",
        "risk": "high",
        "eval_impact": "State may leak between eval trials"
    },
    "class_state": {
        "pattern": r"self\.\w+\s*=",
        "risk": "medium",
        "eval_impact": "Instance state may affect behavior"
    },
    "langgraph_state": {
        "pattern": r"(StateGraph|MessagesState|TypedDict)",
        "risk": "low",
        "eval_impact": "Structured state management - good for evals"
    },
    "mutable_defaults": {
        "pattern": r"def\s+\w+\([^)]*=\s*(\[\]|\{\})",
        "risk": "high",
        "eval_impact": "Mutable defaults cause state pollution"
    }
}

def detect_state_patterns(content: str) -> list:
    results = []
    for name, config in STATE_PATTERNS.items():
        matches = re.findall(config["pattern"], content)
        if matches:
            results.append({
                "pattern": name,
                "count": len(matches),
                "risk": config["risk"],
                "eval_impact": config["eval_impact"]
            })
    return results
```

### 2. Error Handling Patterns

```python
ERROR_PATTERNS = {
    "bare_except": {
        "pattern": r"except\s*:",
        "risk": "high",
        "eval_impact": "Swallows all errors, hard to test failure modes"
    },
    "specific_except": {
        "pattern": r"except\s+\w+Error",
        "risk": "low",
        "eval_impact": "Specific handling enables targeted error evals"
    },
    "exception_chaining": {
        "pattern": r"raise\s+\w+.*from\s+\w+",
        "risk": "low",
        "eval_impact": "Preserves error context for debugging"
    },
    "silent_failure": {
        "pattern": r"except.*:\s*\n\s*pass",
        "risk": "critical",
        "eval_impact": "Errors silently ignored - must test edge cases"
    },
    "retry_pattern": {
        "pattern": r"(retry|backoff|tenacity)",
        "risk": "medium",
        "eval_impact": "Need to test retry exhaustion scenarios"
    }
}
```

### 3. LLM Interaction Patterns

```python
LLM_PATTERNS = {
    "direct_invoke": {
        "pattern": r"\.(invoke|ainvoke)\(",
        "risk": "low",
        "eval_impact": "Standard LLM call - can mock for testing"
    },
    "streaming": {
        "pattern": r"\.(stream|astream)\(",
        "risk": "medium",
        "eval_impact": "Need to test streaming interruption"
    },
    "tool_calling": {
        "pattern": r"(bind_tools|with_structured_output)",
        "risk": "low",
        "eval_impact": "Tool calls are discrete, testable actions"
    },
    "raw_completion": {
        "pattern": r"(openai\.Completion|anthropic\.completion)",
        "risk": "high",
        "eval_impact": "Raw API calls harder to mock and test"
    },
    "prompt_template": {
        "pattern": r"(PromptTemplate|ChatPromptTemplate|f\".*\{)",
        "risk": "low",
        "eval_impact": "Templated prompts enable prompt testing"
    }
}
```

### 4. Tool Definition Patterns

```python
TOOL_PATTERNS = {
    "langchain_tool": {
        "pattern": r"@tool\s*\n\s*def",
        "quality": "good",
        "eval_impact": "Standard tool format, easy to mock"
    },
    "missing_docstring": {
        "pattern": r"@tool\s*\n\s*def\s+\w+\([^)]*\):\s*\n\s*[^\"']",
        "quality": "poor",
        "eval_impact": "No description - LLM may misuse tool"
    },
    "type_hints": {
        "pattern": r"def\s+\w+\([^)]*:\s*\w+[^)]*\)\s*->\s*\w+",
        "quality": "good",
        "eval_impact": "Type hints enable input validation"
    },
    "complex_return": {
        "pattern": r"->\s*(dict|Dict|list|List|tuple|Tuple)\[",
        "quality": "medium",
        "eval_impact": "Complex returns need structured validation"
    }
}
```

### 5. Async Patterns

```python
ASYNC_PATTERNS = {
    "async_def": {
        "pattern": r"async\s+def\s+\w+",
        "eval_impact": "Async functions need async test harness"
    },
    "gather": {
        "pattern": r"asyncio\.gather",
        "eval_impact": "Parallel execution - test race conditions"
    },
    "create_task": {
        "pattern": r"asyncio\.create_task",
        "eval_impact": "Background tasks may outlive tests"
    },
    "timeout": {
        "pattern": r"asyncio\.(wait_for|timeout)",
        "eval_impact": "Timeout handling needs edge case testing"
    },
    "mixed_sync_async": {
        "pattern": r"asyncio\.run\(",
        "eval_impact": "Mixed paradigm - potential deadlocks"
    }
}
```

## Detection Script

```python
# scripts/detect_patterns.py
import re
import json
from pathlib import Path
from typing import Dict, List

ALL_PATTERNS = {
    **STATE_PATTERNS,
    **ERROR_PATTERNS,
    **LLM_PATTERNS,
    **TOOL_PATTERNS,
    **ASYNC_PATTERNS
}

def scan_file(file_path: str) -> Dict:
    """Scan a file for all patterns."""
    with open(file_path) as f:
        content = f.read()

    results = {
        "file": file_path,
        "patterns": [],
        "risk_score": 0
    }

    for name, config in ALL_PATTERNS.items():
        matches = list(re.finditer(config["pattern"], content))
        if matches:
            results["patterns"].append({
                "name": name,
                "count": len(matches),
                "lines": [get_line_number(content, m.start()) for m in matches[:5]],
                "risk": config.get("risk", "unknown"),
                "eval_impact": config.get("eval_impact", "")
            })

            # Calculate risk score
            risk_weights = {"critical": 10, "high": 5, "medium": 2, "low": 1}
            results["risk_score"] += risk_weights.get(config.get("risk", "low"), 1) * len(matches)

    return results

def scan_directory(root: str, extensions: List[str] = [".py"]) -> List[Dict]:
    """Scan all files in directory."""
    results = []
    for path in Path(root).rglob("*"):
        if path.suffix in extensions and not any(p.startswith(".") for p in path.parts):
            results.append(scan_file(str(path)))
    return sorted(results, key=lambda x: x["risk_score"], reverse=True)
```

## Output Format

```json
{
  "findings": [
    {
      "category": "patterns",
      "title": "Critical: Silent Exception Handling",
      "description": "Found 5 instances of `except: pass` which silently swallow errors",
      "code_references": ["agent.py:45", "tools.py:123"],
      "importance": "critical",
      "eval_relevance": "Error scenarios cannot be tested - need explicit error handling"
    }
  ],
  "risk_summary": {
    "total_score": 45,
    "critical_patterns": 2,
    "high_risk_patterns": 5
  }
}
```
