# Auto-Evals

A deep research agent system for analyzing agent codebases and automatically generating comprehensive evaluation suites. Built with LangGraph using a **skills-based architecture** and follows Anthropic's best practices for agent evaluations.

## Architecture Overview

Auto-Evals implements a **deep agents architecture** with skills-based capabilities. The system uses three key architectural patterns:

### 1. Skills-Based Design
Instead of exposing dozens of individual tools, agents work with **skills** - high-level capabilities that group related tools with contextual knowledge. Each skill encapsulates:
- A set of related tools (e.g., `read_file`, `search_code`, `analyze_code_structure`)
- Context about when and how to use these tools
- Progressive disclosure (agents see skill descriptions first, detailed context only when needed)

This reduces cognitive load and token usage compared to traditional tool-based approaches.

### 2. Deep Agents as Subagents
Each subagent is a **full deep agent**, not just an LLM instance. This means:
- Subagents have their own skills and can use tools
- Subagents can have their own subagents (nested delegation)
- Each subagent runs through a complete LangGraph workflow
- True agentic behavior at every level

### 3. Dynamic Agent Spawning
The orchestrator can spawn new specialized agents on-demand using the **Dynamic Agent Spawner** skill. This allows:
- Creating focused analysts for specific needs (e.g., security, performance, testing)
- Parallel analysis by multiple specialized agents
- Adapting to unique characteristics of each codebase

### Research Flow
The orchestrator coordinates four core subagents: **architecture-analyst** (maps project structure), **pattern-analyst** (detects code patterns), **behavior-analyst** (understands capabilities), and **eval-designer** (generates 20-50 evaluation cases). All analysis code runs in a **sandboxed environment** (local Python or AWS Bedrock Code Interpreter) following Anthropic's "Code Execution with MCP" pattern.

## System Architecture Diagram

```
                           +-----------------------+
                           |    Target Codebase    |
                           |  (Local or GitHub)    |
                           +-----------+-----------+
                                       |
                                       v
+------------------------------------------------------------------------------+
|                        ORCHESTRATOR (Deep Agent)                              |
|                                                                               |
|  System: ORCHESTRATOR_SYSTEM_PROMPT                                           |
|  Role: Coordinate subagents, synthesize findings, produce eval suite          |
|                                                                               |
|  Skills:                                                                      |
|  ┌─────────────────────┐  ┌─────────────────────┐  ┌────────────────────┐   |
|  │ Code Analysis       │  │ GitHub Analysis     │  │ Sandbox Execution  │   |
|  │ • list_files        │  │ • get_repo_info     │  │ • run_python_code  │   |
|  │ • read_file         │  │ • get_file          │  │ • run_analysis     │   |
|  │ • analyze_structure │  │ • clone_repository  │  │ (AWS or Local)     │   |
|  │ • search_code       │  │ • list_repo_files   │  │                    │   |
|  │ • find_patterns     │  │                     │  │                    │   |
|  └─────────────────────┘  └─────────────────────┘  └────────────────────┘   |
|                                                                               |
|  ┌───────────────────────────────────────────────────────────────────────┐   |
|  │ Dynamic Agent Spawner Skill                                           │   |
|  │ • spawn_agent(name, purpose, task, skills) - Create specialized agents│   |
|  └───────────────────────────────────────────────────────────────────────┘   |
|                                                                               |
|  Built-in: task() tool for delegating to subagents                            |
|                                                                               |
|  Subagents (Full Deep Agents with Skills):                                   |
|  +---------------------+  +---------------------+  +---------------------+     |
|  | architecture-       |  | pattern-analyst     |  | behavior-analyst    |     |
|  | analyst             |  |                     |  |                     |     |
|  | (Deep Agent)        |  | (Deep Agent)        |  | (Deep Agent)        |     |
|  |---------------------|  |---------------------|  |---------------------|     |
|  | Skills:             |  | Skills:             |  | Skills:             |     |
|  | • Code Analysis     |  | • Code Analysis     |  | • Code Analysis     |     |
|  | • GitHub Analysis   |  | • GitHub Analysis   |  | • GitHub Analysis   |     |
|  | • Sandbox           |  | • Sandbox           |  | • Sandbox           |     |
|  |                     |  |                     |  |                     |     |
|  | Analyzes:           |  | Detects:            |  | Understands:        |     |
|  | - Project structure |  | - Error handling    |  | - Capabilities      |     |
|  | - Entry points      |  | - Async patterns    |  | - I/O formats       |     |
|  | - Dependencies      |  | - Tool definitions  |  | - Decision logic    |     |
|  +---------------------+  +---------------------+  +---------------------+     |
|            |                       |                        |                 |
|            +-------------------+---+------------------------+                 |
|                                |                                              |
|                                v                                              |
|                    +---------------------+                                    |
|                    | eval-designer       |                                    |
|                    | (Deep Agent)        |                                    |
|                    |---------------------|                                    |
|                    | Skills:             |                                    |
|                    | • Code Analysis     |                                    |
|                    | • GitHub Analysis   |                                    |
|                    | • Sandbox           |                                    |
|                    |                     |                                    |
|                    | Creates:            |                                    |
|                    | - 20-50 eval cases  |                                    |
|                    | - Code-based graders|                                    |
|                    | - Model-based graders|                                   |
|                    +---------------------+                                    |
|                                |                                              |
+--------------------------------|----------------------------------------------+
                                 |
                                 v
                    +------------------------+
                    |     eval_suite.json    |
                    |------------------------|
                    | - Research findings    |
                    | - Eval cases (20-50)   |
                    | - Grader configs       |
                    | - Metadata             |
                    +------------------------+

Note: Orchestrator can also spawn ad-hoc specialized agents (security, performance, etc.)
      using the Dynamic Agent Spawner skill
```

## End-to-End Execution Flow

### What Happens When You Run a Query

```
1. USER INPUT
   $ uv run python -m auto_evals --target https://github.com/owner/repo --aws-sandbox
                    |
                    v
2. INITIALIZATION
   main.py:
   ├─ Parse CLI arguments (--target, --aws-sandbox, etc.)
   ├─ Auto-select model:
   │  └─ If --aws-sandbox: use bedrock:us.anthropic.claude-sonnet-4-5-20250929-v1:0
   │  └─ Otherwise: use anthropic:claude-sonnet-4-5-20250929
   ├─ Call run_eval_research()
   │
   orchestrator.py:
   ├─ Create skills (Code Analysis, GitHub Analysis, Sandbox, Dynamic Spawner)
   ├─ Create 4 deep subagents (each with skills):
   │  ├─ architecture-analyst (Deep Agent + Skills)
   │  ├─ pattern-analyst (Deep Agent + Skills)
   │  ├─ behavior-analyst (Deep Agent + Skills)
   │  └─ eval-designer (Deep Agent + Skills)
   └─ Create orchestrator deep agent with subagents and skills
                    |
                    v
3. ORCHESTRATOR RECEIVES TASK
   User message: "Analyze the agent codebase at: https://github.com/owner/repo"

   Orchestrator has access to:
   ├─ Skills (high-level capabilities)
   ├─ task() tool (delegate to subagents)
   └─ spawn_agent() tool (create new specialists)
                    |
                    v
4. ORCHESTRATOR PLANS RESEARCH
   Orchestrator thinks: "I should dispatch specialists to analyze different aspects"

   Uses task() tool to delegate:
   ├─ task("architecture-analyst", "Analyze project structure and dependencies")
   ├─ task("pattern-analyst", "Find code patterns like error handling, async")
   └─ task("behavior-analyst", "Understand agent capabilities and I/O")
                    |
                    v
5. SUBAGENTS EXECUTE (Full Deep Agents)

   Each subagent:
   ├─ Receives its task
   ├─ Has its own LangGraph workflow (agent → tools → agent)
   ├─ Uses skills to access tools:
   │  ├─ Code Analysis skill: read_file(), search_code(), analyze_structure()
   │  ├─ GitHub Analysis skill: clone_repository(), get_file_from_github()
   │  └─ Sandbox skill: run_python_code() for custom analysis scripts
   ├─ Performs multiple tool calls (reading files, analyzing code, running scripts)
   ├─ Synthesizes findings
   └─ Returns result to orchestrator

   Example: architecture-analyst
   Step 1: clone_repository(url)
   Step 2: list_files(".")
   Step 3: read_file("main.py")
   Step 4: read_file("requirements.txt")
   Step 5: run_python_code("import ast; analyze dependencies...")
   Step 6: Return findings: "Agent uses LangGraph, has 5 tools, entry point is main.py"
                    |
                    v
6. ORCHESTRATOR SYNTHESIZES FINDINGS
   Orchestrator receives results from all 3 analysts
   ├─ Combines findings
   ├─ Identifies most important patterns
   ├─ Determines eval-relevant behaviors
   └─ May spawn additional agents if needed:
       spawn_agent("security-analyzer", "Analyze security patterns", ...)
                    |
                    v
7. EVAL DESIGN
   task("eval-designer", "Design 20-50 eval cases based on findings: {findings}")

   eval-designer (Deep Agent):
   ├─ Reviews all findings
   ├─ Applies Anthropic eval best practices
   ├─ Generates eval cases with graders
   ├─ Categories: capability, regression, edge_case
   └─ Returns eval_suite
                    |
                    v
8. OUTPUT GENERATION
   orchestrator.py:
   ├─ Parse agent response
   ├─ Extract findings and eval_suite
   ├─ Add metadata (runtime, model used)
   └─ Save to eval_suite.json
                    |
                    v
9. USER SEES RESULTS
   Terminal output:
   ├─ Summary table of findings
   ├─ Eval suite statistics (25 eval cases generated)
   └─ File saved: eval_suite.json
```

### Key Behavioral Patterns

**Skills provide context**: When orchestrator delegates to architecture-analyst, the subagent sees:
- System prompt: "You analyze code architecture..."
- Skill contexts: "You have Code Analysis tools that allow you to list files, read files..."
- This guides the agent to use appropriate tools

**Deep agents enable autonomy**: Each subagent is a full agent that can:
- Plan multi-step analysis
- Execute tool sequences
- Handle errors and retry
- Make decisions about what to analyze next

**Dynamic spawning adapts**: If orchestrator discovers the codebase uses a specific framework or has unique characteristics, it can spawn a specialist:
```python
spawn_agent(
    agent_name="langchain-specialist",
    agent_purpose="Expert in LangChain/LangGraph patterns",
    agent_task="Analyze LangGraph state management patterns",
    skill_names=["Code Analysis", "Sandbox"]
)
```

## Why Skills-Based Architecture?

Traditional agent systems expose individual tools to the LLM (e.g., `read_file`, `search_code`, `list_files`). This approach has drawbacks:

**Problem: Tool Overload**
- With 15+ tools, the LLM context window is cluttered
- Agents struggle to choose between similar tools
- Tool descriptions compete for attention

**Solution: Skills**
Skills group related tools under high-level capabilities:

```python
Code Analysis Skill
├─ list_files()
├─ read_file()
├─ analyze_code_structure()
├─ search_code()
└─ find_patterns()
```

**Benefits:**
1. **Reduced Cognitive Load**: Agents see 4 skills instead of 20 tools
2. **Progressive Disclosure**: Skill context loads only when needed (token efficient)
3. **Better Tool Selection**: Clear semantic grouping guides appropriate tool use
4. **Composability**: Easy to add new skills without cluttering context
5. **Dynamic Capabilities**: Spawn agents with custom skill combinations

**Example:** Instead of seeing 15 tool descriptions, the orchestrator sees:
- "Code Analysis" - Analyze code structure and read files
- "GitHub Analysis" - Work with GitHub repositories
- "Sandbox Execution" - Run Python code safely
- "Dynamic Agent Spawner" - Create specialized analysts

When the orchestrator delegates to a subagent with Code Analysis skill, that subagent automatically gets access to all file and code tools with appropriate context.

## Code Execution Backends

The system supports two code execution backends for running analysis code:

### Local Sandbox (Default)
In-process Python execution with restricted imports. The `CodeExecutor` class validates code via AST parsing, blocks dangerous operations (eval, exec, system calls), and only allows safe modules (json, re, pathlib, collections, etc.).

### AWS Bedrock Code Interpreter
AWS-managed isolated sandbox via the AgentCore Code Interpreter API. Provides a full Python 3.12 environment with common libraries, network access, and persistent session state. Based on the [code_execution_with_mcp](https://github.com/madhurprash/code_execution_with_mcp) implementation.

**Auto-Selection:** When you use `--aws-sandbox`, the system automatically:
1. Selects the Bedrock model (`bedrock:us.anthropic.claude-sonnet-4-5-20250929-v1:0`)
2. Configures AWS Code Interpreter as the sandbox backend
3. Uses AWS credentials from your environment

## Quick Start Guide

### Prerequisites

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) package manager
- **Either** Anthropic API key **or** AWS credentials (see options below)

### Step 1: Install

```bash
git clone <repository-url>
cd AutoEvals
uv sync
```

### Step 2: Choose Your Model Provider

**Option A: Anthropic API (Default)**
```bash
export ANTHROPIC_API_KEY=your-api-key

# Run analysis
uv run python -m auto_evals --target /path/to/agent
```

**Option B: AWS Bedrock (Auto-configured)**
```bash
# Configure AWS credentials (if not already configured)
export AWS_REGION=us-east-1
aws configure

# Run with --aws-sandbox flag (automatically uses Bedrock model)
uv run python -m auto_evals --target /path/to/agent --aws-sandbox

# AWS Bedrock model is auto-selected: bedrock:us.anthropic.claude-sonnet-4-5-20250929-v1:0
```

### Step 3: Run Analysis

**Analyze a local codebase:**
```bash
uv run python -m auto_evals --target /path/to/your/agent
```

**Analyze a GitHub repository:**
```bash
uv run python -m auto_evals --target https://github.com/owner/repo

# For private repos, set:
export GITHUB_TOKEN=your-github-token
```

**Use AWS Bedrock Code Interpreter:**
```bash
# Automatically uses Bedrock model + AWS Code Interpreter sandbox
uv run python -m auto_evals --target https://github.com/owner/repo --aws-sandbox

# Optional: Specify Code Interpreter role
export CODE_INTERPRETER_ROLE_ARN=arn:aws:iam::123456789:role/CodeInterpreterRole
```

**Custom configuration:**
```bash
# Specify output file
uv run python -m auto_evals --target /path/to/agent --output my_evals.json

# Enable debug logging
uv run python -m auto_evals --target /path/to/agent --debug

# Explicitly set model (overrides auto-selection)
uv run python -m auto_evals --target /path/to/agent --model anthropic:claude-opus-4-5-20251101
```

### Step 4: Review Results

The tool generates `eval_suite.json` containing:
- **Findings**: Research insights organized by category and importance
- **Eval Cases**: 20-50 evaluation test cases with graders
- **Metadata**: Runtime, model used, configuration

**View statistics:**
```bash
# Count eval cases
cat eval_suite.json | jq '.eval_suite.eval_cases | length'

# View findings by importance
cat eval_suite.json | jq '.findings[] | select(.importance=="critical") | .title'

# List eval case categories
cat eval_suite.json | jq '.eval_suite.eval_cases[] | .category' | sort | uniq -c
```

**Example output structure:**
```json
{
  "target_path": "https://github.com/owner/repo",
  "generated_at": "2026-02-07T10:30:00Z",
  "findings": [
    {
      "category": "architecture",
      "title": "Agent uses LangGraph with ReAct pattern",
      "importance": "high",
      "eval_relevance": "Should test multi-step reasoning and tool usage"
    }
  ],
  "eval_suite": {
    "name": "Eval Suite for owner/repo",
    "eval_cases": [
      {
        "task_id": "capability_001",
        "name": "Multi-step file search",
        "category": "capability",
        "input_prompt": "Find all Python files that import 'langgraph'",
        "expected_behavior": "Agent should search recursively and return file list",
        "graders": [...]
      }
    ]
  },
  "metadata": {
    "runtime_seconds": 45.2,
    "model": "bedrock:us.anthropic.claude-sonnet-4-5-20250929-v1:0"
  }
}
```

## CLI Options

| Option | Description | Default |
|--------|-------------|---------|
| `--target, -t` | Path to agent code (local or GitHub URL) | Required |
| `--output, -o` | Output file for eval suite | `eval_suite.json` |
| `--model, -m` | Model in `provider:model` format | Auto-selected based on `--aws-sandbox` |
| `--aws-sandbox` | Use AWS Bedrock Code Interpreter. Automatically uses Bedrock model unless `--model` is specified. | False |
| `--debug, -d` | Enable debug logging | False |
| `--quiet, -q` | Suppress progress output | False |
| `--no-save` | Display only, don't save | False |

**Model Auto-Selection:**
- Without `--aws-sandbox`: `anthropic:claude-sonnet-4-5-20250929` (requires `ANTHROPIC_API_KEY`)
- With `--aws-sandbox`: `bedrock:us.anthropic.claude-sonnet-4-5-20250929-v1:0` (requires AWS credentials)
- Override with `--model` to use a specific model

## Programmatic Usage

```python
from auto_evals import run_eval_research

# Basic usage with local sandbox
result = run_eval_research(
    target_path="/path/to/agent",
    output_file="evals.json",
)

# With AWS Code Interpreter
result = run_eval_research(
    target_path="https://github.com/owner/repo",
    output_file="evals.json",
    use_aws_sandbox=True,
)

# Access results
print(f"Findings: {len(result['findings'])}")
print(f"Eval cases: {len(result['eval_suite']['eval_cases'])}")

for case in result['eval_suite']['eval_cases'][:3]:
    print(f"  - {case['name']} ({case['category']})")
```

## Project Structure

```
AutoEvals/
├── src/auto_evals/
│   ├── agents/
│   │   └── orchestrator.py      # Main orchestrator and run_eval_research()
│   │                            # Creates skills and deep subagents
│   │
│   ├── deep_agents.py           # Core deep agent framework
│   │                            # create_deep_agent() with skills support
│   │                            # Subagents as full deep agents
│   │
│   ├── skills/                  # Skills-based architecture
│   │   ├── __init__.py          # Skill exports
│   │   ├── base.py              # Base Skill class (Pydantic model)
│   │   ├── code_analysis.py     # Code analysis skill
│   │   ├── github_analysis.py   # GitHub analysis skill
│   │   └── dynamic_agent.py     # Dynamic agent spawner skill
│   │
│   ├── prompts/
│   │   ├── orchestrator.py      # ORCHESTRATOR_SYSTEM_PROMPT
│   │   └── subagents.py         # Subagent system prompts
│   │                            # (architecture, pattern, behavior, eval designer)
│   │
│   ├── tools/                   # Individual tool implementations
│   │   ├── code_tools.py        # File operations, code analysis
│   │   │                        # list_files, read_file, analyze_code_structure,
│   │   │                        # search_code, find_patterns
│   │   └── github_tools.py      # GitHub API integration
│   │                            # get_repository_info, clone_repository, etc.
│   │
│   ├── sandbox/                 # Code execution backends
│   │   ├── executor.py          # Local Python sandbox (AST validation)
│   │   ├── interpreter.py       # Python interpreter tools
│   │   └── aws_code_interpreter.py  # AWS Bedrock Code Interpreter
│   │
│   ├── graders/
│   │   └── base.py              # Grader base classes
│   │                            # CodeBasedGrader, ModelBasedGrader
│   │
│   ├── models/
│   │   └── state.py             # Pydantic data models
│   │                            # EvalCase, EvalSuite, ResearchFinding, etc.
│   │
│   └── main.py                  # CLI entry point
│                                # Argument parsing, model auto-selection
│
├── tests/                       # Test suite
└── pyproject.toml              # Project dependencies and configuration
```

### Key Files Explained

**deep_agents.py**: Core framework for creating deep agents with skills. Handles:
- Skills composition (grouping tools with context)
- Subagent creation (full deep agents, not just LLMs)
- Task delegation via `task()` tool
- LangGraph workflow (agent → tools → agent loop)

**skills/**: Skills encapsulate related capabilities:
- `base.py`: Skill class with name, description, tools, and context
- `code_analysis.py`: Wraps file operations and code analysis tools
- `github_analysis.py`: Wraps GitHub API tools
- `dynamic_agent.py`: Enables spawning specialized agents on-demand

**orchestrator.py**: Creates the main research agent:
- Composes skills for orchestrator
- Defines 4 core subagents (each a deep agent with skills)
- Adds dynamic spawner capability
- Manages research workflow and output generation

## References

### Architecture & Design Patterns
- [LangChain: Using Skills with Deep Agents](https://blog.langchain.com/using-skills-with-deep-agents/) - Skills-based architecture inspiration
- [LangChain: Choosing Multi-Agent Architecture](https://blog.langchain.com/choosing-the-right-multi-agent-architecture/) - Orchestration patterns
- [LangGraph Documentation](https://langchain-ai.github.io/langgraph/) - Core agent framework

### Evaluation Best Practices
- [Anthropic: Demystifying Evals for AI Agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents) - Eval design principles
- [Anthropic: Code Execution with MCP](https://www.anthropic.com/engineering/code-execution-with-mcp) - Sandboxed code execution pattern

### Implementation References
- [AWS Code Execution Implementation](https://github.com/madhurprash/code_execution_with_mcp) - Bedrock Code Interpreter example
