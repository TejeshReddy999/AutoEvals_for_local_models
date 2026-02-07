"""Utility functions for subagent response parsing.

Note: Subagent configurations are defined in orchestrator.py using the
Deep Agents SDK's dictionary-based subagent format. This module provides
helper functions for parsing subagent responses.
"""

import json
import logging
from datetime import (
    datetime,
    timezone,
)
from typing import Any

from auto_evals.models.state import (
    CodeAnalysis,
    ResearchFinding,
)


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)


def parse_findings_from_response(
    response_content: str,
    agent_name: str,
) -> tuple[list[ResearchFinding], str]:
    """Parse findings from a subagent response.

    Subagents are expected to return findings in JSON format with
    a specific schema. This function extracts the JSON and converts
    it to ResearchFinding objects.

    Args:
        response_content: The agent's response content
        agent_name: Name of the agent for logging and categorization

    Returns:
        Tuple of (findings list, summary string)

    Example response format:
        ```json
        {
            "findings": [
                {
                    "category": "architecture",
                    "title": "Brief title",
                    "description": "Detailed description",
                    "code_references": ["file:line"],
                    "importance": "high",
                    "eval_relevance": "How this relates to eval design"
                }
            ],
            "summary": "Executive summary"
        }
        ```
    """
    findings: list[ResearchFinding] = []
    summary = ""

    try:
        json_match = response_content.find("```json")
        if json_match != -1:
            json_end = response_content.find("```", json_match + 7)
            json_str = response_content[json_match + 7:json_end].strip()
            data = json.loads(json_str)

            for f in data.get("findings", []):
                findings.append(ResearchFinding(
                    category=f.get("category", agent_name),
                    title=f.get("title", "Untitled"),
                    description=f.get("description", ""),
                    code_references=f.get("code_references", []),
                    importance=f.get("importance", "medium"),
                    eval_relevance=f.get("eval_relevance", ""),
                ))

            summary = data.get("summary", "")

    except (json.JSONDecodeError, KeyError, TypeError) as e:
        logger.warning(f"[{agent_name}] Failed to parse findings: {e}")
        findings.append(ResearchFinding(
            category=agent_name,
            title="Raw Analysis",
            description=response_content[:2000],
            importance="medium",
        ))

    return findings, summary


def parse_eval_design_from_response(
    response_content: str,
) -> dict[str, Any]:
    """Parse eval design from an eval-designer subagent response.

    Args:
        response_content: The agent's response content

    Returns:
        Dict with eval_cases and summary

    Example response format:
        ```json
        {
            "eval_cases": [
                {
                    "task_id": "cap_001",
                    "name": "Tool Invocation Test",
                    "description": "Tests tool invocation",
                    "category": "capability",
                    "input_prompt": "...",
                    "expected_behavior": "...",
                    "graders": [...],
                    "metric": "binary",
                    "tags": ["tools"]
                }
            ],
            "summary": "Eval suite overview"
        }
        ```
    """
    try:
        json_match = response_content.find("```json")
        if json_match != -1:
            json_end = response_content.find("```", json_match + 7)
            json_str = response_content[json_match + 7:json_end].strip()
            return json.loads(json_str)
    except (json.JSONDecodeError, ValueError) as e:
        logger.warning(f"Failed to parse eval design: {e}")

    return {
        "eval_cases": [],
        "summary": response_content[:2000],
        "raw_response": response_content,
    }


def create_code_analysis(
    agent_name: str,
    response_content: str,
    files_analyzed: list[str] | None = None,
) -> CodeAnalysis:
    """Create a CodeAnalysis object from a subagent response.

    Args:
        agent_name: Name of the subagent
        response_content: The agent's response content
        files_analyzed: Optional list of files that were analyzed

    Returns:
        CodeAnalysis with parsed findings
    """
    findings, summary = parse_findings_from_response(response_content, agent_name)

    return CodeAnalysis(
        agent_name=agent_name,
        analyzed_at=datetime.now(timezone.utc),
        files_analyzed=files_analyzed or [],
        findings=findings,
        summary=summary,
        raw_notes=response_content[:5000],
    )


def synthesize_findings(
    analyses: list[CodeAnalysis],
) -> list[ResearchFinding]:
    """Synthesize findings from multiple code analyses.

    Combines findings from all analyses, removes duplicates,
    and sorts by importance.

    Args:
        analyses: List of CodeAnalysis objects from subagents

    Returns:
        Deduplicated, prioritized list of ResearchFinding objects
    """
    all_findings: list[ResearchFinding] = []
    for analysis in analyses:
        all_findings.extend(analysis.findings)

    importance_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    sorted_findings = sorted(
        all_findings,
        key=lambda f: importance_order.get(f.importance, 2),
    )

    seen_titles: set[str] = set()
    unique_findings: list[ResearchFinding] = []
    for finding in sorted_findings:
        if finding.title not in seen_titles:
            seen_titles.add(finding.title)
            unique_findings.append(finding)

    logger.info(
        f"Synthesized {len(unique_findings)} unique findings from {len(all_findings)} total"
    )
    return unique_findings
