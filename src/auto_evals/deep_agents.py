"""Deep Agents SDK implementation using LangGraph.

This module provides a high-level interface for creating agents with subagent
delegation capabilities, built on top of LangGraph.

Supports multiple model providers:
- anthropic: Direct Anthropic API (requires ANTHROPIC_API_KEY)
- bedrock: AWS Bedrock via ChatBedrockConverse (requires AWS credentials)
"""

import logging
import os
from typing import (
    Annotated,
    Any,
    Callable,
    Optional,
    Sequence,
)

from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
)
from langchain_core.tools import tool
from langgraph.graph import END, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from typing_extensions import TypedDict


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)


class AgentState(TypedDict):
    """State for the deep agent.

    Uses Annotated with add_messages reducer to properly accumulate messages
    across agent and tool nodes. This is critical for Bedrock which requires
    tool_results to follow tool_use blocks.
    """

    messages: Annotated[Sequence[BaseMessage], add_messages]
    subagent_results: dict[str, Any]


def _parse_model_string(model_str: str) -> tuple[str, str]:
    """Parse model string in provider:model format.

    Args:
        model_str: Model string like "anthropic:claude-sonnet-4-5-20250929"

    Returns:
        Tuple of (provider, model_name)
    """
    if ":" in model_str:
        provider, model_name = model_str.split(":", 1)
        return provider, model_name
    return "anthropic", model_str


def _create_llm(
    model_str: str,
    region_name: Optional[str] = None,
) -> Any:
    """Create an LLM instance from model string.

    Args:
        model_str: Model in provider:model format
        region_name: AWS region for Bedrock (default: from AWS_REGION env var)

    Returns:
        Configured LLM instance

    Examples:
        # Anthropic direct API
        llm = _create_llm("anthropic:claude-sonnet-4-5-20250929")

        # AWS Bedrock
        llm = _create_llm("bedrock:us.anthropic.claude-sonnet-4-5-20250929-v1:0")
    """
    provider, model_name = _parse_model_string(model_str)
    region = region_name or os.getenv("AWS_REGION", "us-east-1")

    if provider == "bedrock":
        # Use ChatBedrockConverse for AWS Bedrock models
        try:
            from langchain_aws import ChatBedrockConverse

            logger.info(f"Creating ChatBedrockConverse with model: {model_name}")
            return ChatBedrockConverse(
                model_id=model_name,
                region_name=region,
            )
        except ImportError:
            logger.error(
                "langchain-aws not installed. Install with: pip install langchain-aws"
            )
            raise ImportError(
                "langchain-aws is required for Bedrock models. "
                "Install with: pip install langchain-aws"
            )
    else:
        # Default to Anthropic direct API
        try:
            from langchain_anthropic import ChatAnthropic

            logger.info(f"Creating ChatAnthropic with model: {model_name}")
            return ChatAnthropic(model=model_name)
        except ImportError:
            logger.error(
                "langchain-anthropic not installed. Install with: pip install langchain-anthropic"
            )
            raise ImportError(
                "langchain-anthropic is required for Anthropic models. "
                "Install with: pip install langchain-anthropic"
            )


def create_deep_agent(
    model: str,
    tools: Optional[list[Callable]] = None,
    system_prompt: str = "",
    subagents: Optional[list[dict[str, Any]]] = None,
    name: str = "deep-agent",
    skills: Optional[list[Any]] = None,
) -> Any:
    """Create a deep agent with optional subagent delegation.

    This function creates a LangGraph-based agent that can delegate tasks
    to specialized subagents using a built-in task() tool. Subagents are
    full deep agents themselves, not just LLM instances.

    Args:
        model: Model string in "provider:model" format
        tools: Optional list of tool functions (deprecated, use skills instead)
        system_prompt: System prompt for the agent
        subagents: Optional list of subagent configurations (each can be a deep agent)
        name: Name for the agent
        skills: Optional list of Skill objects providing capabilities

    Returns:
        Compiled LangGraph agent that can be invoked

    Example:
        agent = create_deep_agent(
            model="anthropic:claude-sonnet-4-5-20250929",
            skills=[CodeAnalysisSkill(), GitHubAnalysisSkill()],
            system_prompt="You are a research agent...",
            subagents=[
                {
                    "name": "analyst",
                    "description": "Analyzes code",
                    "system_prompt": "You analyze code...",
                    "skills": [CodeAnalysisSkill()]
                }
            ]
        )
        result = agent.invoke({"messages": [{"role": "user", "content": "..."}]})
    """
    logger.info(f"Creating deep agent: {name}")

    llm = _create_llm(model)
    subagent_configs = {s["name"]: s for s in (subagents or [])}
    subagent_instances = {}

    # Create subagents as full deep agents
    for sa_name, sa_config in subagent_configs.items():
        sa_model = sa_config.get("model", model)
        sa_skills = sa_config.get("skills", [])
        sa_tools = sa_config.get("tools", [])
        sa_system_prompt = sa_config.get("system_prompt", "")

        # Collect tools from skills (with deduplication)
        skill_tools = []
        sa_seen_tool_names: set[str] = set()
        skill_context = []
        for skill in sa_skills:
            for tool_item in skill.get_tools():
                tool_name = getattr(tool_item, "name", None) or getattr(tool_item, "__name__", str(tool_item))
                if tool_name not in sa_seen_tool_names:
                    skill_tools.append(tool_item)
                    sa_seen_tool_names.add(tool_name)
            skill_context.append(skill.get_context())

        # Combine skill context with system prompt
        full_system_prompt = sa_system_prompt
        if skill_context:
            full_system_prompt += "\n\n" + "\n".join(skill_context)

        # Create subagent as a full deep agent
        subagent_instances[sa_name] = create_deep_agent(
            model=sa_model,
            tools=skill_tools + sa_tools,
            system_prompt=full_system_prompt,
            name=sa_name,
        )

    @tool
    def task(
        name: str,
        task_description: str,
    ) -> str:
        """Delegate a task to a specialized subagent (full deep agent).

        Args:
            name: Name of the subagent to invoke
            task_description: Description of the task to perform

        Returns:
            Result from the subagent
        """
        if name not in subagent_configs:
            available = list(subagent_configs.keys())
            return f"Error: Unknown subagent '{name}'. Available: {available}"

        subagent = subagent_instances[name]

        logger.info(f"Delegating task to deep subagent: {name}")

        try:
            # Invoke the full deep agent
            result = subagent.invoke({
                "messages": [{"role": "user", "content": task_description}]
            })

            # Extract final response
            last_message = result.get("messages", [])[-1] if result.get("messages") else None
            if last_message:
                return getattr(last_message, "content", str(last_message))

            return "Subagent completed but returned no response"

        except Exception as e:
            logger.error(f"Subagent {name} failed: {e}")
            return f"Error from subagent {name}: {e}"

    # Collect tools from skills (with deduplication)
    skill_tools = []
    seen_tool_names: set[str] = set()
    skill_context_parts = []
    if skills:
        for skill in skills:
            for tool_item in skill.get_tools():
                # Get tool name for deduplication
                tool_name = getattr(tool_item, "name", None) or getattr(tool_item, "__name__", str(tool_item))
                if tool_name not in seen_tool_names:
                    skill_tools.append(tool_item)
                    seen_tool_names.add(tool_name)
            skill_context_parts.append(skill.get_context())

    # Build final system prompt with skill context
    final_system_prompt = system_prompt
    if skill_context_parts:
        final_system_prompt += "\n\n" + "\n".join(skill_context_parts)

    # Combine all tools
    agent_tools = skill_tools + (tools or [])
    if subagents:
        agent_tools.append(task)

    llm_with_tools = llm.bind_tools(agent_tools) if agent_tools else llm

    def agent_node(state: AgentState) -> dict:
        """Process messages and generate response.

        The add_messages reducer handles message accumulation, so we only
        return the new message(s) to be added to the state.
        """
        messages = list(state.get("messages", []))

        # Build the formatted messages for the LLM
        formatted_messages = []

        # Check if we need to add a system message (only if not already present)
        has_system_message = any(
            isinstance(msg, SystemMessage) or
            (isinstance(msg, dict) and msg.get("role") == "system")
            for msg in messages
        )

        if not has_system_message and final_system_prompt:
            formatted_messages.append(SystemMessage(content=final_system_prompt))

        for msg in messages:
            if isinstance(msg, dict):
                role = msg.get("role", "user")
                content = msg.get("content", "")
                if role == "user":
                    formatted_messages.append(HumanMessage(content=content))
                elif role == "assistant":
                    formatted_messages.append(AIMessage(content=content))
                elif role == "system":
                    formatted_messages.append(SystemMessage(content=content))
            else:
                # Pass through LangChain message objects (including ToolMessage)
                formatted_messages.append(msg)

        response = llm_with_tools.invoke(formatted_messages)

        # Return only the new response - add_messages reducer will append it
        return {"messages": [response]}

    def should_continue(state: AgentState) -> str:
        """Determine if we should continue to tools or end."""
        messages = state.get("messages", [])
        if not messages:
            return END

        last_message = messages[-1]
        if hasattr(last_message, "tool_calls") and last_message.tool_calls:
            return "tools"
        return END

    graph = StateGraph(AgentState)
    graph.add_node("agent", agent_node)

    if agent_tools:
        graph.add_node("tools", ToolNode(agent_tools))

    graph.set_entry_point("agent")

    if agent_tools:
        graph.add_conditional_edges(
            "agent",
            should_continue,
            {
                "tools": "tools",
                END: END,
            },
        )
        graph.add_edge("tools", "agent")
    else:
        graph.add_edge("agent", END)

    compiled = graph.compile()

    skill_names = [s.name for s in (skills or [])]
    logger.info(
        f"Deep agent '{name}' created with {len(agent_tools)} tools, "
        f"{len(skills or [])} skills {skill_names}, "
        f"{len(subagents or [])} subagents"
    )

    return compiled
