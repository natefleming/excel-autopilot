"""Planner agent for creating data cleaning strategies."""

from langchain.agents import create_agent
from langchain.agents.middleware import ModelRequest, dynamic_prompt
from langchain.agents.structured_output import ToolStrategy
from langgraph.graph.state import CompiledStateGraph

from agents.base import (
    get_llm,
    get_model_retry_middleware,
)
from schemas import CleaningPlan
from state import ExcelProcessorState

# User message template for the planner agent
PLANNER_USER_MESSAGE = (
    "Create a detailed cleaning plan to address the {issue_count} detected issues. "
    "Prioritize steps by severity and dependency."
)


@dynamic_prompt
def planner_prompt(request: ModelRequest) -> str:
    """Generate dynamic system prompt for the planner agent.

    Incorporates detected issues and file context into the prompt.
    """
    state = request.state
    file_path = state.get("input_file_path", "unknown")
    detected_issues = state.get("detected_issues", [])
    issues_summary = state.get("issues_summary", "")
    iteration = state.get("iteration_count", 0)

    # Format issues for the prompt
    issues_text = _format_issues_for_planning(detected_issues)

    return f"""You are an Excel Data Cleaning Planner responsible for creating comprehensive cleaning strategies.

Current file: {file_path}
Planning iteration: {iteration + 1}

Detected Issues:
{issues_text}

Issues Summary:
{issues_summary if issues_summary else "No summary available."}

Your responsibilities:
- Review the analysis results and design a step-by-step cleaning plan
- Prioritize cleaning operations based on dependencies and impact
  (e.g., remove duplicates before standardizing formats)
- Specify the exact transformations needed for each issue
- Consider data preservation and create backup recommendations
- Define validation criteria for each cleaning step

Common operations to consider (in order):
1. STRUCTURAL (DO THIS FIRST):
   - If file has title/metadata rows before headers, use `_read_excel_skip_to_header()` to load correctly
   - Remove ONLY completely empty rows (where ALL columns are empty) using `_drop_empty_rows()`
   - Do NOT remove rows just because one column is missing - keep rows with partial data
   - This prevents duplicate header issues in the output
2. MISSING VALUES (column-specific):
   - For NUMERIC columns: fill NaN/None/N/A with 0 using `df[column].fillna(0)`
   - For CATEGORICAL columns: impute with mode using `_fill_missing_values(df, column, 'mode')`
3. TEXT STANDARDIZATION: Fix spelling/typos, standardize case (title case for names)
4. DATE NORMALIZATION: Convert Excel serial numbers (5-digit integers) to dates, standardize formats
5. VALUE STANDARDIZATION: Map inconsistent values to canonical forms (e.g., "Complted" → "Completed")
6. DEDUPLICATION: Remove duplicate rows

CRITICAL: For files with title rows before headers, the FIRST step must be to use the 
`_read_excel_skip_to_header()` helper function instead of `pd.read_excel()`. This automatically 
detects and handles the header row, preventing duplicate headers in output.
7. FILTERING: Filter rows with missing data. 

For each cleaning step, you must specify:
1. step_number: Order of execution (1, 2, 3, ...)
2. operation: What to do (e.g., "remove duplicate rows", "standardize date format to YYYY-MM-DD")
3. target: Which sheet/column to apply it to
4. details: Specific implementation details
5. expected_outcome: What should be true after this step
6. validation_criteria: How to verify success
7. risk_level: Potential for data loss (low, medium, high, critical)

Your plan should be specific enough for a code generator to implement without ambiguity.
Consider edge cases and ensure the plan maintains data integrity.
"""


def _format_issues_for_planning(issues: list[dict]) -> str:
    """Format detected issues for the planning prompt."""
    if not issues:
        return "No issues detected."

    formatted = []
    for i, issue in enumerate(issues, 1):
        issue_type = issue.get("type", "unknown")
        description = issue.get("description", "No description")
        severity = issue.get("severity", "unknown")
        location = issue.get("location", "unknown")
        count = issue.get("count", "N/A")

        formatted.append(
            f"{i}. **{issue_type}** [{severity}]\n"
            f"   Location: {location}\n"
            f"   Count: {count}\n"
            f"   Description: {description}"
        )

    return "\n\n".join(formatted)


def create_planner_agent() -> CompiledStateGraph:
    """Create the planner agent with structured output.

    The planner doesn't need tools - it creates a plan based on
    the analysis results provided in the state.

    Returns:
        Compiled agent graph for planning cleaning operations.
    """
    agent: CompiledStateGraph = create_agent(
        model=get_llm(),
        tools=[],  # Planner works with state data only
        middleware=[
            get_model_retry_middleware(),
            planner_prompt,
        ],
        state_schema=ExcelProcessorState,
        response_format=ToolStrategy(CleaningPlan),
    )

    return agent
