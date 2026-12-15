from typing import TypedDict


class AgentState(TypedDict):

    question: str

    dag_id: str

    next_agent: str

    answer: str

    agent: str