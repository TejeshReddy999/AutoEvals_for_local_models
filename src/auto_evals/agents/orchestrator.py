"""Main orchestrator agent using Deep Agents SDK."""

import json
import logging
import time
from datetime import (
    datetime,
    timezone,
)
from typing import (
    Any,
    Optional,
)

from auto_evals.deep_agents import create_deep_agent
from auto_evals.skills import (
    CodeAnalysisSkill,
    DynamicAgentSpawnerSkill,
    GitHubAnalysisSkill,
    Skill,
    load_skills_from_directory,
)

from auto_evals.models.state import (
    EvalCase,
    EvalSuite,
    GraderConfig,
    GraderType,
    ResearchFinding,
)
from auto_evals.prompts.orchestrator import ORCHESTRATOR_SYSTEM_PROMPT
from auto_evals.prompts.subagents import (
    ARCHITECTURE_ANALYST_PROMPT,
    BEHAVIOR_ANALYST_PROMPT,
    EVAL_DESIGNER_PROMPT,
    PATTERN_ANALYST_PROMPT,
)
from auto_evals.sandbox.interpreter import (
    run_code_analysis,
    run_python_code,
)
from auto_evals.sandbox.aws_code_interpreter import create_aws_sandbox_tools
from auto_evals.tools.code_tools import (
    analyze_code_structure,
    find_patterns,
    list_files,
    read_file,
    search_code,
)
from auto_evals.tools.github_tools import (
    clone_repository,
    get_file_from_github,
    get_repository_info,
    list_repository_files,
)


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)


# Model configuration - supports "provider:model" format
# Examples: "anthropic:claude-sonnet-4-5-20250929", "bedrock:us.anthropic.claude-sonnet-4-5-20250929-v1:0"
DEFAULT_MODEL: str = "anthropic:claude-sonnet-4-5-20250929"
DEFAULT_BEDROCK_MODEL: str = "bedrock:us.anthropic.claude-sonnet-4-5-20250929-v1:0"


def _get_common_skills(
    use_aws_sandbox: bool = False,
    use_folder_skills: bool = True,
) -> list[Skill]:
    """Get common skills available to all agents.

    Args:
        use_aws_sandbox: If True, include AWS Bedrock Code Interpreter skills
        use_folder_skills: If True, load skills from SKILL.md folders

    Returns:
        List of Skill objects
    """
    skills: list[Skill] = []

    # Define tool mappings for folder-based skills
    code_tools = [
        list_files,
        read_file,
        analyze_code_structure,
        search_code,
        find_patterns,
    ]

    github_tools = [
        clone_repository,
        get_file_from_github,
        get_repository_info,
        list_repository_files,
    ]

    # Load folder-based skills if enabled
    if use_folder_skills:
        # Combine code and github tools for comprehensive analysis
        all_analysis_tools = code_tools + github_tools

        tool_mapping = {
            "code-analysis": all_analysis_tools,
            "pattern-detection": code_tools,
            "eval-design": [],  # No specific tools, uses context only
            "grader-creation": [],  # No specific tools, uses context only
        }

        folder_skills = load_skills_from_directory(tool_mapping=tool_mapping)
        skills.extend(folder_skills)
        logger.info(f"Loaded {len(folder_skills)} folder-based skills")

    # Add programmatic skills (these have hardcoded tools)
    skills.append(CodeAnalysisSkill())
    skills.append(GitHubAnalysisSkill())

    # Add sandbox skill
    if use_aws_sandbox:
        sandbox_tools = create_aws_sandbox_tools()
        logger.info("Using AWS Bedrock Code Interpreter sandbox")
        sandbox_skill = Skill(
            name="AWS Code Interpreter",
            description="Execute Python code in AWS Bedrock Code Interpreter sandbox",
            tools=sandbox_tools,
            context="""
You have access to AWS Bedrock Code Interpreter for secure code execution.

IMPORTANT: The AWS sandbox is isolated and cannot access local files. To work with repositories:
1. Use aws_clone_repository() to clone GitHub repos directly INTO the sandbox at /workspace/repo
2. Then execute code that references /workspace/repo paths
3. Do NOT clone locally then try to access those paths - they won't exist in the sandbox

Example workflow:
- aws_clone_repository("https://github.com/owner/repo", "/workspace/repo")
- aws_execute_python("import os; files = os.listdir('/workspace/repo'); print(files)")
""",
        )
        skills.append(sandbox_skill)
    else:
        logger.info("Using local Python sandbox")
        sandbox_skill = Skill(
            name="Local Code Execution",
            description="Execute Python code in local sandbox environment",
            tools=[run_python_code, run_code_analysis],
            context="""
You have access to a local Python sandbox for code execution.
Use this to run analysis scripts, process data, or test code snippets.
""",
        )
        skills.append(sandbox_skill)

    return skills


def _create_subagent_configs(
    use_aws_sandbox: bool = False,
) -> list[dict[str, Any]]:
    """Create subagent configuration dictionaries.

    Each subagent is a full deep agent with skills instead of raw tools.
    Subagents inherit the model from the parent agent.

    Args:
        use_aws_sandbox: If True, use AWS Bedrock Code Interpreter

    Returns:
        List of subagent config dicts for create_deep_agent
    """
    common_skills = _get_common_skills(use_aws_sandbox=use_aws_sandbox)

    architecture_analyst = {
        "name": "architecture-analyst",
        "description": "Analyzes code architecture, project structure, dependencies, "
                      "entry points, and module organization. Use this to understand "
                      "HOW the agent is built.",
        "system_prompt": ARCHITECTURE_ANALYST_PROMPT,
        "skills": common_skills,
    }

    pattern_analyst = {
        "name": "pattern-analyst",
        "description": "Identifies code patterns like error handling, async operations, "
                      "tool definitions, state management, and LLM interaction patterns. "
                      "Use this to find patterns that could affect agent behavior.",
        "system_prompt": PATTERN_ANALYST_PROMPT,
        "skills": common_skills,
    }

    behavior_analyst = {
        "name": "behavior-analyst",
        "description": "Understands agent capabilities, input/output formats, decision "
                      "logic, edge cases, and expected behaviors. Use this to understand "
                      "WHAT the agent does.",
        "system_prompt": BEHAVIOR_ANALYST_PROMPT,
        "skills": common_skills,
    }

    eval_designer = {
        "name": "eval-designer",
        "description": "Takes research findings and designs comprehensive evaluation cases "
                      "following Anthropic's best practices. Use this AFTER gathering "
                      "research from the other analysts.",
        "system_prompt": EVAL_DESIGNER_PROMPT,
        "skills": common_skills,
    }

    return [
        architecture_analyst,
        pattern_analyst,
        behavior_analyst,
        eval_designer,
    ]


def create_eval_research_agent(
    model: Optional[str] = None,
    use_aws_sandbox: bool = False,
) -> Any:
    """Create the main eval research orchestrator agent using Deep Agents SDK.

    The orchestrator agent coordinates specialized subagents:
    - architecture-analyst: Analyzes code structure and organization
    - pattern-analyst: Identifies code patterns and anti-patterns
    - behavior-analyst: Understands agent capabilities and behaviors
    - eval-designer: Designs evaluation cases based on research

    Args:
        model: Optional model override in "provider:model" format
               Examples: "anthropic:claude-sonnet-4-5-20250929"
                        "bedrock:us.anthropic.claude-sonnet-4-5-20250929-v1:0"
        use_aws_sandbox: If True, use AWS Bedrock Code Interpreter for code execution

    Returns:
        Configured deep agent instance
    """
    logger.info("Creating eval research agent with Deep Agents SDK")

    # Auto-select Bedrock model when using AWS sandbox if no model specified
    if model is None:
        model = DEFAULT_BEDROCK_MODEL if use_aws_sandbox else DEFAULT_MODEL
        logger.info(f"Auto-selected model: {model} (aws_sandbox={use_aws_sandbox})")

    # Get common skills for orchestrator
    orchestrator_skills = _get_common_skills(use_aws_sandbox=use_aws_sandbox)

    # Add dynamic agent spawner skill to orchestrator
    dynamic_spawner_skill = DynamicAgentSpawnerSkill(
        model=model,
        available_skills=orchestrator_skills,
    )
    orchestrator_skills.append(dynamic_spawner_skill)

    # Create subagent configs
    subagents = _create_subagent_configs(use_aws_sandbox=use_aws_sandbox)

    agent = create_deep_agent(
        model=model,
        skills=orchestrator_skills,
        system_prompt=ORCHESTRATOR_SYSTEM_PROMPT,
        subagents=subagents,
        name="eval-research-orchestrator",
    )

    logger.info(f"Created orchestrator with {len(subagents)} subagents and {len(orchestrator_skills)} skills")
    return agent


def _parse_agent_response(
    response_content: str,
) -> dict[str, Any]:
    """Parse the final agent response to extract structured data.

    Args:
        response_content: The agent's final response

    Returns:
        Parsed data dict with findings and eval_suite
    """
    try:
        json_match = response_content.find("```json")
        if json_match != -1:
            json_end = response_content.find("```", json_match + 7)
            json_str = response_content[json_match + 7:json_end].strip()
            return json.loads(json_str)
    except (json.JSONDecodeError, ValueError) as e:
        logger.warning(f"Failed to parse agent response as JSON: {e}")

    return {
        "findings": [],
        "eval_suite": {"eval_cases": []},
        "raw_response": response_content,
    }


def _build_eval_suite(
    parsed_data: dict[str, Any],
    target_path: str,
) -> tuple[list[ResearchFinding], EvalSuite]:
    """Build structured models from parsed agent response.

    Args:
        parsed_data: Parsed response data
        target_path: Path to the analyzed agent

    Returns:
        Tuple of (findings list, eval suite)
    """
    findings: list[ResearchFinding] = []
    for f in parsed_data.get("findings", []):
        try:
            findings.append(ResearchFinding(
                category=f.get("category", "research"),
                title=f.get("title", "Untitled"),
                description=f.get("description", ""),
                code_references=f.get("code_references", []),
                importance=f.get("importance", "medium"),
                eval_relevance=f.get("eval_relevance", ""),
            ))
        except Exception as e:
            logger.warning(f"Failed to parse finding: {e}")

    eval_cases: list[EvalCase] = []
    suite_data = parsed_data.get("eval_suite", {})
    for case_data in suite_data.get("eval_cases", []):
        try:
            graders = []
            for g in case_data.get("graders", []):
                grader_type_str = g.get("grader_type", "code_based")
                try:
                    grader_type = GraderType(grader_type_str)
                except ValueError:
                    grader_type = GraderType.CODE_BASED

                graders.append(GraderConfig(
                    grader_type=grader_type,
                    name=g.get("name", "unnamed"),
                    description=g.get("description", ""),
                    implementation=g.get("implementation", ""),
                    assertions=g.get("assertions", []),
                ))

            eval_cases.append(EvalCase(
                task_id=case_data.get("task_id", f"eval_{len(eval_cases)}"),
                name=case_data.get("name", "Unnamed Eval"),
                description=case_data.get("description", ""),
                category=case_data.get("category", "capability"),
                input_prompt=case_data.get("input_prompt", ""),
                expected_behavior=case_data.get("expected_behavior", ""),
                graders=graders,
                tags=case_data.get("tags", []),
                derived_from=case_data.get("derived_from", []),
            ))
        except Exception as e:
            logger.warning(f"Failed to parse eval case: {e}")

    eval_suite = EvalSuite(
        name=suite_data.get("name", f"Eval Suite for {target_path}"),
        description=suite_data.get("summary", "Auto-generated eval suite"),
        target_agent=target_path,
        eval_cases=eval_cases,
        capability_evals=[e.task_id for e in eval_cases if e.category == "capability"],
        regression_evals=[e.task_id for e in eval_cases if e.category == "regression"],
        edge_case_evals=[e.task_id for e in eval_cases if e.category == "edge_case"],
    )

    return findings, eval_suite


def run_eval_research(
    target_path: str,
    output_file: Optional[str] = None,
    model: Optional[str] = None,
    use_aws_sandbox: bool = False,
) -> dict[str, Any]:
    """Run the eval research agent on a target codebase.

    This function:
    1. Creates the orchestrator agent with specialized subagents
    2. Invokes the agent to analyze the target codebase
    3. Parses the response to extract findings and eval cases
    4. Optionally saves results to a file

    Args:
        target_path: Path to the agent code (local directory or GitHub URL)
        output_file: Optional file path to save results
        model: Optional model override in "provider:model" format
        use_aws_sandbox: If True, use AWS Bedrock Code Interpreter for code execution

    Returns:
        Dict containing findings, eval_suite, and metadata
    """
    logger.info(f"Running eval research on: {target_path}")
    start_time = time.time()

    agent = create_eval_research_agent(model=model, use_aws_sandbox=use_aws_sandbox)

    user_message = f"""Analyze the agent codebase at: {target_path}

Please:
1. Dispatch the architecture-analyst, pattern-analyst, and behavior-analyst subagents to thoroughly analyze the codebase
2. Synthesize their findings and prioritize by importance
3. Use the eval-designer subagent to create comprehensive evaluation cases
4. Return the complete results including all findings and the eval suite

Target path: {target_path}
"""

    logger.info("Invoking orchestrator agent...")
    result = agent.invoke({
        "messages": [{"role": "user", "content": user_message}]
    })

    last_message = result.get("messages", [])[-1] if result.get("messages") else None
    response_content = ""
    if last_message:
        response_content = getattr(last_message, "content", str(last_message))

    parsed_data = _parse_agent_response(response_content)
    findings, eval_suite = _build_eval_suite(parsed_data, target_path)

    elapsed = time.time() - start_time
    minutes = int(elapsed // 60)
    seconds = elapsed % 60

    if minutes > 0:
        logger.info(f"Total runtime: {minutes} minutes and {seconds:.1f} seconds")
    else:
        logger.info(f"Total runtime: {seconds:.1f} seconds")

    logger.info(f"Found {len(findings)} findings, generated {len(eval_suite.eval_cases)} eval cases")

    # Record the actual model used (same logic as create_eval_research_agent)
    actual_model = model or (DEFAULT_BEDROCK_MODEL if use_aws_sandbox else DEFAULT_MODEL)

    output_data = {
        "target_path": target_path,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "findings": [f.model_dump() for f in findings],
        "eval_suite": eval_suite.model_dump(),
        "metadata": {
            "runtime_seconds": elapsed,
            "model": actual_model,
        },
    }

    if output_file:
        with open(output_file, "w") as f:
            json.dump(output_data, f, indent=2, default=str)
        logger.info(f"Results saved to: {output_file}")

    return output_data
