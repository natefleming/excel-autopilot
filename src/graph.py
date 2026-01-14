"""LangGraph workflow definition for the Excel Processor."""

from typing import Literal

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from loguru import logger

from nodes import (
    analyzer_node,
    code_generator_node,
    executor_node,
    planner_node,
    validator_node,
)
from state import ExcelProcessorState, WorkflowStatus


def _should_continue_after_analysis(
    state: ExcelProcessorState,
) -> Literal["plan", "__end__"]:
    """Determine if we should continue after analysis.

    Args:
        state: Current workflow state.

    Returns:
        Next node to execute or END.
    """
    logger.info("")
    logger.info(">> TRANSITION: After Analysis")

    if state.get("status") == WorkflowStatus.FAILED.value:
        logger.warning("   Decision: Analysis FAILED → END")
        return END

    # If no issues found, we're done
    if not state.get("detected_issues"):
        logger.info("   Decision: No issues detected → END (file is clean!)")
        return END

    issue_count: int = len(state.get("detected_issues", []))
    logger.info(f"   Decision: {issue_count} issues found → PLAN")
    return "plan"


def _should_retry_code_generation(
    state: ExcelProcessorState,
) -> Literal["generate_code", "validate"]:
    """Determine if code generation should be retried after execution failure.

    Args:
        state: Current workflow state.

    Returns:
        'generate_code' if retry needed, 'validate' to continue.
    """
    logger.info("")
    logger.info(">> TRANSITION: After Execution")

    # Check if there were validation errors
    validation_errors = state.get("code_validation_errors", [])
    retry_count = state.get("code_generation_retries", 0)
    max_retries = state.get("max_code_generation_retries", 3)

    if validation_errors and retry_count < max_retries:
        logger.warning(
            f"   Decision: Code validation failed ({len(validation_errors)} errors) "
            f"→ RETRY code generation ({retry_count}/{max_retries})"
        )
        return "generate_code"

    if validation_errors and retry_count >= max_retries:
        logger.error(
            f"   Decision: Code validation failed, max retries reached "
            f"({retry_count}/{max_retries}) → continue to VALIDATE"
        )
    else:
        logger.info("   Decision: Execution successful → VALIDATE")

    return "validate"


def _should_continue_after_validation(
    state: ExcelProcessorState,
) -> Literal["analyze", "__end__"]:
    """Determine next step after validation.

    Args:
        state: Current workflow state.

    Returns:
        Next node to execute or END.
    """
    logger.info("")
    logger.info(">> TRANSITION: After Validation")

    if state.get("status") == WorkflowStatus.FAILED.value:
        logger.error("   Decision: Validation FAILED → END")
        return END

    if state.get("validation_passed"):
        logger.info("   Decision: Validation PASSED → END (success!)")
        return END

    # Check if we should retry
    iteration: int = state.get("iteration_count", 0)
    max_iter: int = state.get("max_iterations", 3)

    if iteration < max_iter:
        remaining = len(state.get("remaining_issues", []))
        logger.info(
            f"   Decision: {remaining} issues remain, "
            f"iteration {iteration}/{max_iter} → RETRY (back to ANALYZE)"
        )
        return "analyze"

    logger.warning(f"   Decision: Max iterations ({max_iter}) reached → END")
    return END


def create_workflow() -> CompiledStateGraph:
    """Create the Excel Processor workflow graph.

    The workflow follows this pattern:
    1. Analyze - Detect issues in the Excel file
    2. Plan - Create a cleaning strategy
    3. Generate Code - Create Python code to fix issues
    4. Execute - Run the cleaning code
    5. Validate - Verify the results

    If validation fails and iterations remain, the workflow loops back to analysis.

    Returns:
        Compiled workflow graph.
    """
    # Create the state graph
    builder = StateGraph(ExcelProcessorState)

    # Add nodes
    builder.add_node("analyze", analyzer_node)
    builder.add_node("plan", planner_node)
    builder.add_node("generate_code", code_generator_node)
    builder.add_node("execute", executor_node)
    builder.add_node("validate", validator_node)

    # Add edges
    builder.add_edge(START, "analyze")

    # Conditional edge after analysis
    builder.add_conditional_edges(
        "analyze",
        _should_continue_after_analysis,
        {
            "plan": "plan",
            END: END,
        },
    )

    # Linear edges through the main pipeline
    builder.add_edge("plan", "generate_code")
    builder.add_edge("generate_code", "execute")

    # Conditional edge after execution (retry code gen or continue to validate)
    builder.add_conditional_edges(
        "execute",
        _should_retry_code_generation,
        {
            "generate_code": "generate_code",
            "validate": "validate",
        },
    )

    # Conditional edge after validation (loop back or end)
    builder.add_conditional_edges(
        "validate",
        _should_continue_after_validation,
        {
            "analyze": "analyze",
            END: END,
        },
    )

    # Compile the workflow
    workflow: CompiledStateGraph = builder.compile()

    logger.debug("Workflow created successfully")
    return workflow
