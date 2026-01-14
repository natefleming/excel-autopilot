"""Node functions for the Excel Processor workflow.

These are thin wrappers that invoke the specialized agents and
transform the structured responses into state updates.
"""

import json
from typing import Any

import mlflow
from langchain_core.messages import BaseMessage
from langgraph.graph.state import CompiledStateGraph
from loguru import logger

from agents.analyzer import ANALYZER_USER_MESSAGE, create_analyzer_agent
from agents.base import inject_user_message_into_state
from agents.code_generator import CODE_GENERATOR_USER_MESSAGE, create_code_generator_agent
from agents.executor import EXECUTOR_USER_MESSAGE, create_executor_agent
from agents.planner import PLANNER_USER_MESSAGE, create_planner_agent
from agents.validator import VALIDATOR_USER_MESSAGE, create_validator_agent
from schemas import (
    AnalysisResult,
    CleaningPlan,
    ExecutionReport,
    GeneratedCode,
    ValidationResult,
)
from state import ExcelProcessorState, WorkflowStatus


def _log_separator(title: str) -> None:
    """Log a visual separator for node transitions."""
    logger.info("")
    logger.info("=" * 60)
    logger.info(f"  {title}")
    logger.info("=" * 60)


def _log_issues(issues: list[dict], title: str = "Detected Issues") -> None:
    """Log detected issues in a readable format."""
    if not issues:
        logger.info(f"{title}: None found")
        return

    logger.info(f"{title} ({len(issues)} total):")
    for i, issue in enumerate(issues[:10], 1):
        issue_type = issue.get("type", "unknown")
        severity = issue.get("severity", "unknown")
        location = issue.get("location", "")
        description = issue.get("description", "")[:100]
        logger.info(f"  {i}. [{severity.upper()}] {issue_type}")
        if location:
            logger.info(f"      Location: {location}")
        if description:
            logger.info(f"      {description}")

    if len(issues) > 10:
        logger.info(f"  ... and {len(issues) - 10} more issues")


def _log_plan_steps(steps: list[dict]) -> None:
    """Log cleaning plan steps."""
    if not steps:
        logger.info("Cleaning Plan: No steps defined")
        return

    logger.info(f"Cleaning Plan ({len(steps)} steps):")
    for step in steps:
        step_num = step.get("step_number", "?")
        operation = step.get("operation", "unknown")
        target = step.get("target", "")
        risk = step.get("risk_level", "low")
        logger.info(f"  Step {step_num}: {operation}")
        if target:
            logger.info(f"      Target: {target}")
        logger.info(f"      Risk: {risk}")


def _log_code_preview(code: str, max_lines: int = 50) -> None:
    """Log a preview of generated code as a single formatted block."""
    if not code:
        logger.info("Generated Code: None")
        return

    # Unescape common escape sequences that might be literal in the string
    # This handles cases where JSON serialization leaves escaped characters
    code = code.replace("\\n", "\n")
    code = code.replace("\\t", "\t")
    code = code.replace('\\"', '"')
    code = code.replace("\\'", "'")

    lines = code.split("\n")
    total_lines = len(lines)

    # Build the preview as a single string
    preview_lines = lines[:max_lines]
    truncation_notice = ""
    if total_lines > max_lines:
        truncation_notice = f"\n... ({total_lines - max_lines} more lines) ..."

    code_preview = "\n".join(preview_lines) + truncation_notice

    # Log header and code block in a single statement for cleaner output
    logger.info(
        f"Generated Code ({total_lines} lines):\n{'-' * 60}\n{code_preview}\n{'-' * 60}"
    )


def _log_execution_result(report: dict) -> None:
    """Log execution results."""
    status = report.get("status", "unknown")
    summary = report.get("summary", "")
    errors = report.get("errors", [])
    warnings = report.get("warnings", [])
    statistics = report.get("statistics", [])

    logger.info(f"Execution Status: {status}")

    if summary:
        logger.info(f"Summary: {summary[:200]}")

    if statistics:
        logger.info("Statistics:")
        for stat in statistics[:5]:
            name = stat.get("name", "")
            value = stat.get("value", "")
            logger.info(f"  - {name}: {value}")

    if errors:
        logger.error(f"Errors ({len(errors)}):")
        for error in errors[:5]:
            logger.error(f"  - {error[:200]}")

    if warnings:
        logger.warning(f"Warnings ({len(warnings)}):")
        for warning in warnings[:5]:
            logger.warning(f"  - {warning[:200]}")


def _log_validation_result(validation: ValidationResult) -> None:
    """Log validation results."""
    logger.info(f"Validation Status: {validation.status.value}")
    logger.info(f"Passed: {validation.passed}")

    if validation.summary:
        logger.info(f"Summary: {validation.summary[:200]}")

    if validation.quality_score_before or validation.quality_score_after:
        logger.info(
            f"Quality Score: {validation.quality_score_before:.2f} → "
            f"{validation.quality_score_after:.2f}"
        )

    if validation.issue_resolutions:
        resolved = sum(
            1
            for r in validation.issue_resolutions
            if r.resolution_status.value == "resolved"
        )
        total = len(validation.issue_resolutions)
        logger.info(f"Issues Resolved: {resolved}/{total}")

        for resolution in validation.issue_resolutions:
            status_icon = (
                "✓" if resolution.resolution_status.value == "resolved" else "✗"
            )
            logger.info(
                f"  {status_icon} {resolution.original_issue_type}: "
                f"{resolution.resolution_status.value}"
            )

    if validation.new_issues:
        logger.warning(f"New Issues Introduced ({len(validation.new_issues)}):")
        for issue in validation.new_issues:
            logger.warning(
                f"  - [{issue.severity.value}] {issue.type}: {issue.description[:100]}"
            )

    if validation.recommendations:
        logger.info("Recommendations:")
        for rec in validation.recommendations[:3]:
            logger.info(f"  - {rec}")


@mlflow.trace(name="analyzer_node", span_type="agent")
async def analyzer_node(state: ExcelProcessorState) -> dict[str, Any]:
    """Analyze the Excel file for data quality issues.

    Args:
        state: Current workflow state.

    Returns:
        State updates with detected issues from structured output.
    """
    _log_separator("ANALYZER NODE")
    logger.info(f"Input file: {state.get('input_file_path')}")
    logger.info(f"Iteration: {state.get('iteration_count', 0) + 1}")

    try:
        # Inject user message into state before invoking agent
        state_with_message = inject_user_message_into_state(state, ANALYZER_USER_MESSAGE)
        
        analyzer_agent: CompiledStateGraph = create_analyzer_agent()
        result = await analyzer_agent.ainvoke(state_with_message)

        # Get structured response directly
        analysis: AnalysisResult = result["structured_response"]

        # Convert Pydantic models to dicts for state storage
        detected_issues = [issue.model_dump() for issue in analysis.issues]

        # Log the results
        logger.info(f"Sheets analyzed: {', '.join(analysis.sheets_analyzed) or 'All'}")
        logger.info(f"Rows analyzed: {analysis.total_rows_analyzed}")
        logger.info(f"Columns analyzed: {analysis.total_columns_analyzed}")
        _log_issues(detected_issues)

        if analysis.summary:
            logger.info(f"Summary: {analysis.summary[:300]}")

        if analysis.recommended_priority:
            logger.info(
                f"Priority order: {', '.join(analysis.recommended_priority[:5])}"
            )

        return {
            "messages": result.get("messages", []),
            "detected_issues": detected_issues,
            "issues_summary": analysis.summary,
            "sheet_names": analysis.sheets_analyzed,
            "status": WorkflowStatus.ANALYZING.value,
        }

    except Exception as e:
        logger.error(f"Analysis failed: {e}")
        logger.exception("Full traceback:")
        return {
            "status": WorkflowStatus.FAILED.value,
            "error_message": f"Analysis failed: {e}",
        }


@mlflow.trace(name="planner_node", span_type="agent")
async def planner_node(state: ExcelProcessorState) -> dict[str, Any]:
    """Create a cleaning plan based on detected issues.

    Args:
        state: Current workflow state with detected issues.

    Returns:
        State updates with the fix plan from structured output.
    """
    _log_separator("PLANNER NODE")
    logger.info(f"Issues to address: {len(state.get('detected_issues', []))}")

    try:
        # Inject user message into state before invoking agent
        state_with_message = inject_user_message_into_state(state, PLANNER_USER_MESSAGE)
        
        planner_agent: CompiledStateGraph = create_planner_agent()
        result = await planner_agent.ainvoke(state_with_message)

        # Get structured response directly
        plan: CleaningPlan = result["structured_response"]

        # Convert to dict for state storage
        fix_plan = plan.model_dump()

        # Log the plan
        _log_plan_steps(fix_plan.get("steps", []))

        if plan.summary:
            logger.info(f"Plan Summary: {plan.summary[:200]}")

        logger.info(f"Estimated Row Impact: {plan.estimated_row_impact}")
        logger.info(f"Backup Recommendation: {plan.backup_recommendation}")

        return {
            "messages": result.get("messages", []),
            "fix_plan": fix_plan,
            "status": WorkflowStatus.PLANNING.value,
        }

    except Exception as e:
        logger.error(f"Planning failed: {e}")
        logger.exception("Full traceback:")
        return {
            "status": WorkflowStatus.FAILED.value,
            "error_message": f"Planning failed: {e}",
        }


@mlflow.trace(name="code_generator_node", span_type="agent")
async def code_generator_node(state: ExcelProcessorState) -> dict[str, Any]:
    """Generate Python code to implement the cleaning plan.

    Args:
        state: Current workflow state with the fix plan.

    Returns:
        State updates with generated code from structured output.
    """
    _log_separator("CODE GENERATOR NODE")

    plan = state.get("fix_plan", {})
    steps = plan.get("steps", [])
    logger.info(f"Generating code for {len(steps)} cleaning steps")

    try:
        # Inject user message into state before invoking agent
        state_with_message = inject_user_message_into_state(
            state, CODE_GENERATOR_USER_MESSAGE
        )
        
        code_generator_agent: CompiledStateGraph = create_code_generator_agent()
        result = await code_generator_agent.ainvoke(state_with_message)

        # Get structured response directly
        code: GeneratedCode = result["structured_response"]

        # Convert to dict for state storage
        generated_code = code.model_dump()

        # Log the generated code
        logger.info(
            f"Description: {code.description[:200] if code.description else 'N/A'}"
        )
        logger.info(
            f"Required imports: {', '.join(code.imports_required) or 'None specified'}"
        )
        logger.info(f"Helper functions: {len(code.helper_functions)}")

        _log_code_preview(code.main_code, max_lines=30)

        return {
            "messages": result.get("messages", []),
            "generated_code": generated_code,
            "status": WorkflowStatus.GENERATING_CODE.value,
        }

    except Exception as e:
        logger.error(f"Code generation failed: {e}")
        logger.exception("Full traceback:")
        return {
            "status": WorkflowStatus.FAILED.value,
            "error_message": f"Code generation failed: {e}",
        }


@mlflow.trace(name="executor_node", span_type="agent")
async def executor_node(state: ExcelProcessorState) -> dict[str, Any]:
    """Execute the generated cleaning code.

    Args:
        state: Current workflow state with generated code.

    Returns:
        State updates with execution results from structured output.
        If code validation fails, sets code_validation_errors for retry.
    """
    _log_separator("EXECUTOR NODE")

    generated_code = state.get("generated_code", {})
    code_length = len(generated_code.get("main_code", ""))
    retry_count = state.get("code_generation_retries", 0)
    max_retries = state.get("max_code_generation_retries", 3)

    logger.info(f"Executing generated code ({code_length} characters)")
    logger.info(f"Input: {state.get('input_file_path')}")
    logger.info(f"Output: {state.get('output_file_path')}")

    if retry_count > 0:
        logger.info(f"Code generation retry: {retry_count}/{max_retries}")

    try:
        # Inject user message into state before invoking agent
        state_with_message = inject_user_message_into_state(state, EXECUTOR_USER_MESSAGE)
        
        executor_agent: CompiledStateGraph = create_executor_agent()
        result = await executor_agent.ainvoke(state_with_message)

        # Get structured response directly
        report: ExecutionReport = result["structured_response"]

        # Convert to dict for state storage
        execution_results = report.model_dump()

        # Log the execution results
        _log_execution_result(execution_results)

        # Check if there were validation errors in the execution
        # Only check for validation errors if execution actually failed
        validation_errors: list[dict[str, Any]] = []

        if report.status.value == "failed":
            # Look for validation errors in the report's error messages
            for error in report.errors:
                if "validation" in error.lower() or "undefined" in error.lower():
                    validation_errors.append(
                        {
                            "type": "validation_error",
                            "message": error,
                        }
                    )

            # Also check the LATEST tool output (not all messages) for structured errors
            # Only do this if execution failed to avoid picking up stale errors
            messages = result.get("messages", [])
            if messages:
                # Check only the last few messages from this execution
                for message in messages[-5:]:
                    if isinstance(message, BaseMessage) and isinstance(
                        message.content, str
                    ):
                        if "validation_errors" in message.content:
                            try:
                                content = json.loads(message.content)
                                if content.get("validation_errors") and not content.get(
                                    "success", True
                                ):
                                    validation_errors.extend(
                                        content["validation_errors"]
                                    )
                            except (json.JSONDecodeError, TypeError):
                                pass

        # If validation errors found AND execution failed, increment retry counter
        if validation_errors:
            logger.warning(
                f"Code validation failed with {len(validation_errors)} error(s)"
            )
            for err in validation_errors[:5]:
                err_msg = err.get("message", str(err))
                err_line = err.get("line", "?")
                logger.warning(f"  Line {err_line}: {err_msg}")

            # Preserve backup_path if already created
            backup_path = state.get("backup_path", "")
            for message in result.get("messages", []):
                if isinstance(message, BaseMessage) and isinstance(
                    message.content, str
                ):
                    if "backup_path" in message.content:
                        try:
                            content = json.loads(message.content)
                            if content.get("success") and content.get("backup_path"):
                                backup_path = content["backup_path"]
                        except (json.JSONDecodeError, TypeError):
                            pass

            return {
                "messages": result.get("messages", []),
                "execution_results": execution_results,
                "backup_path": backup_path,
                "code_validation_errors": validation_errors,
                "code_generation_retries": retry_count + 1,
                "status": WorkflowStatus.GENERATING_CODE.value,  # Signal retry
            }

        # Extract backup path from tool outputs if created
        backup_path = state.get("backup_path", "")
        for message in result.get("messages", []):
            if isinstance(message, BaseMessage) and isinstance(message.content, str):
                if "backup_path" in message.content:
                    try:
                        content = json.loads(message.content)
                        if content.get("success") and content.get("backup_path"):
                            backup_path = content["backup_path"]
                            logger.info(f"Backup created: {backup_path}")
                    except (json.JSONDecodeError, TypeError):
                        pass

        # Clear validation errors on success
        return {
            "messages": result.get("messages", []),
            "execution_results": execution_results,
            "backup_path": backup_path,
            "code_validation_errors": [],
            "status": WorkflowStatus.EXECUTING.value,
        }

    except Exception as e:
        logger.error(f"Execution failed: {e}")
        logger.exception("Full traceback:")
        return {
            "status": WorkflowStatus.FAILED.value,
            "error_message": f"Execution failed: {e}",
        }


@mlflow.trace(name="validator_node", span_type="agent")
async def validator_node(state: ExcelProcessorState) -> dict[str, Any]:
    """Validate the cleaning results.

    Args:
        state: Current workflow state with execution results.

    Returns:
        State updates with validation status from structured output.
    """
    _log_separator("VALIDATOR NODE")

    iteration = state.get("iteration_count", 0)
    max_iterations = state.get("max_iterations", 3)
    logger.info(f"Validation iteration: {iteration + 1}/{max_iterations}")
    logger.info(f"Output file: {state.get('output_file_path')}")

    try:
        # Inject user message into state before invoking agent
        state_with_message = inject_user_message_into_state(
            state, VALIDATOR_USER_MESSAGE
        )
        
        validator_agent: CompiledStateGraph = create_validator_agent()
        result = await validator_agent.ainvoke(state_with_message)

        # Get structured response directly
        validation: ValidationResult = result["structured_response"]

        # Log the validation results
        _log_validation_result(validation)

        # Convert new issues to dict format for remaining_issues
        remaining_issues = [issue.model_dump() for issue in validation.new_issues]

        # Also include any unresolved original issues
        for resolution in validation.issue_resolutions:
            if resolution.resolution_status.value != "resolved":
                remaining_issues.append(
                    {
                        "type": resolution.original_issue_type,
                        "description": resolution.original_description,
                        "status": resolution.resolution_status.value,
                    }
                )

        # Increment iteration count
        iteration_count = iteration + 1

        # Log final status
        if validation.passed:
            logger.info("✓ VALIDATION PASSED - Workflow complete")
        else:
            if iteration_count < max_iterations:
                logger.warning(
                    f"✗ VALIDATION FAILED - Will retry "
                    f"({iteration_count}/{max_iterations} iterations used)"
                )
            else:
                logger.error(
                    f"✗ VALIDATION FAILED - Max iterations reached "
                    f"({iteration_count}/{max_iterations})"
                )

        return {
            "messages": result.get("messages", []),
            "validation_passed": validation.passed,
            "remaining_issues": remaining_issues,
            "iteration_count": iteration_count,
            "status": (
                WorkflowStatus.COMPLETED.value
                if validation.passed
                else WorkflowStatus.VALIDATING.value
            ),
        }

    except Exception as e:
        logger.error(f"Validation failed: {e}")
        logger.exception("Full traceback:")
        return {
            "status": WorkflowStatus.FAILED.value,
            "error_message": f"Validation failed: {e}",
        }
