"""
Graph construction following LangGraph best practices with ReAct pattern

Architecture:
- Uses bind_tools for automatic tool calling
- Implements ReAct loop (agent -> tools -> agent)
- Eliminates dead ends by looping back to agent
- Proper error handling throughout
"""

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from graph.models import ChatbotState
from graph.nodes_refactored import (
    agent_node,
    auth_node,
    introduction_node,
    tools_node,
)
from graph.routing_refactored import (
    entry_point_routing,
    route_from_auth,
    route_from_introduction,
    should_continue,
)


def create_healthcare_chatbot():
    """
    Create the healthcare chatbot with ReAct pattern

    Flow:
    1. START -> entry_point (routes to introduction or agent based on auth status)
    2. introduction -> auth -> agent
    3. agent -> should_continue -> tools OR continue OR END
    4. tools -> agent (ReAct loop)
    5. continue -> END

    The agent node uses bind_tools to automatically decide when to call tools.
    The tools node executes tools and returns results to messages.
    The loop continues until the agent doesn't call any tools.
    """

    workflow = StateGraph(ChatbotState)

    # Add all nodes
    workflow.add_node("introduction", introduction_node)
    workflow.add_node("auth", auth_node)
    workflow.add_node("agent", agent_node)  # Main ReAct agent with bind_tools
    workflow.add_node("tools", tools_node)  # Automatic tool execution

    # Smart entry point - skip intro/auth if already authenticated
    workflow.add_conditional_edges(
        START,
        entry_point_routing,
        {"agent": "agent", "introduction": "introduction"},
    )

    # Introduction -> Auth (conditional: if data collected)
    workflow.add_conditional_edges(
        "introduction", route_from_introduction, {"auth": "auth", END: END}
    )

    # Auth -> Agent (conditional: if verified)
    workflow.add_conditional_edges(
        "auth", route_from_auth, {"agent": "agent", END: END}
    )

    # Agent -> Tools/Continue/End (ReAct pattern)
    # This is the key: the agent decides if it needs to call tools
    workflow.add_conditional_edges(
        "agent",
        should_continue,
        {
            "tools": "tools",  # Agent wants to call tools
            "continue": END,  # Conversation continues naturally
            END: END,  # Explicit end
        },
    )

    # Tools -> Agent (complete the ReAct loop)
    # After tools execute, return to agent to process results
    workflow.add_edge("tools", "agent")

    # Compile with memory for thread persistence
    memory = InMemorySaver()
    return workflow.compile(checkpointer=memory)
