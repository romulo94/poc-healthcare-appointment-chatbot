"""
Graph construction and workflow definition

REFACTORED to follow LangGraph best practices:
- ReAct pattern with bind_tools for automatic tool calling
- Intelligent tool execution loops
- No dead ends - proper conversation flow
- Centralized LLM management
- Comprehensive error handling
"""

from langgraph.checkpoint.memory import InMemorySaver

# Keep old imports for backward compatibility if needed
from langgraph.graph import END, START, StateGraph

# Import refactored implementation
from graph.builder_refactored import create_healthcare_chatbot  # noqa: F401
from graph.models import ChatbotState

# Re-export the main function
__all__ = ["create_healthcare_chatbot", "create_healthcare_chatbot_legacy"]


def create_healthcare_chatbot_legacy():
    """
    DEPRECATED: Legacy implementation kept for reference
    Use create_healthcare_chatbot() instead which uses refactored version

    Issues with this approach:
    - Manual tool invocation instead of bind_tools
    - Dead ends after feature nodes
    - Code duplication (confirm/cancel)
    - No automatic tool calling loops
    - Multiple LLM instances
    """
    from graph.nodes import (
        auth_node,
        cancel_node,
        chatbot_node,
        confirm_node,
        introduction_node,
        list_node,
    )
    from graph.routing import (
        entry_point_routing,
        route_from_auth,
        route_from_chatbot,
        route_from_introduction,
    )

    workflow = StateGraph(ChatbotState)

    workflow.add_node("introduction", introduction_node)
    workflow.add_node("auth", auth_node)
    workflow.add_node("chatbot", chatbot_node)
    workflow.add_node("list", list_node)
    workflow.add_node("confirm", confirm_node)
    workflow.add_node("cancel", cancel_node)

    workflow.add_conditional_edges(
        START,
        entry_point_routing,
        {"chatbot": "chatbot", "introduction": "introduction"},
    )

    workflow.add_conditional_edges(
        "introduction", route_from_introduction, {"auth": "auth", END: END}
    )

    workflow.add_conditional_edges(
        "auth", route_from_auth, {"chatbot": "chatbot", END: END}
    )

    workflow.add_conditional_edges(
        "chatbot",
        route_from_chatbot,
        {"list": "list", "confirm": "confirm", "cancel": "cancel", END: END},
    )

    workflow.add_edge("list", END)
    workflow.add_edge("confirm", END)
    workflow.add_edge("cancel", END)

    memory = InMemorySaver()
    return workflow.compile(checkpointer=memory)
