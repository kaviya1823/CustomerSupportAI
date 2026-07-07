from langgraph.graph import StateGraph, END
from workflows.state import SupportState
from agents.voice_agent import voice_agent
from agents.intent_agent import intent_agent
from agents.follow_up_agent import follow_up_agent
from agents.troubleshooting_agent import troubleshooting_agent
from agents.escalation_agent import escalation_agent
from config.settings import logger

# Routing helpers
def route_after_intent(state: SupportState) -> str:
    """Routes the conversation from the Intent Detection Agent."""
    if state.get("escalation_required", False):
        logger.info("[Routing] Intent Agent flagged escalation. Routing to Escalation Agent.")
        return "escalation"
    else:
        logger.info("[Routing] Intent Agent completed. Routing to Troubleshooting Agent.")
        return "troubleshoot"

def route_after_follow_up(state: SupportState) -> str:
    """Routes the conversation from the Follow-up Question Agent."""
    if state.get("escalation_required", False):
        logger.info("[Routing] Follow-up Agent flagged escalation. Routing to Escalation Agent.")
        return "escalation"
    elif state.get("follow_up_question") is not None:
        logger.info("[Routing] Follow-up Agent generated a question. Terminating graph turn to wait for user.")
        return "end"
    else:
        logger.info("[Routing] Follow-up Agent completed. Routing to Troubleshooting Agent.")
        return "troubleshoot"

def route_after_troubleshooting(state: SupportState) -> str:
    """Routes the conversation from the Troubleshooting Agent."""
    if state.get("escalation_required", False):
        logger.info("[Routing] Troubleshooting Agent flagged escalation. Routing to Escalation Agent.")
        return "escalation"
    else:
        logger.info("[Routing] Troubleshooting completed. Terminating graph turn.")
        return "end"

# Build StateGraph
workflow = StateGraph(SupportState)

# Add Nodes
workflow.add_node("voice", voice_agent)
workflow.add_node("intent", intent_agent)
workflow.add_node("follow_up", follow_up_agent)
workflow.add_node("troubleshoot", troubleshooting_agent)
workflow.add_node("escalation", escalation_agent)

# Set Entry Point
workflow.set_entry_point("voice")

# Add standard edges
workflow.add_edge("voice", "intent")

# Add conditional edges
workflow.add_conditional_edges(
    "intent",
    route_after_intent,
    {
        "escalation": "escalation",
        "troubleshoot": "troubleshoot"
    }
)

workflow.add_conditional_edges(
    "follow_up",
    route_after_follow_up,
    {
        "escalation": "escalation",
        "troubleshoot": "troubleshoot",
        "end": END
    }
)

workflow.add_conditional_edges(
    "troubleshoot",
    route_after_troubleshooting,
    {
        "escalation": "escalation",
        "end": END
    }
)

# Escalation always terminates the AI workflow
workflow.add_edge("escalation", END)

# Compile graph
compiled_graph = workflow.compile()
logger.info("LangGraph workflow compiled successfully.")
