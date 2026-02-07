"""Skills module for deep agents.

Skills are high-level capabilities composed of tools and prompts.
"""

from auto_evals.skills.base import Skill
from auto_evals.skills.code_analysis import CodeAnalysisSkill
from auto_evals.skills.github_analysis import GitHubAnalysisSkill
from auto_evals.skills.dynamic_agent import DynamicAgentSpawnerSkill


__all__ = [
    "Skill",
    "CodeAnalysisSkill",
    "GitHubAnalysisSkill",
    "DynamicAgentSpawnerSkill",
]
