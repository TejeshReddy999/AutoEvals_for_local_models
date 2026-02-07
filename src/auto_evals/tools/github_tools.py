"""Tools for GitHub repository operations."""

import json
import logging
import os
import re
import tempfile
from pathlib import Path
from typing import (
    Any,
    Optional,
)

import httpx
from langchain_core.tools import tool
from pydantic import (
    BaseModel,
    Field,
)


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)


GITHUB_API_BASE: str = "https://api.github.com"
GITHUB_RAW_BASE: str = "https://raw.githubusercontent.com"
DEFAULT_BRANCH: str = "main"


class RepositoryInfo(BaseModel):
    """Information about a GitHub repository."""

    owner: str
    name: str
    full_name: str
    description: Optional[str] = None
    default_branch: str = "main"
    language: Optional[str] = None
    stars: int = 0
    forks: int = 0
    topics: list[str] = Field(default_factory=list)
    clone_url: str = ""
    has_readme: bool = False


class FileContent(BaseModel):
    """Content retrieved from GitHub."""

    path: str
    content: str
    size: int
    sha: str
    encoding: str = "utf-8"


def _parse_github_url(url: str) -> tuple[str, str, Optional[str]]:
    """Parse GitHub URL to extract owner, repo, and optional path.

    Args:
        url: GitHub URL (https://github.com/owner/repo or https://github.com/owner/repo/tree/main/path)

    Returns:
        Tuple of (owner, repo, path)
    """
    patterns = [
        r"github\.com/([^/]+)/([^/]+)(?:/tree/[^/]+)?(?:/(.+))?",
        r"github\.com/([^/]+)/([^/]+)(?:/blob/[^/]+)?(?:/(.+))?",
        r"github\.com/([^/]+)/([^/]+)/?$",
    ]

    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            owner = match.group(1)
            repo = match.group(2).replace(".git", "")
            path = match.group(3) if len(match.groups()) > 2 else None
            return owner, repo, path

    raise ValueError(f"Invalid GitHub URL: {url}")


def _get_github_headers() -> dict[str, str]:
    """Get headers for GitHub API requests."""
    headers = {
        "Accept": "application/vnd.github.v3+json",
        "User-Agent": "AutoEvals-Agent",
    }

    token = os.getenv("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    return headers


@tool
def get_repository_info(
    repo_url: str,
) -> RepositoryInfo:
    """Get information about a GitHub repository.

    Args:
        repo_url: GitHub repository URL

    Returns:
        RepositoryInfo with repository details
    """
    logger.info(f"Getting repository info for: {repo_url}")

    try:
        owner, repo, _ = _parse_github_url(repo_url)
    except ValueError as e:
        logger.error(f"Failed to parse URL: {e}")
        return RepositoryInfo(
            owner="unknown",
            name="unknown",
            full_name="unknown/unknown",
        )

    api_url = f"{GITHUB_API_BASE}/repos/{owner}/{repo}"

    try:
        with httpx.Client(timeout=30.0) as client:
            response = client.get(api_url, headers=_get_github_headers())
            response.raise_for_status()
            data = response.json()

            return RepositoryInfo(
                owner=data.get("owner", {}).get("login", owner),
                name=data.get("name", repo),
                full_name=data.get("full_name", f"{owner}/{repo}"),
                description=data.get("description"),
                default_branch=data.get("default_branch", DEFAULT_BRANCH),
                language=data.get("language"),
                stars=data.get("stargazers_count", 0),
                forks=data.get("forks_count", 0),
                topics=data.get("topics", []),
                clone_url=data.get("clone_url", ""),
                has_readme=True,
            )
    except httpx.HTTPError as e:
        logger.error(f"Failed to get repository info: {e}")
        return RepositoryInfo(
            owner=owner,
            name=repo,
            full_name=f"{owner}/{repo}",
        )


@tool
def get_file_from_github(
    repo_url: str,
    file_path: str,
    branch: Optional[str] = None,
) -> FileContent:
    """Get a file's content from a GitHub repository.

    Args:
        repo_url: GitHub repository URL
        file_path: Path to the file within the repository
        branch: Branch to get the file from (defaults to main)

    Returns:
        FileContent with the file's content
    """
    logger.info(f"Getting file {file_path} from {repo_url}")

    try:
        owner, repo, _ = _parse_github_url(repo_url)
    except ValueError as e:
        logger.error(f"Failed to parse URL: {e}")
        return FileContent(
            path=file_path,
            content=f"Error: {e}",
            size=0,
            sha="",
        )

    branch = branch or DEFAULT_BRANCH
    raw_url = f"{GITHUB_RAW_BASE}/{owner}/{repo}/{branch}/{file_path}"

    try:
        with httpx.Client(timeout=30.0) as client:
            response = client.get(raw_url, headers=_get_github_headers())
            response.raise_for_status()

            content = response.text
            return FileContent(
                path=file_path,
                content=content,
                size=len(content),
                sha="",
            )
    except httpx.HTTPError as e:
        logger.error(f"Failed to get file: {e}")
        return FileContent(
            path=file_path,
            content=f"Error fetching file: {e}",
            size=0,
            sha="",
        )


@tool
def clone_repository(
    repo_url: str,
    target_dir: Optional[str] = None,
) -> str:
    """Clone a GitHub repository to a local directory.

    Args:
        repo_url: GitHub repository URL
        target_dir: Optional target directory (creates temp dir if not specified)

    Returns:
        Path to the cloned repository
    """
    logger.info(f"Cloning repository: {repo_url}")

    try:
        import git
    except ImportError:
        logger.error("GitPython not installed")
        return "Error: GitPython not installed. Run: pip install gitpython"

    try:
        owner, repo, _ = _parse_github_url(repo_url)
    except ValueError as e:
        logger.error(f"Failed to parse URL: {e}")
        return f"Error: {e}"

    if target_dir is None:
        target_dir = tempfile.mkdtemp(prefix=f"autoevals_{repo}_")

    clone_url = f"https://github.com/{owner}/{repo}.git"

    try:
        logger.info(f"Cloning to {target_dir}")
        git.Repo.clone_from(clone_url, target_dir, depth=1)
        logger.info(f"Successfully cloned to {target_dir}")
        return target_dir
    except git.GitCommandError as e:
        logger.error(f"Failed to clone: {e}")
        return f"Error cloning repository: {e}"


@tool
def list_repository_files(
    repo_url: str,
    path: str = "",
    branch: Optional[str] = None,
) -> str:
    """List files in a GitHub repository directory.

    Args:
        repo_url: GitHub repository URL
        path: Path within the repository to list
        branch: Branch to list from (defaults to main)

    Returns:
        JSON string containing list of file/directory entries
    """
    logger.info(f"Listing files in {repo_url}/{path}")

    try:
        owner, repo, _ = _parse_github_url(repo_url)
    except ValueError as e:
        logger.error(f"Failed to parse URL: {e}")
        return json.dumps([])

    branch = branch or DEFAULT_BRANCH
    api_url = f"{GITHUB_API_BASE}/repos/{owner}/{repo}/contents/{path}"

    if branch != DEFAULT_BRANCH:
        api_url += f"?ref={branch}"

    try:
        with httpx.Client(timeout=30.0) as client:
            response = client.get(api_url, headers=_get_github_headers())
            response.raise_for_status()
            data = response.json()

            if isinstance(data, list):
                files = [
                    {
                        "name": item.get("name"),
                        "path": item.get("path"),
                        "type": item.get("type"),
                        "size": item.get("size", 0),
                    }
                    for item in data
                ]
                return json.dumps(files, indent=2)
            else:
                single_file = {
                    "name": data.get("name"),
                    "path": data.get("path"),
                    "type": data.get("type"),
                    "size": data.get("size", 0),
                }
                return json.dumps([single_file], indent=2)
    except httpx.HTTPError as e:
        logger.error(f"Failed to list files: {e}")
        return json.dumps([])
