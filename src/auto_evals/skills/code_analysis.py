"""Code analysis skill for deep agents."""

from auto_evals.skills.base import Skill
from auto_evals.tools.code_tools import (
    analyze_code_structure,
    find_patterns,
    list_files,
    read_file,
    search_code,
)


def create_code_analysis_skill() -> Skill:
    """Create a code analysis skill.

    This skill provides capabilities for analyzing code structure,
    reading files, searching code, and finding patterns.

    Returns:
        Configured CodeAnalysisSkill
    """
    return Skill(
        name="Code Analysis",
        description="Analyze code structure, read files, search code, and identify patterns",
        tools=[
            list_files,
            read_file,
            analyze_code_structure,
            search_code,
            find_patterns,
        ],
        context="""
You have access to code analysis tools that allow you to:
- List files in directories
- Read file contents
- Analyze code structure and dependencies
- Search for specific code patterns
- Find recurring patterns in codebases

Use these tools to thoroughly understand the codebase before making conclusions.
""",
    )


CodeAnalysisSkill = create_code_analysis_skill
