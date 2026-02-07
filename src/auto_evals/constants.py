"""Constants and configuration for Auto-Evals."""


class ModelConfig:
    """Configuration for LLM models."""

    DEFAULT_MODEL: str = "claude-sonnet-4-20250514"
    GRADER_MODEL: str = "claude-sonnet-4-20250514"
    MAX_TOKENS: int = 4096
    TEMPERATURE: float = 0.0


class AgentConfig:
    """Configuration for agent behavior."""

    MAX_ITERATIONS: int = 15
    RESEARCH_TIMEOUT_SECONDS: int = 300
    EVAL_DESIGN_TIMEOUT_SECONDS: int = 600


class FileConfig:
    """Configuration for file operations."""

    MAX_FILE_SIZE_BYTES: int = 1_000_000
    SUPPORTED_EXTENSIONS: frozenset[str] = frozenset({
        ".py",
        ".js",
        ".ts",
        ".jsx",
        ".tsx",
        ".go",
        ".rs",
        ".java",
    })


class GitHubConfig:
    """Configuration for GitHub operations."""

    API_BASE: str = "https://api.github.com"
    RAW_BASE: str = "https://raw.githubusercontent.com"
    DEFAULT_BRANCH: str = "main"
    REQUEST_TIMEOUT_SECONDS: float = 30.0


class EvalConfig:
    """Configuration for evaluation generation."""

    MIN_EVAL_CASES: int = 20
    MAX_EVAL_CASES: int = 50
    DEFAULT_NUM_TRIALS: int = 3
    DEFAULT_TIMEOUT_SECONDS: int = 300
    PASS_THRESHOLD: float = 0.7


class PatternRegexes:
    """Regex patterns for code analysis."""

    ERROR_HANDLING: str = r"(try:|except\s+\w+:|raise\s+\w+|\.error\()"
    ASYNC_PATTERNS: str = r"(async\s+def|await\s+|asyncio\.|aiohttp)"
    DECORATORS: str = r"@\w+(\.\w+)*(\([^)]*\))?"
    STATE_MANAGEMENT: str = r"(state\[|\.state\.|State\(|StateGraph|MessagesState)"
    TOOL_DEFINITIONS: str = r"(@tool|def\s+\w+.*->|Tool\(|BaseTool)"
    LLM_CALLS: str = r"(\.invoke\(|\.ainvoke\(|ChatModel|\.chat\(|completion)"
    AGENT_PATTERNS: str = r"(Agent\(|create_.*agent|AgentExecutor|ReAct)"
