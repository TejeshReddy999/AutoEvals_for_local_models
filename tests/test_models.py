"""Tests for Pydantic models."""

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


class TestResearchFinding:
    """Tests for ResearchFinding model."""

    def test_create_minimal(self):
        """Test creating with minimal fields."""
        finding = ResearchFinding(
            category="test",
            title="Test Finding",
            description="A test finding",
        )

        assert finding.category == "test"
        assert finding.title == "Test Finding"
        assert finding.importance == "medium"
        assert finding.code_references == []

    def test_create_full(self):
        """Test creating with all fields."""
        finding = ResearchFinding(
            category="architecture",
            title="Complex Architecture",
            description="The codebase uses a complex architecture",
            code_references=["main.py:10", "utils.py:25"],
            importance="high",
            eval_relevance="Need to test module interactions",
        )

        assert finding.importance == "high"
        assert len(finding.code_references) == 2
        assert finding.eval_relevance == "Need to test module interactions"


class TestGraderConfig:
    """Tests for GraderConfig model."""

    def test_code_based_grader(self):
        """Test creating a code-based grader config."""
        grader = GraderConfig(
            grader_type=GraderType.CODE_BASED,
            name="string_match",
            description="Checks if output contains expected string",
            assertions=["contains_hello", "no_errors"],
        )

        assert grader.grader_type == GraderType.CODE_BASED
        assert len(grader.assertions) == 2
        assert grader.weight == 1.0

    def test_model_based_grader(self):
        """Test creating a model-based grader config."""
        grader = GraderConfig(
            grader_type=GraderType.MODEL_BASED,
            name="quality_check",
            description="Evaluates output quality",
            implementation="Rate the response quality from 0-1",
            weight=0.5,
        )

        assert grader.grader_type == GraderType.MODEL_BASED
        assert grader.weight == 0.5


class TestEvalCase:
    """Tests for EvalCase model."""

    def test_create_eval_case(self):
        """Test creating an eval case."""
        case = EvalCase(
            task_id="test_001",
            name="Basic Functionality Test",
            description="Tests the basic functionality",
            category="capability",
            input_prompt="Hello, how are you?",
            expected_behavior="Should respond with a greeting",
            tags=["basic", "greeting"],
        )

        assert case.task_id == "test_001"
        assert case.num_trials == 3
        assert "basic" in case.tags


class TestEvalSuite:
    """Tests for EvalSuite model."""

    def test_create_empty_suite(self):
        """Test creating an empty eval suite."""
        suite = EvalSuite(
            name="Test Suite",
            description="A test eval suite",
            target_agent="/path/to/agent",
        )

        assert suite.name == "Test Suite"
        assert len(suite.eval_cases) == 0
        assert suite.created_at is not None

    def test_create_suite_with_cases(self):
        """Test creating a suite with eval cases."""
        cases = [
            EvalCase(
                task_id="cap_001",
                name="Capability Test",
                description="Tests capability",
                category="capability",
                input_prompt="Test prompt",
                expected_behavior="Expected behavior",
            ),
            EvalCase(
                task_id="reg_001",
                name="Regression Test",
                description="Tests regression",
                category="regression",
                input_prompt="Test prompt",
                expected_behavior="Expected behavior",
            ),
        ]

        suite = EvalSuite(
            name="Complete Suite",
            description="A complete eval suite",
            target_agent="/path/to/agent",
            eval_cases=cases,
            capability_evals=["cap_001"],
            regression_evals=["reg_001"],
        )

        assert len(suite.eval_cases) == 2
        assert len(suite.capability_evals) == 1


class TestCodeAnalysis:
    """Tests for CodeAnalysis model."""

    def test_create_analysis(self):
        """Test creating a code analysis."""
        findings = [
            ResearchFinding(
                category="patterns",
                title="Async Pattern",
                description="Uses async/await",
            ),
        ]

        analysis = CodeAnalysis(
            agent_name="pattern_analyst",
            files_analyzed=["main.py", "utils.py"],
            findings=findings,
            summary="Found async patterns",
        )

        assert analysis.agent_name == "pattern_analyst"
        assert len(analysis.findings) == 1
        assert analysis.analyzed_at is not None


class TestAgentState:
    """Tests for AgentState model."""

    def test_initial_state(self):
        """Test creating initial agent state."""
        state = AgentState(
            target_path="/path/to/agent",
        )

        assert state.target_path == "/path/to/agent"
        assert state.research_phase == "init"
        assert len(state.code_analyses) == 0
        assert state.eval_suite is None

    def test_state_with_analyses(self):
        """Test state with analyses."""
        analysis = CodeAnalysis(
            agent_name="test_analyst",
            findings=[],
        )

        state = AgentState(
            target_path="/path/to/agent",
            research_phase="synthesis",
            code_analyses=[analysis],
        )

        assert state.research_phase == "synthesis"
        assert len(state.code_analyses) == 1
