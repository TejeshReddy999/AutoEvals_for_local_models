"""GitHub analysis skill for deep agents."""

from auto_evals.skills.base import Skill
from auto_evals.tools.github_tools import (
    clone_repository,
    get_file_from_github,
    get_repository_info,
    list_repository_files,
)


def create_github_analysis_skill() -> Skill:
    """Create a GitHub analysis skill.

    This skill provides capabilities for analyzing GitHub repositories,
    cloning repos, fetching files, and understanding repository structure.

    Returns:
        Configured GitHubAnalysisSkill
    """
    return Skill(
        name="GitHub Analysis",
        description="Analyze GitHub repositories, clone repos, and fetch repository information",
        tools=[
            get_repository_info,
            get_file_from_github,
            clone_repository,
            list_repository_files,
        ],
        context="""
You have access to GitHub analysis tools that allow you to:
- Get repository information (README, structure, metadata)
- Fetch specific files from GitHub
- Clone repositories for local analysis
- List all files in a repository

Use these tools when working with GitHub URLs or remote repositories.
""",
    )


GitHubAnalysisSkill = create_github_analysis_skill
