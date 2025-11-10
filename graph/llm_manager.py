"""LLM instance manager for reuse across nodes"""

import os

from dotenv import load_dotenv
from langchain_anthropic import ChatAnthropic

load_dotenv()


class LLMManager:
    """Singleton LLM instance manager to avoid recreating connections"""

    _instance = None
    _llm = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._llm = ChatAnthropic(
                model=os.getenv("DEFAULT_MODEL", "claude-3-7-sonnet-latest"),
                temperature=0.1,
                api_key=os.getenv("ANTHROPIC_API_KEY"),
            )
        return cls._instance

    @classmethod
    def get_llm(cls, temperature: float = 0.1):
        """Get base LLM instance with optional temperature override"""
        cls()  # Ensure instance is created
        if temperature != 0.1:
            # Return new instance with custom temperature
            return ChatAnthropic(
                model=os.getenv("DEFAULT_MODEL", "claude-3-7-sonnet-latest"),
                temperature=temperature,
                api_key=os.getenv("ANTHROPIC_API_KEY"),
            )
        return cls._llm

    @classmethod
    def get_structured_llm(cls, response_model, temperature: float = 0.1):
        """Get LLM bound to response model for structured output"""
        llm = cls.get_llm(temperature)
        return llm.with_structured_output(response_model)
