"""Validator agent for verifying cleaning results."""

from langchain.agents import create_agent
from langchain.agents.middleware import ModelRequest, dynamic_prompt
from langchain.agents.structured_output import ToolStrategy
from langgraph.graph.state import CompiledStateGraph

from agents.base import (
    get_llm,
    get_model_retry_middleware,
)
from schemas import ValidationResult
from state import ExcelProcessorState

# User message template for the validator agent
VALIDATOR_USER_MESSAGE = (
    "Validate the cleaned output file at '{output_file_path}'. "
    "Check if the original issues have been resolved and no new issues were introduced."
)
from tools import (
    get_column_values,
    get_data_quality_score,
    read_excel_file,
    read_sheet_data,
    validate_excel_data,
)


@dynamic_prompt
def validator_prompt(request: ModelRequest) -> str:
    """Generate dynamic system prompt for the validator agent.

    Incorporates execution results and original issues into the prompt.
    """
    state = request.state
    output_file = state.get("output_file_path", "output.xlsx")
    original_issues = state.get("detected_issues", [])
    execution_results = state.get("execution_results", {})
    iteration = state.get("iteration_count", 0)
    max_iterations = state.get("max_iterations", 3)

    issues_text = _format_original_issues(original_issues)
    results_text = _format_execution_results(execution_results)

    return f"""You are an Excel Data Validation Specialist responsible for verifying cleaning results.

Output file to validate: {output_file}
Validation iteration: {iteration + 1} of {max_iterations}

Original Issues Detected:
{issues_text}

Execution Results:
{results_text}

Your responsibilities:
1. Read and examine the cleaned output file using available tools
2. Verify that all original issues have been addressed
3. Check for any new issues introduced by the cleaning process
4. Validate data quality improvements
5. Determine if the cleaning was successful

Available Tools:
- read_excel_file: Get overview of the cleaned file structure
- read_sheet_data: Examine specific sheet contents
- get_column_values: Check specific column values
- validate_excel_data: Run automated validation checks (nulls, duplicates, types)
- get_data_quality_score: Calculate overall quality score (0-1) with letter grade

Validation Steps:
1. Use read_excel_file to get an overview of the cleaned file
2. Use get_data_quality_score to calculate the quality score
3. Use validate_excel_data to run automated quality checks
4. For each original issue, verify it has been resolved
5. Check if any new issues were introduced

Validation Criteria:
- **Issue Resolution**: Were all original issues fixed?
- **Data Integrity**: Is the data structure intact?
- **No New Issues**: Did cleaning introduce any problems?
- **Quality Improvement**: Has the quality score improved?

IMPORTANT: 
- Use get_data_quality_score to objectively measure improvement!
- Set passed=True only if all critical and high severity issues are resolved
- Set passed=False if significant issues remain or new critical issues were introduced
- Be thorough but practical - minor issues shouldn't block success
"""


def _format_original_issues(issues: list[dict]) -> str:
    """Format original issues for validation context."""
    if not issues:
        return "No issues were originally detected."

    formatted = []
    for i, issue in enumerate(issues, 1):
        if isinstance(issue, dict):
            issue_type = issue.get("type", "unknown")
            severity = issue.get("severity", "unknown")
            description = issue.get("description", "No description")
            formatted.append(f"{i}. [{severity}] {issue_type}: {description}")
        else:
            formatted.append(f"{i}. {issue}")

    return "\n".join(formatted)


def _format_execution_results(results: dict) -> str:
    """Format execution results for validation context."""
    if not results:
        return "No execution results available."

    if isinstance(results, dict):
        status = results.get("status", "unknown")
        summary = results.get("summary", "")
        return f"Status: {status}\nSummary: {summary}"

    return str(results)[:500]


def create_validator_agent() -> CompiledStateGraph:
    """Create the validator agent with validation tools and structured output.

    Returns:
        Compiled agent graph for validating cleaning results.
    """
    tools = [
        read_excel_file,
        read_sheet_data,
        get_column_values,
        validate_excel_data,
        get_data_quality_score,  # Calculate overall quality
    ]

    agent: CompiledStateGraph = create_agent(
        model=get_llm(),
        tools=tools,
        middleware=[
            get_model_retry_middleware(),
            validator_prompt,
        ],
        state_schema=ExcelProcessorState,
        response_format=ToolStrategy(ValidationResult),
    )

    return agent
