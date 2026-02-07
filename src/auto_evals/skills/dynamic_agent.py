"""Dynamic agent spawning skill for orchestrator agents."""

import logging
from typing import (
    Any,
    Optional,
)

from langchain_core.tools import tool

from auto_evals.deep_agents import create_deep_agent
from auto_evals.skills.base import Skill


logger = logging.getLogger(__name__)


def create_dynamic_agent_spawner_skill(
    model: str,
    available_skills: list[Skill],
) -> Skill:
    """Create a dynamic agent spawner skill.

    This skill allows the orchestrator to spawn new specialized deep agents
    on-the-fly based on the specific needs of the task.

    Args:
        model: Model string to use for spawned agents
        available_skills: List of skills that spawned agents can use

    Returns:
        Configured DynamicAgentSpawnerSkill with spawn_agent tool
    """

    @tool
    def spawn_agent(
        agent_name: str,
        agent_purpose: str,
        agent_task: str,
        skill_names: list[str],
    ) -> str:
        """Spawn a new specialized deep agent to handle a specific task.

        Use this when you need a specialized agent that doesn't exist yet,
        or when you need focused analysis on a specific aspect of the codebase.

        Args:
            agent_name: Name for the new agent (e.g., "security-analyzer")
            agent_purpose: Clear description of what this agent specializes in
            agent_task: The specific task to assign to this agent
            skill_names: List of skill names the agent needs (e.g., ["Code Analysis", "GitHub Analysis"])

        Returns:
            Result from the spawned agent
        """
        logger.info(f"Spawning new agent: {agent_name}")
        logger.info(f"Purpose: {agent_purpose}")
        logger.info(f"Requested skills: {skill_names}")

        # Find requested skills
        selected_skills = []
        for skill_name in skill_names:
            for skill in available_skills:
                if skill.name.lower() == skill_name.lower():
                    selected_skills.append(skill)
                    break

        if not selected_skills:
            return f"Error: No matching skills found for {skill_names}"

        # Collect all tools from selected skills
        tools = []
        context_parts = [agent_purpose]

        for skill in selected_skills:
            tools.extend(skill.get_tools())
            context_parts.append(skill.get_context())

        system_prompt = "\n\n".join(context_parts)

        try:
            # Create the new deep agent
            agent = create_deep_agent(
                model=model,
                tools=tools,
                system_prompt=system_prompt,
                name=agent_name,
            )

            # Invoke the agent with the task
            result = agent.invoke({
                "messages": [{"role": "user", "content": agent_task}]
            })

            last_message = result.get("messages", [])[-1] if result.get("messages") else None
            if last_message:
                return getattr(last_message, "content", str(last_message))

            return "Agent completed but returned no response"

        except Exception as e:
            logger.error(f"Failed to spawn agent {agent_name}: {e}")
            return f"Error spawning agent: {e}"

    return Skill(
        name="Dynamic Agent Spawner",
        description="Spawn new specialized deep agents on-demand to handle specific tasks",
        tools=[spawn_agent],
        context="""
You have the ability to spawn new specialized deep agents when needed.
Use this capability when:
- You need focused analysis on a specific aspect (e.g., security, performance, testing)
- The existing subagents don't cover a specific domain
- You want parallel analysis by multiple specialized agents
- You need a fresh perspective on a particular problem

The spawned agent will be a full deep agent with access to the skills you specify.
""",
    )


DynamicAgentSpawnerSkill = create_dynamic_agent_spawner_skill
