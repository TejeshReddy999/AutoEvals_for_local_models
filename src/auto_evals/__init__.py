"""Auto-Evals: Deep research agent for analyzing agent code and generating evals.

This package uses the Deep Agents SDK to create a multi-agent system that:
1. Analyzes agent codebases through specialized subagents
2. Identifies architecture, patterns, and behaviors
3. Generates comprehensive evaluation suites following Anthropic's best practices
"""

from auto_evals.agents.orchestrator import (
    create_eval_research_agent,
    run_eval_research,
)

__version__ = "0.1.0"
__all__ = [
    "create_eval_research_agent",
    "run_eval_research",
]
