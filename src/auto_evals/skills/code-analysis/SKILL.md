
---
name: code-analysis
description: Analyze agent codebases to understand architecture, patterns, and behaviors
triggers:
  - analyze code
  - understand codebase
  - code structure
  - architecture analysis
  - agent architecture
---

# Code Analysis Skill

You are an expert code analyst specializing in AI agent architectures. Use this skill to deeply understand agent codebases through systematic file reading and analysis.

## Agent Architecture Detection

Identify which multi-agent architecture pattern the codebase implements:

### 1. Subagents Architecture (Centralized Orchestration)

**Characteristics:**
- A supervisor/orchestrator agent coordinates specialized subagents
- Subagents are invoked as tools by the parent agent
- Centralized routing and workflow control
- Subagents don't interact directly with users

**Detection Patterns:**
```python
SUBAGENT_PATTERNS = {
    "orchestrator": r"(orchestrat|supervisor|coordinator|main.*agent)",
    "subagent_tools": r"(subagent|child.*agent|specialist)",
    "tool_calling": r"(@tool.*def|\.bind_tools|create.*tool)",
    "parallel_invoke": r"(asyncio\.gather|concurrent|parallel.*agent)",
}
```

**Code Indicators:**
- `create_deep_agent` with `subagents` parameter
- Parent agent passing tasks to child agents via tools
- Results flowing back through orchestrator

### 2. Skills Architecture (Progressive Disclosure)

**Characteristics:**
- Single agent with dynamically loaded specializations
- Skills packaged as directories with instructions
- On-demand prompt/context loading
- Progressive context accumulation

**Detection Patterns:**
```python
SKILLS_PATTERNS = {
    "skill_loader": r"(load_skill|skill.*manager|SKILL\.md)",
    "dynamic_prompt": r"(prompt.*template|system.*prompt.*=)",
    "context_manager": r"(context|memory|history).*manager",
}
```

**Code Indicators:**
- Skill directories with SKILL.md files
- Dynamic prompt loading based on task
- Single agent instance with changing capabilities

### 3. Handoffs Architecture (State-Driven Transitions)

**Characteristics:**
- Active agent changes based on conversation state
- Agents transfer control via tool calling
- State machines tracking current agent
- Sequential workflow with preconditions

**Detection Patterns:**
```python
HANDOFF_PATTERNS = {
    "handoff_tool": r"(handoff|transfer|switch.*agent)",
    "state_machine": r"(state.*machine|current.*agent|active.*agent)",
    "workflow_state": r"(workflow.*state|conversation.*state)",
}
```

**Code Indicators:**
- `handoff_to_*` tool definitions
- State variable tracking active agent
- Agent transition logic

### 4. Router Architecture (Parallel Dispatch)

**Characteristics:**
- Router classifies and directs input to specialists
- Parallel execution across multiple agents
- Result synthesis from multiple sources
- Stateless per-request handling

**Detection Patterns:**
```python
ROUTER_PATTERNS = {
    "router": r"(router|dispatch|classifier)",
    "parallel_exec": r"(parallel|concurrent|gather)",
    "synthesis": r"(synthesize|combine|aggregate|merge)",
    "classification": r"(classify|categorize|route.*to)",
}
```

## Deep File Analysis Workflow

### Step 1: Read Entry Points
```python
ENTRY_POINT_FILES = [
    "main.py",
    "__main__.py",
    "app.py",
    "agent.py",
    "orchestrator.py",
    "cli.py",
]

# Read these files COMPLETELY to understand:
# - How the agent is initialized
# - What tools/capabilities are available
# - How user input is processed
```

### Step 2: Read Agent Definition Files
```python
AGENT_FILES = [
    "**/agent*.py",
    "**/orchestrator*.py",
    "**/graph*.py",
    "**/workflow*.py",
    "**/state*.py",
]

# Look for:
# - StateGraph definitions
# - Agent class definitions
# - Tool registrations
# - Subagent configurations
```

### Step 3: Read Tool Definitions
```python
TOOL_FILES = [
    "**/tools/*.py",
    "**/tools.py",
    "**/functions.py",
]

# Extract:
# - @tool decorated functions
# - Tool class definitions
# - Input/output schemas
```

### Step 4: Read Prompt Templates
```python
PROMPT_FILES = [
    "**/prompts/*.py",
    "**/templates/*.py",
    "**/*_prompt*.py",
]

# Understand:
# - System prompts
# - Few-shot examples
# - Instruction formatting
```

## Architecture Analysis Script

```python
import ast
import re
from pathlib import Path

def analyze_agent_architecture(root_path: str) -> dict:
    """Comprehensively analyze agent architecture."""

    architecture = {
        "type": "unknown",
        "confidence": 0.0,
        "evidence": [],
        "components": {
            "agents": [],
            "tools": [],
            "states": [],
            "prompts": []
        }
    }

    # Pattern scores for architecture detection
    scores = {
        "subagents": 0,
        "skills": 0,
        "handoffs": 0,
        "router": 0
    }

    for py_file in Path(root_path).rglob("*.py"):
        if any(p.startswith(".") for p in py_file.parts):
            continue

        try:
            content = py_file.read_text()

            # Score subagents pattern
            if re.search(r"subagent|orchestrat|supervisor", content, re.I):
                scores["subagents"] += 2
            if re.search(r"create_deep_agent|task\(\)|spawn", content, re.I):
                scores["subagents"] += 3

            # Score skills pattern
            if re.search(r"SKILL\.md|load_skill|skill_", content, re.I):
                scores["skills"] += 3
            if re.search(r"progressive|dynamic.*prompt", content, re.I):
                scores["skills"] += 1

            # Score handoffs pattern
            if re.search(r"handoff|transfer_to|switch_agent", content, re.I):
                scores["handoffs"] += 3
            if re.search(r"active_agent|current_agent|state_machine", content, re.I):
                scores["handoffs"] += 2

            # Score router pattern
            if re.search(r"router|dispatch|classify.*route", content, re.I):
                scores["router"] += 2
            if re.search(r"parallel.*agent|gather.*result|synthesize", content, re.I):
                scores["router"] += 2

            # Extract components
            tree = ast.parse(content)
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef):
                    if any(kw in node.name.lower() for kw in ["agent", "graph", "state"]):
                        architecture["components"]["agents"].append({
                            "name": node.name,
                            "file": str(py_file),
                            "line": node.lineno
                        })

        except Exception:
            continue

    # Determine architecture type
    max_score = max(scores.values())
    if max_score > 0:
        architecture["type"] = max(scores.keys(), key=lambda k: scores[k])
        architecture["confidence"] = min(max_score / 10.0, 1.0)

    return architecture
```

## Output Format

```json
{
  "architecture": {
    "type": "subagents|skills|handoffs|router|hybrid|unknown",
    "confidence": 0.85,
    "description": "Description of how the architecture works",
    "evidence": [
      "Found orchestrator pattern in orchestrator.py:45",
      "Subagent tools defined in tools/subagents.py"
    ]
  },
  "components": {
    "entry_point": "main.py",
    "agents": [
      {"name": "OrchestratorAgent", "file": "orchestrator.py", "role": "coordinator"},
      {"name": "ResearchAgent", "file": "agents/research.py", "role": "subagent"}
    ],
    "tools": [
      {"name": "search_code", "file": "tools/code.py", "description": "..."}
    ],
    "state_schema": {"type": "TypedDict", "fields": ["messages", "findings"]}
  },
  "findings": [
    {
      "category": "architecture",
      "title": "Subagents Architecture Detected",
      "description": "Centralized orchestration with 4 specialized subagents",
      "importance": "high",
      "eval_relevance": "Test orchestrator routing and subagent coordination"
    }
  ]
}
```

## Analysis Instructions

When analyzing a codebase:

1. **Start with entry points** - Read main.py, app.py completely
2. **Trace the agent flow** - Follow imports to understand initialization
3. **Read state definitions** - Understand what data flows through the system
4. **Examine tool definitions** - Each tool is a testable capability
5. **Check prompt templates** - These define expected behaviors
6. **Look for patterns** - Match against known architecture patterns
7. **Identify edge cases** - Error handling, timeouts, retries

Always read files thoroughly - don't just scan for patterns. Understanding the full context is essential for accurate analysis.
