import logging
from typing import Literal

from pydantic import BaseModel, Field

from config import get_llm
from prompts.prompt import ROUTER_PROMPT

logger = logging.getLogger(__name__)

DEFAULT_AGENT = "pipeline"


class Route(BaseModel):
    """The agent that should answer the question."""

    agent: Literal[
        "pipeline",
        "monitoring",
        "optimization",
        "documentation",
        "snowflake"
    ] = Field(description="The category of the user's question")


def router(state):

    # With include_raw, an answer that doesn't match Route gives
    # parsed=None instead of raising.
    chain = ROUTER_PROMPT | get_llm().with_structured_output(
        Route,
        include_raw=True
    )

    route = chain.invoke({"question": state["question"]})["parsed"]

    if route is None:
        logger.warning("Router gave no valid agent, using %s", DEFAULT_AGENT)
        return {"next_agent": DEFAULT_AGENT}

    return {"next_agent": route.agent}
