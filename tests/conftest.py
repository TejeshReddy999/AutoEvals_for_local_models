"""Pytest configuration and fixtures."""

import pytest
from datetime import datetime, timezone

from src.auto_evals.models.state import (
    AgentState,
    CodeAnalysis,
    EvalCase,
    EvalSuite,
    GraderConfig,
    GraderType,
    ResearchFinding,
)


@pytest.fixture
def sample_finding() -> ResearchFinding:
    """Create a sample research finding."""
    return ResearchFinding(
        category="architecture",
        title="Modular Design",
        description="The codebase uses a modular design pattern",
        code_references=["main.py:10", "utils.py:25"],
        importance="high",
        eval_relevance="Test module interactions",
    )


@pytest.fixture
def sample_grader_config() -> GraderConfig:
    """Create a sample grader config."""
    return GraderConfig(
        grader_type=GraderType.CODE_BASED,
        name="string_match",
        description="Checks output contains expected strings",
        assertions=["contains_hello", "no_errors"],
    )


@pytest.fixture
def sample_eval_case(sample_grader_config: GraderConfig) -> EvalCase:
    """Create a sample eval case."""
    return EvalCase(
        task_id="test_001",
        name="Basic Test",
        description="Tests basic functionality",
        category="capability",
        input_prompt="Hello, how are you?",
        expected_behavior="Should respond with a greeting",
        graders=[sample_grader_config],
        tags=["basic", "greeting"],
    )


@pytest.fixture
def sample_code_analysis(sample_finding: ResearchFinding) -> CodeAnalysis:
    """Create a sample code analysis."""
    return CodeAnalysis(
        agent_name="test_analyst",
        files_analyzed=["main.py", "utils.py"],
        findings=[sample_finding],
        summary="Test analysis summary",
    )


@pytest.fixture
def sample_eval_suite(sample_eval_case: EvalCase) -> EvalSuite:
    """Create a sample eval suite."""
    return EvalSuite(
        name="Test Suite",
        description="A test evaluation suite",
        target_agent="/path/to/agent",
        eval_cases=[sample_eval_case],
        capability_evals=["test_001"],
    )


@pytest.fixture
def sample_agent_state(
    sample_code_analysis: CodeAnalysis,
    sample_finding: ResearchFinding,
    sample_eval_suite: EvalSuite,
) -> AgentState:
    """Create a sample agent state."""
    return AgentState(
        target_path="/path/to/agent",
        research_phase="complete",
        code_analyses=[sample_code_analysis],
        synthesized_findings=[sample_finding],
        eval_suite=sample_eval_suite,
    )
