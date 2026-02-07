"""Code execution in sandboxed environments."""

import ast
import io
import logging
import tempfile
import traceback
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from typing import (
    Any,
    Callable,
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


# Execution limits
MAX_EXECUTION_TIME_SECONDS: int = 30
MAX_OUTPUT_SIZE: int = 100000
ALLOWED_IMPORTS: set[str] = {
    "ast",
    "collections",
    "dataclasses",
    "datetime",
    "enum",
    "functools",
    "hashlib",
    "io",
    "itertools",
    "json",
    "math",
    "operator",
    "os.path",
    "pathlib",
    "random",
    "re",
    "statistics",
    "string",
    "textwrap",
    "typing",
    "uuid",
}


class ExecutionResult(BaseModel):
    """Result from code execution."""

    success: bool = Field(..., description="Whether execution succeeded")
    output: str = Field(default="", description="Stdout output")
    error: str = Field(default="", description="Error message if failed")
    return_value: Optional[Any] = Field(default=None, description="Return value if any")
    execution_time_ms: float = Field(default=0.0, description="Execution time in milliseconds")


class CodeExecutor:
    """Execute Python code in a restricted environment.

    This executor provides a sandboxed environment for running
    agent-generated code safely. It restricts available imports
    and captures output.
    """

    def __init__(
        self,
        allowed_imports: Optional[set[str]] = None,
        working_dir: Optional[str] = None,
        timeout_seconds: int = MAX_EXECUTION_TIME_SECONDS,
    ) -> None:
        """Initialize the code executor.

        Args:
            allowed_imports: Set of allowed module names
            working_dir: Working directory for execution
            timeout_seconds: Maximum execution time
        """
        self.allowed_imports = allowed_imports or ALLOWED_IMPORTS
        self.working_dir = working_dir or tempfile.mkdtemp(prefix="autoevals_sandbox_")
        self.timeout_seconds = timeout_seconds
        self._globals: dict[str, Any] = {}
        self._locals: dict[str, Any] = {}

        self._setup_environment()

    def _setup_environment(self) -> None:
        """Setup the execution environment with safe builtins."""
        safe_builtins = {
            "abs": abs,
            "all": all,
            "any": any,
            "bool": bool,
            "bytes": bytes,
            "callable": callable,
            "chr": chr,
            "dict": dict,
            "dir": dir,
            "divmod": divmod,
            "enumerate": enumerate,
            "filter": filter,
            "float": float,
            "format": format,
            "frozenset": frozenset,
            "getattr": getattr,
            "hasattr": hasattr,
            "hash": hash,
            "hex": hex,
            "id": id,
            "int": int,
            "isinstance": isinstance,
            "issubclass": issubclass,
            "iter": iter,
            "len": len,
            "list": list,
            "map": map,
            "max": max,
            "min": min,
            "next": next,
            "oct": oct,
            "ord": ord,
            "pow": pow,
            "print": print,
            "range": range,
            "repr": repr,
            "reversed": reversed,
            "round": round,
            "set": set,
            "slice": slice,
            "sorted": sorted,
            "str": str,
            "sum": sum,
            "tuple": tuple,
            "type": type,
            "zip": zip,
            "__import__": self._safe_import,
        }

        self._globals = {"__builtins__": safe_builtins}
        self._locals = {}

    def _safe_import(
        self,
        name: str,
        globals_dict: Optional[dict] = None,
        locals_dict: Optional[dict] = None,
        fromlist: tuple = (),
        level: int = 0,
    ) -> Any:
        """Restricted import that only allows safe modules.

        Args:
            name: Module name to import
            globals_dict: Global namespace
            locals_dict: Local namespace
            fromlist: List of names to import from module
            level: Relative import level

        Returns:
            Imported module

        Raises:
            ImportError: If module is not in allowed list
        """
        base_module = name.split(".")[0]
        if base_module not in self.allowed_imports and name not in self.allowed_imports:
            raise ImportError(
                f"Import of '{name}' is not allowed. "
                f"Allowed modules: {sorted(self.allowed_imports)}"
            )
        return __import__(name, globals_dict, locals_dict, fromlist, level)

    def _validate_code(self, code: str) -> tuple[bool, str]:
        """Validate code for safety before execution.

        Args:
            code: Python code to validate

        Returns:
            Tuple of (is_valid, error_message)
        """
        try:
            tree = ast.parse(code)
        except SyntaxError as e:
            return False, f"Syntax error: {e}"

        dangerous_patterns = []

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    base = alias.name.split(".")[0]
                    if base not in self.allowed_imports:
                        dangerous_patterns.append(f"Disallowed import: {alias.name}")

            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    base = node.module.split(".")[0]
                    if base not in self.allowed_imports:
                        dangerous_patterns.append(f"Disallowed import: {node.module}")

            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name):
                    if node.func.id in ["eval", "exec", "compile", "open", "__import__"]:
                        dangerous_patterns.append(f"Dangerous function: {node.func.id}")
                elif isinstance(node.func, ast.Attribute):
                    if node.func.attr in ["system", "popen", "spawn"]:
                        dangerous_patterns.append(f"Dangerous method: {node.func.attr}")

        if dangerous_patterns:
            return False, "Security violations: " + ", ".join(dangerous_patterns)

        return True, ""

    def execute(
        self,
        code: str,
        context: Optional[dict[str, Any]] = None,
    ) -> ExecutionResult:
        """Execute Python code in the sandbox.

        Args:
            code: Python code to execute
            context: Optional variables to inject into execution context

        Returns:
            ExecutionResult with output and status
        """
        import time

        is_valid, error = self._validate_code(code)
        if not is_valid:
            return ExecutionResult(success=False, error=error)

        if context:
            self._locals.update(context)

        stdout_capture = io.StringIO()
        stderr_capture = io.StringIO()
        return_value = None

        start_time = time.time()

        try:
            with redirect_stdout(stdout_capture), redirect_stderr(stderr_capture):
                exec_result = exec(code, self._globals, self._locals)

                if "__result__" in self._locals:
                    return_value = self._locals["__result__"]
                elif exec_result is not None:
                    return_value = exec_result

            execution_time = (time.time() - start_time) * 1000

            output = stdout_capture.getvalue()
            if len(output) > MAX_OUTPUT_SIZE:
                output = output[:MAX_OUTPUT_SIZE] + "\n... (output truncated)"

            return ExecutionResult(
                success=True,
                output=output,
                error=stderr_capture.getvalue(),
                return_value=return_value,
                execution_time_ms=execution_time,
            )

        except Exception as e:
            execution_time = (time.time() - start_time) * 1000
            error_msg = f"{type(e).__name__}: {e}\n{traceback.format_exc()}"

            return ExecutionResult(
                success=False,
                output=stdout_capture.getvalue(),
                error=error_msg,
                execution_time_ms=execution_time,
            )

    def execute_file(
        self,
        file_path: str,
        context: Optional[dict[str, Any]] = None,
    ) -> ExecutionResult:
        """Execute a Python file in the sandbox.

        Args:
            file_path: Path to Python file
            context: Optional variables to inject

        Returns:
            ExecutionResult
        """
        path = Path(file_path)
        if not path.exists():
            return ExecutionResult(success=False, error=f"File not found: {file_path}")

        if not path.suffix == ".py":
            return ExecutionResult(success=False, error="Only .py files can be executed")

        try:
            code = path.read_text()
            return self.execute(code, context)
        except Exception as e:
            return ExecutionResult(success=False, error=f"Failed to read file: {e}")

    def reset(self) -> None:
        """Reset the execution environment."""
        self._setup_environment()


def create_sandbox_tools(
    executor: Optional[CodeExecutor] = None,
) -> list[Callable]:
    """Create sandbox tools for agent use.

    Args:
        executor: Optional pre-configured executor

    Returns:
        List of tool functions
    """
    _executor = executor or CodeExecutor()

    @tool
    def execute_python(
        code: str,
        description: str = "",
    ) -> str:
        """Execute Python code in a sandboxed environment.

        The code runs in an isolated environment with restricted imports.
        Only safe modules (json, re, pathlib, collections, etc.) are available.

        Args:
            code: Python code to execute
            description: Optional description of what the code does

        Returns:
            Execution result as JSON string
        """
        logger.info(f"Executing code: {description or 'unnamed'}")
        result = _executor.execute(code)
        return result.model_dump_json(indent=2)

    @tool
    def analyze_python_code(
        code: str,
    ) -> str:
        """Analyze Python code structure without executing it.

        Parses the code and extracts:
        - Function definitions
        - Class definitions
        - Import statements
        - Potential issues

        Args:
            code: Python code to analyze

        Returns:
            Analysis result as JSON string
        """
        import json

        try:
            tree = ast.parse(code)
        except SyntaxError as e:
            return json.dumps({"error": f"Syntax error: {e}"})

        analysis = {
            "functions": [],
            "classes": [],
            "imports": [],
            "issues": [],
        }

        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                analysis["functions"].append({
                    "name": node.name,
                    "args": [arg.arg for arg in node.args.args],
                    "line": node.lineno,
                })
            elif isinstance(node, ast.ClassDef):
                analysis["classes"].append({
                    "name": node.name,
                    "bases": [getattr(b, "id", str(b)) for b in node.bases],
                    "line": node.lineno,
                })
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    analysis["imports"].append(alias.name)
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    analysis["imports"].append(node.module)

        return json.dumps(analysis, indent=2)

    @tool
    def run_analysis_script(
        script_name: str,
        target_path: str,
    ) -> str:
        """Run a predefined analysis script on a target path.

        Available scripts:
        - discover_structure: Map project file structure
        - analyze_dependencies: Find import dependencies
        - detect_patterns: Detect code patterns

        Args:
            script_name: Name of the analysis script to run
            target_path: Path to analyze

        Returns:
            Analysis results as JSON string
        """
        scripts = {
            "discover_structure": '''
import json
from pathlib import Path

def discover_structure(root_path):
    structure = {"directories": [], "files_by_type": {}, "entry_points": []}
    for path in Path(root_path).rglob("*"):
        if path.is_file() and not any(p.startswith(".") for p in path.parts):
            ext = path.suffix
            structure["files_by_type"].setdefault(ext, []).append(str(path))
            if path.name in ["main.py", "__main__.py", "app.py"]:
                structure["entry_points"].append(str(path))
    return structure

__result__ = discover_structure("{target_path}")
''',
            "analyze_dependencies": '''
import ast
import json
from pathlib import Path

def analyze_deps(file_path):
    deps = {"stdlib": [], "third_party": [], "internal": []}
    try:
        with open(file_path) as f:
            tree = ast.parse(f.read())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    deps["third_party"].append(alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module:
                deps["third_party"].append(node.module)
    except:
        pass
    return deps

__result__ = analyze_deps("{target_path}")
''',
            "detect_patterns": '''
import re
import json
from pathlib import Path

PATTERNS = {
    "error_handling": r"(try:|except\\s+\\w+:|raise\\s+\\w+)",
    "async": r"(async\\s+def|await\\s+)",
    "tool_decorator": r"@tool",
}

def detect_patterns(root_path):
    results = []
    for path in Path(root_path).rglob("*.py"):
        if any(p.startswith(".") for p in path.parts):
            continue
        try:
            content = path.read_text()
            for name, pattern in PATTERNS.items():
                matches = re.findall(pattern, content)
                if matches:
                    results.append({"file": str(path), "pattern": name, "count": len(matches)})
        except:
            pass
    return results

__result__ = detect_patterns("{target_path}")
''',
        }

        if script_name not in scripts:
            return f'{{"error": "Unknown script: {script_name}. Available: {list(scripts.keys())}"}}'

        code = scripts[script_name].format(target_path=target_path)
        result = _executor.execute(code)

        if result.success and result.return_value is not None:
            import json
            return json.dumps(result.return_value, indent=2, default=str)
        elif result.success:
            return result.output
        else:
            return f'{{"error": "{result.error}"}}'

    return [execute_python, analyze_python_code, run_analysis_script]
