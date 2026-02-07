"""Tests for grader implementations."""

import pytest

from src.auto_evals.graders.base import (
    CodeBasedGrader,
    GraderResult,
    contains_string,
    matches_regex,
    no_error_indicators,
    output_not_empty,
)


class TestGraderResult:
    """Tests for GraderResult model."""

    def test_passed_result(self):
        """Test creating a passed result."""
        result = GraderResult(
            passed=True,
            score=1.0,
            explanation="All assertions passed",
            assertions_passed=["check_1", "check_2"],
        )

        assert result.passed is True
        assert result.score == 1.0
        assert len(result.assertions_passed) == 2

    def test_failed_result(self):
        """Test creating a failed result."""
        result = GraderResult(
            passed=False,
            score=0.5,
            explanation="Some assertions failed",
            assertions_passed=["check_1"],
            assertions_failed=["check_2"],
        )

        assert result.passed is False
        assert result.score == 0.5


class TestAssertionHelpers:
    """Tests for assertion helper functions."""

    def test_contains_string_case_insensitive(self):
        """Test contains_string with case insensitive matching."""
        assertion = contains_string("hello")

        assert assertion("Hello world", {}) is True
        assert assertion("HELLO there", {}) is True
        assert assertion("goodbye", {}) is False

    def test_contains_string_case_sensitive(self):
        """Test contains_string with case sensitive matching."""
        assertion = contains_string("Hello", case_sensitive=True)

        assert assertion("Hello world", {}) is True
        assert assertion("hello world", {}) is False

    def test_matches_regex(self):
        """Test matches_regex assertion."""
        assertion = matches_regex(r"\d{3}-\d{4}")

        assert assertion("Call 123-4567", {}) is True
        assert assertion("No phone number", {}) is False

    def test_output_not_empty(self):
        """Test output_not_empty assertion."""
        assertion = output_not_empty()

        assert assertion("Some output", {}) is True
        assert assertion("", {}) is False
        assert assertion("   ", {}) is False

    def test_no_error_indicators(self):
        """Test no_error_indicators assertion."""
        assertion = no_error_indicators()

        assert assertion("Success!", {}) is True
        assert assertion("Error: something went wrong", {}) is False
        assert assertion("Traceback (most recent call last)", {}) is False
        assert assertion("Failed to connect", {}) is False


class TestCodeBasedGrader:
    """Tests for CodeBasedGrader."""

    def test_all_assertions_pass(self):
        """Test grader when all assertions pass."""
        grader = CodeBasedGrader(
            name="test_grader",
            description="Test grader",
            assertions=[
                output_not_empty(),
                contains_string("success"),
            ],
            assertion_names=["not_empty", "contains_success"],
        )

        result = grader.grade(
            agent_output="Operation completed successfully",
            expected_behavior="Should output success message",
        )

        assert result.passed is True
        assert result.score == 1.0
        assert len(result.assertions_passed) == 2
        assert len(result.assertions_failed) == 0

    def test_some_assertions_fail(self):
        """Test grader when some assertions fail."""
        grader = CodeBasedGrader(
            name="test_grader",
            description="Test grader",
            assertions=[
                output_not_empty(),
                contains_string("success"),
                no_error_indicators(),
            ],
            assertion_names=["not_empty", "contains_success", "no_errors"],
        )

        result = grader.grade(
            agent_output="Error: operation failed",
            expected_behavior="Should output success message",
        )

        assert result.passed is False
        assert result.score == pytest.approx(1/3)
        assert "not_empty" in result.assertions_passed
        assert "contains_success" in result.assertions_failed
        assert "no_errors" in result.assertions_failed

    def test_all_assertions_fail(self):
        """Test grader when all assertions fail."""
        grader = CodeBasedGrader(
            name="test_grader",
            description="Test grader",
            assertions=[
                contains_string("expected_output"),
            ],
        )

        result = grader.grade(
            agent_output="Something completely different",
            expected_behavior="Should contain expected_output",
        )

        assert result.passed is False
        assert result.score == 0.0
