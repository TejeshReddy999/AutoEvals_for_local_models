"""Prompt templates for Auto-Evals agents."""

from auto_evals.prompts.orchestrator import ORCHESTRATOR_SYSTEM_PROMPT
from auto_evals.prompts.subagents import (
    ARCHITECTURE_ANALYST_PROMPT,
    BEHAVIOR_ANALYST_PROMPT,
    EVAL_DESIGNER_PROMPT,
    PATTERN_ANALYST_PROMPT,
)

__all__ = [
    "ARCHITECTURE_ANALYST_PROMPT",
    "BEHAVIOR_ANALYST_PROMPT",
    "EVAL_DESIGNER_PROMPT",
    "ORCHESTRATOR_SYSTEM_PROMPT",
    "PATTERN_ANALYST_PROMPT",
]
