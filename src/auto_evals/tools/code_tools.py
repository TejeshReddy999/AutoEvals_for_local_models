"""Tools for code analysis and file operations."""

import ast
import logging
import os
import re
from pathlib import Path
from typing import (
    Any,
    Optional,
)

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


# Constants
MAX_FILE_SIZE_BYTES: int = 1_000_000
MAX_FILES_TO_LIST: int = 500  # Prevent context overflow
SUPPORTED_EXTENSIONS: set[str] = {".py", ".js", ".ts", ".jsx", ".tsx", ".go", ".rs", ".java"}

# Directories to exclude from file listing (common large/irrelevant directories)
EXCLUDED_DIRECTORIES: set[str] = {
    "node_modules",
    ".git",
    "__pycache__",
    ".venv",
    "venv",
    ".env",
    "env",
    "dist",
    "build",
    ".next",
    ".nuxt",
    "coverage",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".tox",
    "eggs",
    ".eggs",
    "*.egg-info",
    "vendor",
    "bower_components",
    ".cache",
    ".parcel-cache",
    "target",  # Rust/Java build output
    "out",
    ".idea",
    ".vscode",
    ".DS_Store",
}


class FileInfo(BaseModel):
    """Information about a file."""

    path: str
    name: str
    extension: str
    size_bytes: int
    is_directory: bool


class CodeStructure(BaseModel):
    """Analyzed code structure."""

    file_path: str
    classes: list[dict[str, Any]] = Field(default_factory=list)
    functions: list[dict[str, Any]] = Field(default_factory=list)
    imports: list[str] = Field(default_factory=list)
    global_variables: list[str] = Field(default_factory=list)
    decorators_used: list[str] = Field(default_factory=list)
    complexity_estimate: str = "unknown"


class PatternMatch(BaseModel):
    """A matched code pattern."""

    pattern_name: str
    file_path: str
    line_number: int
    code_snippet: str
    confidence: float


def _is_safe_path(
    base_path: str,
    target_path: str,
) -> bool:
    """Check if target path is within base path to prevent directory traversal."""
    base = Path(base_path).resolve()
    target = Path(target_path).resolve()
    return str(target).startswith(str(base))


def _get_python_structure(
    file_path: str,
    content: str,
) -> CodeStructure:
    """Parse Python file and extract structure."""
    structure = CodeStructure(file_path=file_path)

    try:
        tree = ast.parse(content)

        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                methods = [
                    n.name for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                ]
                structure.classes.append({
                    "name": node.name,
                    "line": node.lineno,
                    "methods": methods,
                    "decorators": [_get_decorator_name(d) for d in node.decorator_list],
                })

            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                # Check if this function is a method inside a class
                # We need to verify parent.body is a list before using 'in' operator
                # because some AST nodes (like Subscript for type annotations) have
                # a body attribute that is not iterable
                parent_body = None
                if not any(
                    isinstance(parent, ast.ClassDef)
                    for parent in ast.walk(tree)
                    if hasattr(parent, "body")
                    and isinstance((parent_body := getattr(parent, "body", None)), list)
                    and node in parent_body
                ):
                    structure.functions.append({
                        "name": node.name,
                        "line": node.lineno,
                        "args": [arg.arg for arg in node.args.args],
                        "is_async": isinstance(node, ast.AsyncFunctionDef),
                        "decorators": [_get_decorator_name(d) for d in node.decorator_list],
                    })
                    structure.decorators_used.extend(
                        _get_decorator_name(d) for d in node.decorator_list
                    )

            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                if isinstance(node, ast.Import):
                    structure.imports.extend(alias.name for alias in node.names)
                else:
                    module = node.module or ""
                    structure.imports.extend(
                        f"{module}.{alias.name}" if module else alias.name
                        for alias in node.names
                    )

        num_classes = len(structure.classes)
        num_functions = len(structure.functions)
        if num_classes > 10 or num_functions > 20:
            structure.complexity_estimate = "high"
        elif num_classes > 5 or num_functions > 10:
            structure.complexity_estimate = "medium"
        else:
            structure.complexity_estimate = "low"

    except SyntaxError as e:
        logger.warning(f"Failed to parse {file_path}: {e}")

    return structure


def _get_decorator_name(decorator: ast.expr) -> str:
    """Extract decorator name from AST node."""
    if isinstance(decorator, ast.Name):
        return decorator.id
    elif isinstance(decorator, ast.Attribute):
        return decorator.attr
    elif isinstance(decorator, ast.Call):
        return _get_decorator_name(decorator.func)
    return "unknown"


def _should_exclude_path(path: Path) -> bool:
    """Check if a path should be excluded from file listing.

    Args:
        path: Path to check

    Returns:
        True if path should be excluded
    """
    # Check each part of the path against excluded directories
    for part in path.parts:
        if part in EXCLUDED_DIRECTORIES:
            return True
        # Handle patterns like *.egg-info
        if part.endswith(".egg-info"):
            return True
    return False


@tool
def list_files(
    directory: str,
    extensions: Optional[list[str]] = None,
    recursive: bool = True,
    max_files: Optional[int] = None,
    exclude_dirs: Optional[list[str]] = None,
) -> list[FileInfo]:
    """List files in a directory with smart filtering.

    Automatically excludes common large directories (node_modules, .git, __pycache__,
    venv, dist, build, etc.) to prevent context overflow.

    Args:
        directory: Path to the directory to list
        extensions: Optional list of file extensions to filter (e.g., [".py", ".js"])
        recursive: Whether to search recursively
        max_files: Maximum number of files to return (default: 500)
        exclude_dirs: Additional directories to exclude

    Returns:
        List of FileInfo objects for matching files (limited to prevent context overflow)
    """
    logger.info(f"Listing files in {directory}, extensions={extensions}, recursive={recursive}")

    if not os.path.isdir(directory):
        logger.error(f"Directory not found: {directory}")
        return []

    # Use default max_files if not specified
    limit = max_files or MAX_FILES_TO_LIST

    # Combine default exclusions with any additional ones
    extra_exclusions = set(exclude_dirs or [])

    results: list[FileInfo] = []
    base_path = Path(directory).resolve()

    if recursive:
        paths = base_path.rglob("*")
    else:
        paths = base_path.glob("*")

    for path in paths:
        # Check if we've hit the limit
        if len(results) >= limit:
            logger.warning(
                f"Reached file limit ({limit}). Truncating results. "
                f"Use extensions filter or exclude_dirs to narrow search."
            )
            break

        # Skip hidden files
        if path.name.startswith("."):
            continue

        # Skip excluded directories
        if _should_exclude_path(path):
            continue

        # Check extra exclusions
        if any(excl in path.parts for excl in extra_exclusions):
            continue

        # Filter by extension if specified
        if extensions and path.suffix not in extensions:
            continue

        try:
            stat = path.stat()
            results.append(FileInfo(
                path=str(path),
                name=path.name,
                extension=path.suffix,
                size_bytes=stat.st_size,
                is_directory=path.is_dir(),
            ))
        except OSError as e:
            logger.warning(f"Failed to stat {path}: {e}")

    logger.info(f"Found {len(results)} files (limit: {limit})")
    return results


@tool
def read_file(
    file_path: str,
    max_lines: Optional[int] = None,
) -> str:
    """Read contents of a file.

    Args:
        file_path: Path to the file to read
        max_lines: Optional maximum number of lines to read

    Returns:
        File contents as string
    """
    logger.info(f"Reading file: {file_path}")

    path = Path(file_path)
    if not path.exists():
        return f"Error: File not found: {file_path}"

    if path.stat().st_size > MAX_FILE_SIZE_BYTES:
        return f"Error: File too large (>{MAX_FILE_SIZE_BYTES} bytes)"

    try:
        with open(path, encoding="utf-8") as f:
            if max_lines:
                lines = []
                for i, line in enumerate(f):
                    if i >= max_lines:
                        break
                    lines.append(line)
                return "".join(lines)
            return f.read()
    except Exception as e:
        logger.error(f"Failed to read {file_path}: {e}")
        return f"Error reading file: {e}"


@tool
def analyze_code_structure(
    file_path: str,
) -> CodeStructure:
    """Analyze the structure of a code file.

    Args:
        file_path: Path to the code file to analyze

    Returns:
        CodeStructure with classes, functions, imports, etc.
    """
    logger.info(f"Analyzing code structure: {file_path}")

    path = Path(file_path)
    if not path.exists():
        return CodeStructure(file_path=file_path)

    try:
        content = path.read_text(encoding="utf-8")
    except Exception as e:
        logger.error(f"Failed to read {file_path}: {e}")
        return CodeStructure(file_path=file_path)

    if path.suffix == ".py":
        return _get_python_structure(file_path, content)

    return CodeStructure(file_path=file_path)


@tool
def search_code(
    directory: str,
    pattern: str,
    file_extensions: Optional[list[str]] = None,
) -> list[dict[str, Any]]:
    """Search for a pattern in code files.

    Args:
        directory: Directory to search in
        pattern: Regex pattern to search for
        file_extensions: Optional list of extensions to search

    Returns:
        List of matches with file path, line number, and content
    """
    logger.info(f"Searching for pattern '{pattern}' in {directory}")

    if not os.path.isdir(directory):
        logger.error(f"Directory not found: {directory}")
        return []

    extensions = file_extensions or list(SUPPORTED_EXTENSIONS)
    results: list[dict[str, Any]] = []

    try:
        compiled_pattern = re.compile(pattern, re.IGNORECASE)
    except re.error as e:
        logger.error(f"Invalid regex pattern: {e}")
        return []

    base_path = Path(directory)
    for path in base_path.rglob("*"):
        if path.suffix not in extensions:
            continue

        if path.name.startswith("."):
            continue

        try:
            content = path.read_text(encoding="utf-8", errors="ignore")
            for line_num, line in enumerate(content.splitlines(), 1):
                if compiled_pattern.search(line):
                    results.append({
                        "file": str(path),
                        "line": line_num,
                        "content": line.strip()[:200],
                    })
        except Exception as e:
            logger.warning(f"Failed to search {path}: {e}")

    logger.info(f"Found {len(results)} matches")
    return results[:100]


@tool
def find_patterns(
    directory: str,
    pattern_type: str,
) -> list[PatternMatch]:
    """Find common code patterns in a codebase.

    Args:
        directory: Directory to analyze
        pattern_type: Type of pattern to find (e.g., "error_handling", "async",
                     "decorators", "state_management", "tool_definitions")

    Returns:
        List of PatternMatch objects
    """
    logger.info(f"Finding {pattern_type} patterns in {directory}")

    pattern_regexes = {
        "error_handling": r"(try:|except\s+\w+:|raise\s+\w+|\.error\()",
        "async": r"(async\s+def|await\s+|asyncio\.|aiohttp)",
        "decorators": r"@\w+(\.\w+)*(\([^)]*\))?",
        "state_management": r"(state\[|\.state\.|State\(|StateGraph|MessagesState)",
        "tool_definitions": r"(@tool|def\s+\w+.*->|Tool\(|BaseTool)",
        "llm_calls": r"(\.invoke\(|\.ainvoke\(|ChatModel|\.chat\(|completion)",
        "agent_patterns": r"(Agent\(|create_.*agent|AgentExecutor|ReAct)",
    }

    if pattern_type not in pattern_regexes:
        logger.warning(f"Unknown pattern type: {pattern_type}")
        return []

    regex = pattern_regexes[pattern_type]
    results: list[PatternMatch] = []

    base_path = Path(directory)
    for path in base_path.rglob("*.py"):
        if path.name.startswith("."):
            continue

        try:
            content = path.read_text(encoding="utf-8", errors="ignore")
            for line_num, line in enumerate(content.splitlines(), 1):
                matches = re.findall(regex, line)
                if matches:
                    results.append(PatternMatch(
                        pattern_name=pattern_type,
                        file_path=str(path),
                        line_number=line_num,
                        code_snippet=line.strip()[:150],
                        confidence=0.8,
                    ))
        except Exception as e:
            logger.warning(f"Failed to analyze {path}: {e}")

    logger.info(f"Found {len(results)} {pattern_type} patterns")
    return results[:50]
