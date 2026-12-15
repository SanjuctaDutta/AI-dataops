from agent.documentation_agent import DocumentationAgent
from agent.monitoring_agent import MonitoringAgent
from agent.optimization_agent import OptimizationAgent
from agent.pipeline_agent import PipelineAgent
from agent.snowflake_agent import SnowflakeAgent


def make_node(agent, name: str):

    def node(state):

        result = agent.run(state["dag_id"], state["question"])

        return {"answer": result["analysis"], "agent": name}

    return node


NODES = {
    "pipeline": make_node(PipelineAgent(), "Pipeline Agent"),
    "monitoring": make_node(MonitoringAgent(), "Monitoring Agent"),
    "optimization": make_node(OptimizationAgent(), "Optimization Agent"),
    "documentation": make_node(DocumentationAgent(), "Documentation Agent"),
    "snowflake": make_node(SnowflakeAgent(), "Snowflake Agent"),
}
