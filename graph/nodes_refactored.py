"""Refactored graph nodes following LangGraph best practices with ReAct pattern"""

import logging
from typing import Any, Dict

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.prebuilt import ToolNode

from app.tools import get_appointments, update_appointment_status, verify_patient
from graph.llm_manager import LLMManager
from graph.models import (
    ChatbotState,
    GeneralResponse,
    UserData,
    UserDataExtraction,
)

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Define tools list for binding
TOOLS = [get_appointments, update_appointment_status]


def introduction_node(state: ChatbotState) -> Dict[str, Any]:
    """Introduction node - LLM naturally greets and collects data using structured output"""
    messages = state["messages"]
    llm = LLMManager.get_structured_llm(UserDataExtraction, temperature=0.3)

    system_prompt = """You are a friendly healthcare appointment assistant. Your role is to:
1. Greet users warmly and professionally
2. Collect their personal information: full name, phone number, and date of birth
3. Be conversational and helpful

Analyze the conversation and determine if the user has provided all required information (full_name, phone_number, date_of_birth).

If all information is complete:
- Set data_complete to true
- Extract the information into the respective fields
- Provide a friendly message acknowledging receipt
- Read the user's date of birth and normalize it to the format YYYY-MM-DD

If information is missing:
- Set data_complete to false
- Set missing fields to null
- Provide a natural message asking for the missing information"""

    try:
        conversation = [SystemMessage(content=system_prompt)] + messages
        extraction_result = llm.invoke(conversation)

        if extraction_result.data_complete:
            try:
                user_data = UserData(
                    full_name=extraction_result.full_name,
                    phone_number=extraction_result.phone_number,
                    date_of_birth=extraction_result.date_of_birth,
                )
                return {
                    "user_data": user_data.model_dump(),
                    "messages": AIMessage(content=extraction_result.message),
                }
            except Exception as e:
                logger.error(f"Validation error: {e}")
                error_llm = LLMManager.get_structured_llm(GeneralResponse)
                error_response = error_llm.invoke(
                    [
                        SystemMessage(
                            content="You are a healthcare assistant. The user provided information but it's not in the correct format. Ask them politely to provide their full name, a 10-digit phone number, and date of birth in YYYY-MM-DD format."
                        )
                    ]
                )
                return {"messages": AIMessage(content=error_response.message)}
        else:
            return {"messages": AIMessage(content=extraction_result.message)}

    except Exception as e:
        logger.error(f"LLM error in introduction_node: {e}")
        fallback_llm = LLMManager.get_structured_llm(GeneralResponse)
        try:
            fallback_response = fallback_llm.invoke(
                [
                    SystemMessage(
                        content="You are a healthcare assistant experiencing technical difficulties. Apologize politely and ask the user to try again or provide their information."
                    )
                ]
            )
            return {"messages": AIMessage(content=fallback_response.message)}
        except Exception:
            return {
                "messages": AIMessage(
                    content="Hello! I'm your healthcare assistant. How can I help you today?"
                )
            }


def auth_node(state: ChatbotState) -> Dict[str, Any]:
    """Auth node - Verify patient with error handling"""
    user_data = state.get("user_data", {})

    if not user_data:
        llm = LLMManager.get_structured_llm(GeneralResponse, temperature=0.3)
        response = llm.invoke(
            [
                SystemMessage(
                    content="You are a healthcare assistant. The user needs to provide their personal information (name, phone, date of birth) before you can help them. Ask for this information politely."
                )
            ]
        )
        return {"messages": AIMessage(content=response.message)}

    # Verify against database with error handling
    try:
        verification_result = verify_patient.invoke(user_data)

        if not verification_result:
            raise ValueError("Verification tool returned None")

    except Exception as e:
        logger.error(f"Error calling verify_patient tool: {e}")
        return {
            "user_verified": False,
            "messages": AIMessage(
                content="I'm experiencing technical difficulties verifying your information. Please try again later or contact our office."
            ),
        }

    llm = LLMManager.get_llm(temperature=0.3)

    if verification_result.get("verified"):
        system_prompt = f"""You are a healthcare assistant. The user {verification_result['name']} has been successfully verified in our system. Welcome them back warmly and ask how you can help them with their appointments today."""

        try:
            response = llm.invoke(
                [
                    SystemMessage(content=system_prompt),
                    HumanMessage(
                        content="Please welcome me back and ask how you can help."
                    ),
                ]
            )
            return {
                "user_verified": True,
                "user_data": {**user_data, "user_id": verification_result["user_id"]},
                "messages": response,
            }
        except Exception as e:
            logger.error(f"LLM error in auth_node: {e}")
            return {
                "user_verified": True,
                "user_data": {**user_data, "user_id": verification_result["user_id"]},
                "messages": AIMessage(
                    content="Welcome back! How can I help you with your appointments today?"
                ),
            }
    else:
        system_prompt = """You are a healthcare assistant. The user's information could not be verified in our system. Politely let them know that you couldn't find their information and suggest they contact the office for assistance."""

        try:
            response = llm.invoke(
                [
                    SystemMessage(content=system_prompt),
                    HumanMessage(
                        content="I tried to verify my information but it wasn't found."
                    ),
                ]
            )
            return {"user_verified": False, "messages": response}
        except Exception as e:
            logger.error(f"LLM error in auth_node: {e}")
            return {
                "user_verified": False,
                "messages": AIMessage(
                    content="I couldn't verify your information. Please contact our office."
                ),
            }


def agent_node(state: ChatbotState) -> Dict[str, Any]:
    """
    ReAct agent node - Uses bind_tools for automatic tool calling

    This is the main conversational agent that:
    1. Understands user intent
    2. Automatically decides when to call tools
    3. Handles tool results and continues conversation
    """

    if not state.get("user_verified"):
        llm = LLMManager.get_structured_llm(GeneralResponse)
        response = llm.invoke(
            [
                SystemMessage(
                    content="You are a healthcare assistant. The user needs to verify their identity before accessing appointment information. Ask them politely to provide their verification details."
                )
            ]
        )
        return {"messages": AIMessage(content=response.message)}

    messages = state["messages"]
    user_data = state.get("user_data", {})
    user_id = user_data.get("user_id")

    # Get LLM and bind tools for automatic calling
    llm = LLMManager.get_llm(temperature=0.1)
    llm_with_tools = llm.bind_tools(TOOLS)

    system_prompt = f"""You are a helpful healthcare appointment assistant for patient ID {user_id}.

You have access to the following tools:
- get_appointments: Retrieve the patient's appointments
- update_appointment_status: Update appointment status to "confirmed" or "cancelled"

Instructions:
1. Help users manage their appointments naturally and conversationally
2. When users ask to see their appointments, use get_appointments
3. When users want to confirm an appointment, use update_appointment_status with status="confirmed"
4. When users want to cancel an appointment, use update_appointment_status with status="cancelled"
5. Always be clear about which appointment you're working with
6. After completing an action, ask if there's anything else you can help with

Remember: You must use tools to access real appointment data. Always pass the patient_id ({user_id}) when calling get_appointments.

Be conversational, helpful, and proactive in using tools when needed."""

    try:
        conversation = [SystemMessage(content=system_prompt)] + messages
        response = llm_with_tools.invoke(conversation)

        return {"messages": response}

    except Exception as e:
        logger.error(f"LLM error in agent_node: {e}")
        return {
            "messages": AIMessage(
                content="I apologize, I'm having technical difficulties. How can I help you with your appointments?"
            )
        }


# Use LangGraph's prebuilt ToolNode for automatic tool execution
tools_node = ToolNode(TOOLS)


def format_appointments_for_display(appointments: list[dict]) -> str:
    """Helper function to format appointments nicely"""
    if not appointments:
        return "You have no scheduled appointments."

    formatted = []
    for apt in appointments:
        formatted.append(
            f"• {apt['type']} with Dr. {apt['doctor']}\n"
            f"  Date: {apt['date']} at {apt['time']}\n"
            f"  Status: {apt['status'].title()}\n"
            f"  ID: {apt['id']}"
        )

    return "\n\n".join(formatted)
