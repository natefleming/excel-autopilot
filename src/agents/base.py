"""Base configuration for Excel Processor agents."""

import os
from typing import Any

from databricks_langchain import ChatDatabricks
from langchain.agents.middleware import ModelRetryMiddleware
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AnyMessage, HumanMessage
from loguru import logger

# Default model configuration
DEFAULT_MODEL = "databricks-claude-sonnet-4"
DEFAULT_TEMPERATURE = 0.1


def get_llm(
    model: str | None = None,
    temperature: float | None = None,
) -> BaseChatModel:
    """Get the configured LLM instance.

    Args:
        model: Model name to use. Defaults to DEFAULT_MODEL or DATABRICKS_MODEL env var.
        temperature: Temperature for generation. Defaults to DEFAULT_TEMPERATURE.

    Returns:
        Configured ChatDatabricks instance.
    """
    model_name = model or os.environ.get("DATABRICKS_MODEL", DEFAULT_MODEL)
    temp = temperature if temperature is not None else DEFAULT_TEMPERATURE

    logger.debug(f"Initializing LLM: model={model_name}, temperature={temp}")

    return ChatDatabricks(model=model_name, temperature=temp)


def get_agent_config() -> dict[str, Any]:
    """Get common agent configuration.

    Returns:
        Dictionary with common agent settings.
    """
    return {
        "max_iterations": int(os.environ.get("AGENT_MAX_ITERATIONS", "10")),
    }


def get_model_retry_middleware() -> ModelRetryMiddleware:
    """Get configured model retry middleware for handling rate limits.

    The middleware automatically retries failed model calls with exponential
    backoff, which is useful for handling transient rate limit errors.

    Returns:
        Configured ModelRetryMiddleware instance.
    """
    max_retries = int(os.environ.get("LLM_MAX_RETRIES", "5"))
    initial_delay = float(os.environ.get("LLM_INITIAL_DELAY", "1.0"))
    backoff_factor = float(os.environ.get("LLM_BACKOFF_FACTOR", "2.0"))

    logger.debug(
        f"Configuring model retry middleware: "
        f"max_retries={max_retries}, "
        f"initial_delay={initial_delay}s, "
        f"backoff_factor={backoff_factor}"
    )

    return ModelRetryMiddleware(
        max_retries=max_retries,
        initial_delay=initial_delay,
        backoff_factor=backoff_factor,
    )


def _has_human_message(messages: list[AnyMessage]) -> bool:
    """Check if the messages list contains a HumanMessage.

    Args:
        messages: List of LangChain messages.

    Returns:
        True if a HumanMessage exists in the list.
    """
    for msg in messages:
        if isinstance(msg, HumanMessage):
            return True
    return False


def inject_user_message_into_state(
    state: dict[str, Any],
    template: str,
) -> dict[str, Any]:
    """Inject a user message into state's messages if none exists.

    This ensures the agent has a user message to respond to. The message
    is added to state["messages"] so it persists across the agent's internal loop.

    Args:
        state: Current workflow state (will be copied, not mutated).
        template: Message template with optional placeholders for:
            - {input_file_path}: Path to the input Excel file
            - {output_file_path}: Path to the output Excel file
            - {issue_count}: Number of detected issues

    Returns:
        Updated state dict with user message in messages list.
    """
    messages: list[AnyMessage] = list(state.get("messages") or [])

    # Only inject if no user messages exist
    if _has_human_message(messages):
        return state

    # Format the template with state values
    input_path: str = state.get("input_file_path", "input.xlsx")
    output_path: str = state.get("output_file_path", "output.xlsx")
    detected_issues: list[dict[str, Any]] = state.get("detected_issues", [])

    try:
        user_msg = template.format(
            input_file_path=input_path,
            output_file_path=output_path,
            issue_count=len(detected_issues),
        )
    except KeyError:
        user_msg = template

    logger.debug(f"Injecting user message into state: {user_msg[:100]}...")

    # Create new state with injected message
    new_state = dict(state)
    new_state["messages"] = messages + [HumanMessage(content=user_msg)]
    return new_state
