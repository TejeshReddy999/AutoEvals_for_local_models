"""Skills module for deep agents.

Skills are high-level capabilities composed of tools and prompts.
Supports both programmatic skills and folder-based skills with SKILL.md files.
"""

from auto_evals.skills.base import Skill
from auto_evals.skills.code_analysis import CodeAnalysisSkill
from auto_evals.skills.github_analysis import GitHubAnalysisSkill
from auto_evals.skills.dynamic_agent import DynamicAgentSpawnerSkill
from auto_evals.skills.skill_loader import (
    create_skill_registry,
    get_skills_for_agent,
    load_skill_from_folder,
    load_skills_from_directory,
)


__all__ = [
    # Base skill class
    "Skill",
    # Programmatic skills (class-based)
    "CodeAnalysisSkill",
    "GitHubAnalysisSkill",
    "DynamicAgentSpawnerSkill",
    # Folder-based skill loading
    "load_skill_from_folder",
    "load_skills_from_directory",
    "create_skill_registry",
    "get_skills_for_agent",
]
