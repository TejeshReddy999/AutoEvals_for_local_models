"""Base skill class for deep agents."""

from typing import (
    Callable,
    Union,
)

from langchain_core.tools import BaseTool
from pydantic import BaseModel


class Skill(BaseModel):
    """A skill is a high-level capability composed of tools and context.

    Skills encapsulate related tools and provide a cohesive capability
    that agents can use to accomplish tasks.
    """

    name: str
    description: str
    tools: list[Union[Callable, BaseTool]]
    context: str = ""

    model_config = {"arbitrary_types_allowed": True}

    def get_tools(self) -> list[Union[Callable, BaseTool]]:
        """Get all tools associated with this skill.

        Returns:
            List of tool functions or LangChain tool objects
        """
        return self.tools

    def get_context(self) -> str:
        """Get context information for this skill.

        Returns:
            Context string to add to system prompt
        """
        if self.context:
            return f"\n\n## {self.name}\n{self.description}\n\n{self.context}"
        return f"\n\n## {self.name}\n{self.description}"
