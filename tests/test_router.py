import pytest
from langchain_core.runnables import RunnableLambda

import graph.router as router_module


class FakeLLM:

    def __init__(self, parsed):
        self.parsed = parsed

    def with_structured_output(self, schema, include_raw):
        assert include_raw
        return RunnableLambda(
            lambda _: {"raw": None, "parsed": self.parsed}
        )


@pytest.mark.parametrize(
    "agent",
    ["pipeline", "monitoring", "optimization", "documentation", "snowflake"]
)
def test_routes_to_chosen_agent(monkeypatch, agent):
    route = router_module.Route(agent=agent)
    monkeypatch.setattr(router_module, "get_llm", lambda: FakeLLM(route))
    assert router_module.router({"question": "q"}) == {"next_agent": agent}


def test_invalid_answer_uses_default(monkeypatch):
    monkeypatch.setattr(router_module, "get_llm", lambda: FakeLLM(None))
    assert router_module.router({"question": "q"}) == {
        "next_agent": router_module.DEFAULT_AGENT
    }
