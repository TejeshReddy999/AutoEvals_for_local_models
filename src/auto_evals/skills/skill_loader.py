"""
Folder-based skill loader for Deep Agents.

This module loads skills from folder structures containing SKILL.md files.
Each skill folder should have:
- SKILL.md: Frontmatter (name, description, triggers) + markdown instructions
- Optional: Additional files referenced in the skill instructions

The skill loader reads SKILL.md files and creates Skill objects that can be
passed to create_deep_agent().
"""

import logging
from pathlib import Path
from typing import (
    Any,
    Callable,
    Optional,
    Union,
)

import yaml
from langchain_core.tools import BaseTool
from auto_evals.skills.base import Skill


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)


# Default skills directory relative to this file
DEFAULT_SKILLS_DIR = Path(__file__).parent


def _parse_skill_md(
    file_path: Path,
) -> dict[str, Any]:
    """Parse a SKILL.md file into frontmatter and content.

    Args:
        file_path: Path to the SKILL.md file

    Returns:
        Dict with 'frontmatter' and 'content' keys
    """
    content = file_path.read_text(encoding="utf-8")

    # Parse YAML frontmatter
    frontmatter = {}
    body = content

    if content.startswith("---"):
        # Find the closing ---
        parts = content.split("---", 2)
        if len(parts) >= 3:
            try:
                frontmatter = yaml.safe_load(parts[1]) or {}
            except yaml.YAMLError as e:
                logger.warning(f"Failed to parse frontmatter in {file_path}: {e}")
            body = parts[2].strip()

    return {
        "frontmatter": frontmatter,
        "content": body,
    }


def _discover_skill_folders(
    skills_dir: Path,
) -> list[Path]:
    """Discover skill folders that contain SKILL.md files.

    Args:
        skills_dir: Root directory to search for skills

    Returns:
        List of paths to skill folders
    """
    skill_folders = []

    for item in skills_dir.iterdir():
        if item.is_dir():
            skill_md = item / "SKILL.md"
            if skill_md.exists():
                skill_folders.append(item)

    return skill_folders


def load_skill_from_folder(
    folder_path: Path,
    tools: Optional[list[Union[Callable, BaseTool]]] = None,
) -> Skill:
    """Load a skill from a folder containing SKILL.md.

    Args:
        folder_path: Path to the skill folder
        tools: Optional list of tools to associate with this skill

    Returns:
        Configured Skill object

    Raises:
        FileNotFoundError: If SKILL.md doesn't exist in the folder
    """
    skill_md_path = folder_path / "SKILL.md"
    if not skill_md_path.exists():
        raise FileNotFoundError(f"SKILL.md not found in {folder_path}")

    parsed = _parse_skill_md(skill_md_path)
    frontmatter = parsed["frontmatter"]
    content = parsed["content"]

    name = frontmatter.get("name", folder_path.name)
    description = frontmatter.get("description", "")
    triggers = frontmatter.get("triggers", [])

    # Build context from the markdown content
    # Include triggers in context for the agent to understand when to use this skill
    context_parts = []
    if triggers:
        context_parts.append(f"Use this skill when: {', '.join(triggers)}")
    context_parts.append(content)
    context = "\n\n".join(context_parts)

    logger.info(f"Loaded skill from folder: {name} ({folder_path.name})")

    return Skill(
        name=name,
        description=description,
        tools=tools or [],
        context=context,
    )


def load_skills_from_directory(
    skills_dir: Optional[Path] = None,
    tool_mapping: Optional[dict[str, list[Union[Callable, BaseTool]]]] = None,
) -> list[Skill]:
    """Load all skills from a directory.

    Each subfolder with a SKILL.md file is loaded as a skill.
    Tools can be associated with skills via the tool_mapping parameter.

    Args:
        skills_dir: Directory containing skill folders. Defaults to the built-in
                   skills directory.
        tool_mapping: Optional dict mapping skill folder names to tools.
                     Example: {"code-analysis": [read_file, search_code]}

    Returns:
        List of loaded Skill objects
    """
    if skills_dir is None:
        skills_dir = DEFAULT_SKILLS_DIR

    skills_dir = Path(skills_dir)
    if not skills_dir.exists():
        logger.warning(f"Skills directory not found: {skills_dir}")
        return []

    tool_mapping = tool_mapping or {}
    skills = []

    for folder in _discover_skill_folders(skills_dir):
        folder_name = folder.name
        tools = tool_mapping.get(folder_name, [])

        try:
            skill = load_skill_from_folder(folder, tools=tools)
            skills.append(skill)
        except Exception as e:
            logger.error(f"Failed to load skill from {folder}: {e}")

    logger.info(f"Loaded {len(skills)} skills from {skills_dir}")
    return skills


def create_skill_registry(
    skills_dir: Optional[Path] = None,
    tool_mapping: Optional[dict[str, list[Union[Callable, BaseTool]]]] = None,
) -> dict[str, Skill]:
    """Create a registry of skills keyed by name.

    Useful for looking up skills by name or trigger.

    Args:
        skills_dir: Directory containing skill folders
        tool_mapping: Optional dict mapping skill folder names to tools

    Returns:
        Dict mapping skill names to Skill objects
    """
    skills = load_skills_from_directory(skills_dir, tool_mapping)
    return {skill.name: skill for skill in skills}


def get_skills_for_agent(
    skill_names: list[str],
    skills_dir: Optional[Path] = None,
    tool_mapping: Optional[dict[str, list[Union[Callable, BaseTool]]]] = None,
) -> list[Skill]:
    """Get specific skills by name for an agent.

    Args:
        skill_names: List of skill names to load
        skills_dir: Directory containing skill folders
        tool_mapping: Optional dict mapping skill folder names to tools

    Returns:
        List of requested Skill objects
    """
    registry = create_skill_registry(skills_dir, tool_mapping)

    skills = []
    for name in skill_names:
        if name in registry:
            skills.append(registry[name])
        else:
            logger.warning(f"Skill not found: {name}")

    return skills
