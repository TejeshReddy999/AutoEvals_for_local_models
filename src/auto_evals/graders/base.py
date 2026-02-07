"""Base grader implementations following Anthropic best practices."""

import logging
import re
from abc import (
    ABC,
    abstractmethod,
)
from typing import (
    Any,
    Callable,
    Optional,
)

from langchain_anthropic import ChatAnthropic
from langchain_core.messages import (
    HumanMessage,
    SystemMessage,
)
from pydantic import (
    BaseModel,
    Field,
)


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)


class GraderResult(BaseModel):
    """Result from a grader evaluation."""

    passed: bool = Field(..., description="Whether the evaluation passed")
    score: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="Score from 0 to 1",
    )
    explanation: str = Field(
        default="",
        description="Explanation of the grading decision",
    )
    assertions_passed: list[str] = Field(
        default_factory=list,
        description="List of assertions that passed",
    )
    assertions_failed: list[str] = Field(
        default_factory=list,
        description="List of assertions that failed",
    )
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        description="Additional grading metadata",
    )


class BaseGrader(ABC):
    """Abstract base class for graders."""

    def __init__(
        self,
        name: str,
        description: str,
    ) -> None:
        """Initialize the grader.

        Args:
            name: Name of the grader
            description: Description of what this grader evaluates
        """
        self.name = name
        self.description = description

    @abstractmethod
    def grade(
        self,
        agent_output: str,
        expected_behavior: str,
        context: Optional[dict[str, Any]] = None,
    ) -> GraderResult:
        """Grade the agent's output.

        Args:
            agent_output: The agent's actual output
            expected_behavior: Description of expected behavior
            context: Optional additional context

        Returns:
            GraderResult with pass/fail and score
        """
        pass


class CodeBasedGrader(BaseGrader):
    """Grader using code-based assertions.

    Best for:
    - Deterministic outcomes (unit tests, exact matches)
    - Structured output validation
    - Performance metrics

    From Anthropic: "Code-based graders offer speed and objectivity through
    string matching, binary tests, and static analysis"
    """

    def __init__(
        self,
        name: str,
        description: str,
        assertions: list[Callable[[str, dict[str, Any]], bool]],
        assertion_names: Optional[list[str]] = None,
    ) -> None:
        """Initialize code-based grader.

        Args:
            name: Grader name
            description: What this grader evaluates
            assertions: List of assertion functions (output, context) -> bool
            assertion_names: Optional names for each assertion
        """
        super().__init__(name, description)
        self.assertions = assertions
        self.assertion_names = assertion_names or [
            f"assertion_{i}" for i in range(len(assertions))
        ]

    def grade(
        self,
        agent_output: str,
        expected_behavior: str,
        context: Optional[dict[str, Any]] = None,
    ) -> GraderResult:
        """Grade using code-based assertions.

        Args:
            agent_output: The agent's output
            expected_behavior: Expected behavior description
            context: Additional context for assertions

        Returns:
            GraderResult
        """
        context = context or {}
        context["expected_behavior"] = expected_behavior

        passed_assertions: list[str] = []
        failed_assertions: list[str] = []

        for assertion, name in zip(self.assertions, self.assertion_names):
            try:
                if assertion(agent_output, context):
                    passed_assertions.append(name)
                else:
                    failed_assertions.append(name)
            except Exception as e:
                logger.warning(f"Assertion {name} raised exception: {e}")
                failed_assertions.append(f"{name} (error: {e})")

        total = len(self.assertions)
        passed_count = len(passed_assertions)
        score = passed_count / total if total > 0 else 0.0

        return GraderResult(
            passed=len(failed_assertions) == 0,
            score=score,
            explanation=f"Passed {passed_count}/{total} assertions",
            assertions_passed=passed_assertions,
            assertions_failed=failed_assertions,
        )


class ModelBasedGrader(BaseGrader):
    """Grader using an LLM to evaluate outputs.

    Best for:
    - Open-ended tasks
    - Quality assessment
    - Nuanced evaluation

    From Anthropic: "Model-based graders handle nuance and open-ended tasks
    flexibly but require calibration"
    """

    DEFAULT_RUBRIC = """You are an expert evaluator for AI agent outputs.

Evaluate the agent's output against the expected behavior using these criteria:
1. Correctness: Does the output achieve the intended goal?
2. Completeness: Are all required elements present?
3. Quality: Is the output well-formed and appropriate?

Expected Behavior:
{expected_behavior}

Agent Output:
{agent_output}

Additional Context:
{context}

Provide your evaluation in this exact format:
PASSED: [true/false]
SCORE: [0.0-1.0]
EXPLANATION: [Your detailed explanation]
"""

    def __init__(
        self,
        name: str,
        description: str,
        rubric: Optional[str] = None,
        model_name: str = "claude-sonnet-4-20250514",
        pass_threshold: float = 0.7,
    ) -> None:
        """Initialize model-based grader.

        Args:
            name: Grader name
            description: What this grader evaluates
            rubric: Custom evaluation rubric (uses default if not provided)
            model_name: Model to use for grading
            pass_threshold: Score threshold for passing
        """
        super().__init__(name, description)
        self.rubric = rubric or self.DEFAULT_RUBRIC
        self.model_name = model_name
        self.pass_threshold = pass_threshold
        self._model: Optional[ChatAnthropic] = None

    def _get_model(self) -> ChatAnthropic:
        """Get or create the model instance."""
        if self._model is None:
            self._model = ChatAnthropic(
                model=self.model_name,
                temperature=0,
                max_tokens=1024,
            )
        return self._model

    def grade(
        self,
        agent_output: str,
        expected_behavior: str,
        context: Optional[dict[str, Any]] = None,
    ) -> GraderResult:
        """Grade using an LLM.

        Args:
            agent_output: The agent's output
            expected_behavior: Expected behavior description
            context: Additional context

        Returns:
            GraderResult
        """
        import json

        context_str = json.dumps(context or {}, indent=2, default=str)

        prompt = self.rubric.format(
            expected_behavior=expected_behavior,
            agent_output=agent_output,
            context=context_str,
        )

        model = self._get_model()
        response = model.invoke([
            SystemMessage(content="You are an expert evaluator. Be objective and precise."),
            HumanMessage(content=prompt),
        ])

        return self._parse_response(response.content)

    def _parse_response(
        self,
        response: str,
    ) -> GraderResult:
        """Parse the model's grading response.

        Args:
            response: Model's response text

        Returns:
            GraderResult
        """
        passed = False
        score = 0.0
        explanation = response

        passed_match = re.search(r"PASSED:\s*(true|false)", response, re.IGNORECASE)
        if passed_match:
            passed = passed_match.group(1).lower() == "true"

        score_match = re.search(r"SCORE:\s*([\d.]+)", response)
        if score_match:
            try:
                score = float(score_match.group(1))
                score = max(0.0, min(1.0, score))
            except ValueError:
                pass

        if not passed_match:
            passed = score >= self.pass_threshold

        explanation_match = re.search(r"EXPLANATION:\s*(.+)", response, re.DOTALL)
        if explanation_match:
            explanation = explanation_match.group(1).strip()

        return GraderResult(
            passed=passed,
            score=score,
            explanation=explanation,
        )


def contains_string(
    target: str,
    case_sensitive: bool = False,
) -> Callable[[str, dict[str, Any]], bool]:
    """Create an assertion that checks if output contains a string.

    Args:
        target: String to search for
        case_sensitive: Whether to match case

    Returns:
        Assertion function
    """
    def assertion(output: str, context: dict[str, Any]) -> bool:
        if case_sensitive:
            return target in output
        return target.lower() in output.lower()

    return assertion


def matches_regex(
    pattern: str,
    flags: int = 0,
) -> Callable[[str, dict[str, Any]], bool]:
    """Create an assertion that checks if output matches a regex.

    Args:
        pattern: Regex pattern
        flags: Regex flags

    Returns:
        Assertion function
    """
    compiled = re.compile(pattern, flags)

    def assertion(output: str, context: dict[str, Any]) -> bool:
        return compiled.search(output) is not None

    return assertion


def output_not_empty() -> Callable[[str, dict[str, Any]], bool]:
    """Create an assertion that checks output is not empty.

    Returns:
        Assertion function
    """
    def assertion(output: str, context: dict[str, Any]) -> bool:
        return bool(output and output.strip())

    return assertion


def no_error_indicators() -> Callable[[str, dict[str, Any]], bool]:
    """Create an assertion that checks for common error indicators.

    Returns:
        Assertion function
    """
    error_patterns = [
        r"error:",
        r"exception:",
        r"traceback",
        r"failed to",
        r"unable to",
        r"cannot ",
    ]

    def assertion(output: str, context: dict[str, Any]) -> bool:
        output_lower = output.lower()
        for pattern in error_patterns:
            if re.search(pattern, output_lower):
                return False
        return True

    return assertion
