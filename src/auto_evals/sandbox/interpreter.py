"""Python code interpreter for agent code execution."""

import json
import logging
from dataclasses import dataclass
from typing import (
    Any,
    Callable,
    Optional,
)

from langchain_core.tools import tool

from auto_evals.sandbox.executor import (
    CodeExecutor,
    ExecutionResult,
)


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)


@dataclass
class InterpreterSession:
    """Maintains state across code interpreter calls."""

    executor: CodeExecutor
    variables: dict[str, Any]
    history: list[str]


class PythonInterpreter:
    """Interactive Python interpreter for agents.

    Provides a REPL-like interface for agents to execute code,
    maintaining state across calls within a session.
    """

    def __init__(
        self,
        working_dir: Optional[str] = None,
        preload_modules: Optional[list[str]] = None,
    ) -> None:
        """Initialize the interpreter.

        Args:
            working_dir: Working directory for file operations
            preload_modules: Modules to import at startup
        """
        self.executor = CodeExecutor(working_dir=working_dir)
        self.variables: dict[str, Any] = {}
        self.history: list[str] = []

        if preload_modules:
            self._preload(preload_modules)

    def _preload(self, modules: list[str]) -> None:
        """Preload common modules."""
        for module in modules:
            if module in self.executor.allowed_imports:
                code = f"import {module}"
                self.executor.execute(code)

    def run(
        self,
        code: str,
        capture_vars: Optional[list[str]] = None,
    ) -> ExecutionResult:
        """Run code in the interpreter.

        Args:
            code: Python code to execute
            capture_vars: Variable names to capture after execution

        Returns:
            ExecutionResult with output and captured variables
        """
        self.history.append(code)
        result = self.executor.execute(code, context=self.variables)

        if result.success and capture_vars:
            for var in capture_vars:
                if var in self.executor._locals:
                    self.variables[var] = self.executor._locals[var]

        return result

    def get_variable(self, name: str) -> Any:
        """Get a variable from the interpreter session."""
        return self.variables.get(name) or self.executor._locals.get(name)

    def set_variable(self, name: str, value: Any) -> None:
        """Set a variable in the interpreter session."""
        self.variables[name] = value

    def reset(self) -> None:
        """Reset the interpreter session."""
        self.executor.reset()
        self.variables.clear()
        self.history.clear()


_default_interpreter: Optional[PythonInterpreter] = None


def _get_interpreter() -> PythonInterpreter:
    """Get or create the default interpreter."""
    global _default_interpreter
    if _default_interpreter is None:
        _default_interpreter = PythonInterpreter(
            preload_modules=["json", "re", "pathlib", "collections"]
        )
    return _default_interpreter


@tool
def run_python_code(
    code: str,
    description: Optional[str] = None,
) -> str:
    """Execute Python code and return the result.

    This tool runs Python code in a sandboxed environment.
    Variables persist across calls within the same session.

    Available imports: json, re, pathlib, collections, ast, typing,
    dataclasses, datetime, itertools, functools, math, statistics

    Args:
        code: Python code to execute
        description: Optional description of what the code does

    Returns:
        JSON with execution result, output, and any errors

    Example:
        >>> run_python_code("x = [1, 2, 3]; print(sum(x))")
        {"success": true, "output": "6\\n", "error": ""}
    """
    logger.info(f"Running code: {description or 'unnamed snippet'}")
    interpreter = _get_interpreter()
    result = interpreter.run(code)

    return json.dumps({
        "success": result.success,
        "output": result.output,
        "error": result.error,
        "execution_time_ms": result.execution_time_ms,
    }, indent=2)


@tool
def run_code_analysis(
    target_path: str,
    analysis_type: str = "structure",
) -> str:
    """Run automated code analysis on a target path.

    Analysis types:
    - structure: Extract classes, functions, imports
    - patterns: Detect code patterns (error handling, async, etc.)
    - dependencies: Map import dependencies
    - complexity: Estimate code complexity

    Args:
        target_path: Path to file or directory to analyze
        analysis_type: Type of analysis to perform

    Returns:
        JSON with analysis results
    """
    interpreter = _get_interpreter()

    analysis_code = {
        "structure": f'''
import ast
import json
from pathlib import Path

def analyze_structure(path):
    results = []
    target = Path("{target_path}")

    if target.is_file():
        files = [target]
    else:
        files = list(target.rglob("*.py"))

    for file_path in files[:20]:  # Limit to 20 files
        if any(p.startswith(".") for p in file_path.parts):
            continue
        try:
            content = file_path.read_text()
            tree = ast.parse(content)

            file_info = {{"file": str(file_path), "classes": [], "functions": [], "imports": []}}

            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef):
                    file_info["classes"].append({{"name": node.name, "line": node.lineno}})
                elif isinstance(node, ast.FunctionDef):
                    file_info["functions"].append({{
                        "name": node.name,
                        "line": node.lineno,
                        "args": [a.arg for a in node.args.args]
                    }})
                elif isinstance(node, ast.Import):
                    file_info["imports"].extend(a.name for a in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    file_info["imports"].append(node.module)

            results.append(file_info)
        except Exception as e:
            results.append({{"file": str(file_path), "error": str(e)}})

    return results

__result__ = analyze_structure("{target_path}")
''',
        "patterns": f'''
import re
import json
from pathlib import Path

PATTERNS = {{
    "error_handling": {{
        "try_except": r"try:\\s*\\n",
        "bare_except": r"except\\s*:",
        "specific_except": r"except\\s+\\w+Error",
        "raise": r"raise\\s+\\w+"
    }},
    "async": {{
        "async_def": r"async\\s+def",
        "await": r"await\\s+",
        "asyncio": r"asyncio\\."
    }},
    "tools": {{
        "tool_decorator": r"@tool",
        "langchain_tool": r"from\\s+langchain.*tool"
    }},
    "state": {{
        "state_graph": r"StateGraph",
        "global_var": r"^[A-Z_]+\\s*="
    }}
}}

def detect_patterns(root_path):
    results = {{"by_category": {{}}, "by_file": []}}
    target = Path("{target_path}")

    if target.is_file():
        files = [target]
    else:
        files = list(target.rglob("*.py"))

    for file_path in files[:20]:
        if any(p.startswith(".") for p in file_path.parts):
            continue
        try:
            content = file_path.read_text()
            file_patterns = {{"file": str(file_path), "patterns": []}}

            for category, patterns in PATTERNS.items():
                for name, pattern in patterns.items():
                    matches = re.findall(pattern, content, re.MULTILINE)
                    if matches:
                        file_patterns["patterns"].append({{
                            "category": category,
                            "pattern": name,
                            "count": len(matches)
                        }})
                        results["by_category"].setdefault(category, {{}})
                        results["by_category"][category][name] = \\
                            results["by_category"][category].get(name, 0) + len(matches)

            if file_patterns["patterns"]:
                results["by_file"].append(file_patterns)

        except Exception as e:
            pass

    return results

__result__ = detect_patterns("{target_path}")
''',
        "dependencies": f'''
import ast
import json
from pathlib import Path
from collections import defaultdict

STDLIB_MODULES = {{
    "os", "sys", "re", "json", "logging", "pathlib", "typing",
    "collections", "functools", "itertools", "datetime", "time",
    "math", "random", "hashlib", "base64", "copy", "io", "abc"
}}

def analyze_dependencies(root_path):
    results = {{"internal": defaultdict(list), "external": defaultdict(list), "stdlib": defaultdict(list)}}
    target = Path("{target_path}")

    if target.is_file():
        files = [target]
        root = target.parent
    else:
        files = list(target.rglob("*.py"))
        root = target

    internal_modules = set()
    for f in files:
        rel_path = f.relative_to(root)
        module_name = str(rel_path.with_suffix("")).replace("/", ".")
        internal_modules.add(module_name.split(".")[0])

    for file_path in files[:20]:
        if any(p.startswith(".") for p in file_path.parts):
            continue
        try:
            content = file_path.read_text()
            tree = ast.parse(content)
            file_key = str(file_path)

            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        base = alias.name.split(".")[0]
                        if base in internal_modules:
                            results["internal"][file_key].append(alias.name)
                        elif base in STDLIB_MODULES:
                            results["stdlib"][file_key].append(alias.name)
                        else:
                            results["external"][file_key].append(alias.name)

                elif isinstance(node, ast.ImportFrom) and node.module:
                    base = node.module.split(".")[0]
                    if base in internal_modules:
                        results["internal"][file_key].append(node.module)
                    elif base in STDLIB_MODULES:
                        results["stdlib"][file_key].append(node.module)
                    else:
                        results["external"][file_key].append(node.module)

        except Exception as e:
            pass

    return {{k: dict(v) for k, v in results.items()}}

__result__ = analyze_dependencies("{target_path}")
''',
        "complexity": f'''
import ast
from pathlib import Path

def calculate_complexity(root_path):
    results = {{"files": [], "summary": {{"total_lines": 0, "total_functions": 0, "total_classes": 0}}}}
    target = Path("{target_path}")

    if target.is_file():
        files = [target]
    else:
        files = list(target.rglob("*.py"))

    for file_path in files[:20]:
        if any(p.startswith(".") for p in file_path.parts):
            continue
        try:
            content = file_path.read_text()
            lines = len(content.splitlines())
            tree = ast.parse(content)

            functions = 0
            classes = 0
            max_depth = 0

            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef):
                    functions += 1
                elif isinstance(node, ast.ClassDef):
                    classes += 1

            complexity = "low"
            if functions > 20 or classes > 10 or lines > 500:
                complexity = "high"
            elif functions > 10 or classes > 5 or lines > 200:
                complexity = "medium"

            results["files"].append({{
                "file": str(file_path),
                "lines": lines,
                "functions": functions,
                "classes": classes,
                "complexity": complexity
            }})

            results["summary"]["total_lines"] += lines
            results["summary"]["total_functions"] += functions
            results["summary"]["total_classes"] += classes

        except Exception as e:
            pass

    high_complexity = sum(1 for f in results["files"] if f.get("complexity") == "high")
    results["summary"]["overall_complexity"] = \\
        "high" if high_complexity > 2 else "medium" if high_complexity > 0 else "low"

    return results

__result__ = calculate_complexity("{target_path}")
'''
    }

    if analysis_type not in analysis_code:
        return json.dumps({
            "error": f"Unknown analysis type: {analysis_type}",
            "available": list(analysis_code.keys())
        })

    result = interpreter.run(analysis_code[analysis_type])

    if result.success and result.return_value is not None:
        return json.dumps(result.return_value, indent=2, default=str)
    elif result.success:
        return result.output
    else:
        return json.dumps({"error": result.error})


@tool
def generate_grader_code(
    grader_type: str,
    requirements: str,
) -> str:
    """Generate grader code based on requirements.

    Grader types:
    - code_based: Deterministic assertions (contains, regex, json structure)
    - model_based: LLM evaluation with rubric
    - composite: Combine multiple graders

    Args:
        grader_type: Type of grader to generate
        requirements: Description of what the grader should check

    Returns:
        Generated Python code for the grader
    """
    templates = {
        "code_based": '''
from typing import Callable, List

class CodeBasedGrader:
    def __init__(self, assertions: List[Callable[[str, dict], bool]]):
        self.assertions = assertions

    def grade(self, output: str, context: dict = {{}}) -> dict:
        results = []
        for i, assertion in enumerate(self.assertions):
            try:
                passed = assertion(output, context)
                results.append({{"assertion": i, "passed": passed}})
            except Exception as e:
                results.append({{"assertion": i, "passed": False, "error": str(e)}})

        passed_count = sum(1 for r in results if r["passed"])
        return {{
            "passed": passed_count == len(self.assertions),
            "score": passed_count / len(self.assertions) if self.assertions else 0,
            "results": results
        }}

# Requirements: {requirements}
# Generated assertions:
def contains_check(text):
    def assertion(output, ctx):
        return text.lower() in output.lower()
    return assertion

def no_errors(output, ctx):
    error_indicators = ["error", "exception", "failed", "traceback"]
    return not any(e in output.lower() for e in error_indicators)

# Create grader
grader = CodeBasedGrader([
    contains_check("expected_text"),  # Customize based on requirements
    no_errors
])
''',
        "model_based": '''
class ModelBasedGrader:
    RUBRIC = """
You are an expert evaluator.

## Requirements
{requirements}

## Agent Output
{{agent_output}}

Evaluate and respond with:
PASSED: true/false
SCORE: 0.0-1.0
EXPLANATION: Your reasoning
"""

    def __init__(self, model, pass_threshold: float = 0.7):
        self.model = model
        self.rubric = self.RUBRIC
        self.pass_threshold = pass_threshold

    def grade(self, output: str, context: dict = {{}}) -> dict:
        prompt = self.rubric.format(agent_output=output)
        response = self.model.invoke(prompt)
        return self._parse_response(response.content)

    def _parse_response(self, response: str) -> dict:
        import re
        passed_match = re.search(r"PASSED:\\s*(true|false)", response, re.I)
        score_match = re.search(r"SCORE:\\s*([\\d.]+)", response)

        score = float(score_match.group(1)) if score_match else 0.0
        passed = passed_match.group(1).lower() == "true" if passed_match else score >= self.pass_threshold

        return {{"passed": passed, "score": score, "raw": response}}

# Usage: grader = ModelBasedGrader(your_llm_model)
''',
        "composite": '''
class CompositeGrader:
    def __init__(self, graders: list):
        """
        graders: List of {{"grader": GraderInstance, "weight": float, "name": str}}
        """
        self.graders = graders
        total = sum(g["weight"] for g in graders)
        for g in self.graders:
            g["weight"] /= total

    def grade(self, output: str, context: dict = {{}}) -> dict:
        results = []
        total_score = 0.0

        for config in self.graders:
            result = config["grader"].grade(output, context)
            result["name"] = config["name"]
            result["weight"] = config["weight"]
            results.append(result)
            total_score += result["score"] * config["weight"]

        return {{
            "passed": total_score >= 0.7,
            "score": total_score,
            "grader_results": results
        }}

# Requirements: {requirements}
# Usage:
# grader = CompositeGrader([
#     {{"grader": code_grader, "weight": 0.4, "name": "structure"}},
#     {{"grader": model_grader, "weight": 0.6, "name": "quality"}}
# ])
'''
    }

    if grader_type not in templates:
        return json.dumps({
            "error": f"Unknown grader type: {grader_type}",
            "available": list(templates.keys())
        })

    code = templates[grader_type].format(requirements=requirements)
    return code


def create_interpreter_tools() -> list[Callable]:
    """Create all interpreter tools for agent use.

    Returns:
        List of tool functions
    """
    return [
        run_python_code,
        run_code_analysis,
        generate_grader_code,
    ]
