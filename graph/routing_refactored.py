"""Routing logic for graph transitions with ReAct pattern support"""

from langgraph.graph import END

from graph.models import ChatbotState


def route_from_introduction(state: ChatbotState) -> str:
    """Route from introduction based on whether user data was collected"""
    return "auth" if state.get("user_data") else END


def route_from_auth(state: ChatbotState) -> str:
    """Route from auth based on verification result"""
    return "agent" if state.get("user_verified") else END


def should_continue(state: ChatbotState) -> str:
    """
    Determine if we should continue the tool calling loop.

    This is the core of the ReAct pattern:
    - If the last message has tool_calls, route to tools node
    - Otherwise, check if conversation should end or continue
    """
    messages = state.get("messages", [])

    if not messages:
        return END

    last_message = messages[-1]

    # Check if the last message has tool calls
    if hasattr(last_message, "tool_calls") and last_message.tool_calls:
        return "tools"

    # Check for explicit end signals
    if hasattr(last_message, "content"):
        content = last_message.content.lower() if last_message.content else ""
        # User explicitly wants to end
        if any(
            phrase in content
            for phrase in [
                "goodbye",
                "bye",
                "exit",
                "quit",
                "that's all",
                "thank you, bye",
            ]
        ):
            return END

    # Continue conversation - loop back to agent
    return "continue"


def entry_point_routing(state: ChatbotState) -> str:
    """Smart entry: skip intro/auth if user already verified"""
    if state.get("user_verified") and state.get("user_data", {}).get("user_id"):
        return "agent"  # Skip to agent if already authenticated
    return "introduction"  # Normal flow for new users
