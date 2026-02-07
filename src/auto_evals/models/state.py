"""State models for the eval research agent system."""

import logging
from datetime import (
    datetime,
    timezone,
)
from enum import Enum
from typing import (
    Annotated,
    Any,
    Optional,
)

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages
from pydantic import (
    BaseModel,
    Field,
)


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)


class GraderType(str, Enum):
    """Types of graders for evals based on Anthropic best practices."""

    CODE_BASED = "code_based"
    MODEL_BASED = "model_based"
    HUMAN = "human"


class EvalMetric(str, Enum):
    """Evaluation metrics."""

    PASS_AT_K = "pass@k"
    PASS_POWER_K = "pass^k"
    PARTIAL_CREDIT = "partial_credit"
    BINARY = "binary"


class ResearchFinding(BaseModel):
    """A single research finding from code analysis."""

    category: str = Field(..., description="Category of finding (architecture, patterns, etc.)")
    title: str = Field(..., description="Short title of the finding")
    description: str = Field(..., description="Detailed description")
    code_references: list[str] = Field(
        default_factory=list,
        description="File paths and line numbers referenced",
    )
    importance: str = Field(
        default="medium",
        description="Importance level: low, medium, high, critical",
    )
    eval_relevance: str = Field(
        default="",
        description="How this finding relates to eval design",
    )


class CodeAnalysis(BaseModel):
    """Analysis results from a code research sub-agent."""

    agent_name: str = Field(..., description="Name of the sub-agent that performed analysis")
    analyzed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    files_analyzed: list[str] = Field(default_factory=list)
    findings: list[ResearchFinding] = Field(default_factory=list)
    summary: str = Field(default="", description="Executive summary of the analysis")
    raw_notes: str = Field(default="", description="Raw analysis notes")


class GraderConfig(BaseModel):
    """Configuration for an eval grader."""

    grader_type: GraderType = Field(..., description="Type of grader to use")
    name: str = Field(..., description="Name of the grader")
    description: str = Field(..., description="What this grader evaluates")
    implementation: str = Field(
        default="",
        description="Code or prompt for the grader",
    )
    assertions: list[str] = Field(
        default_factory=list,
        description="List of assertions this grader checks",
    )
    weight: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="Weight in overall scoring",
    )


class EvalCase(BaseModel):
    """A single eval test case."""

    task_id: str = Field(..., description="Unique identifier for this eval task")
    name: str = Field(..., description="Human-readable name")
    description: str = Field(..., description="What this eval tests")
    category: str = Field(..., description="Category (capability, regression, edge_case)")
    input_prompt: str = Field(..., description="The input/prompt for the agent")
    expected_behavior: str = Field(
        ...,
        description="Description of expected behavior (not exact output)",
    )
    graders: list[GraderConfig] = Field(
        default_factory=list,
        description="Graders to use for this eval",
    )
    metric: EvalMetric = Field(
        default=EvalMetric.BINARY,
        description="Primary metric for evaluation",
    )
    num_trials: int = Field(
        default=3,
        ge=1,
        description="Number of trials for statistical significance",
    )
    timeout_seconds: int = Field(
        default=300,
        ge=1,
        description="Timeout for each trial",
    )
    tags: list[str] = Field(
        default_factory=list,
        description="Tags for filtering and organization",
    )
    reference_solution: Optional[str] = Field(
        default=None,
        description="Reference solution proving task is possible",
    )
    derived_from: list[str] = Field(
        default_factory=list,
        description="Research findings this eval was derived from",
    )


class EvalSuite(BaseModel):
    """A complete evaluation suite for an agent."""

    name: str = Field(..., description="Name of the eval suite")
    description: str = Field(..., description="Description of what this suite tests")
    target_agent: str = Field(..., description="Path or identifier of the agent being evaluated")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    eval_cases: list[EvalCase] = Field(default_factory=list)
    capability_evals: list[str] = Field(
        default_factory=list,
        description="IDs of capability evals",
    )
    regression_evals: list[str] = Field(
        default_factory=list,
        description="IDs of regression evals",
    )
    edge_case_evals: list[str] = Field(
        default_factory=list,
        description="IDs of edge case evals",
    )


class AgentState(BaseModel):
    """Main state for the eval research agent graph."""

    model_config = {"arbitrary_types_allowed": True}

    messages: Annotated[list[BaseMessage], add_messages] = Field(default_factory=list)
    target_path: str = Field(default="", description="Path to agent code (local or GitHub URL)")
    research_phase: str = Field(
        default="init",
        description="Current phase: init, research, synthesis, eval_design, complete",
    )
    code_analyses: list[CodeAnalysis] = Field(
        default_factory=list,
        description="Analyses from sub-agents",
    )
    synthesized_findings: list[ResearchFinding] = Field(
        default_factory=list,
        description="Combined and prioritized findings",
    )
    eval_suite: Optional[EvalSuite] = Field(
        default=None,
        description="Generated eval suite",
    )
    errors: list[str] = Field(
        default_factory=list,
        description="Errors encountered during processing",
    )
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        description="Additional metadata",
    )
