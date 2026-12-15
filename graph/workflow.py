from langgraph.graph import END, StateGraph

from graph.nodes import NODES
from graph.router import router
from graph.state import AgentState

graph = StateGraph(AgentState)

graph.add_node("router", router)
graph.set_entry_point("router")

for name, node in NODES.items():
    graph.add_node(name, node)
    graph.add_edge(name, END)

graph.add_conditional_edges(
    "router",
    lambda state: state["next_agent"],
    list(NODES)
)

app = graph.compile()
