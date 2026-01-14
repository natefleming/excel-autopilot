"""Analyzer agent for detecting data quality issues in Excel files."""

from langchain.agents import create_agent
from langchain.agents.middleware import ModelRequest, dynamic_prompt
from langchain.agents.structured_output import ToolStrategy
from langgraph.graph.state import CompiledStateGraph

from agents.base import (
    get_llm,
    get_model_retry_middleware,
)
from schemas import AnalysisResult
from state import ExcelProcessorState

# User message template for the analyzer agent
ANALYZER_USER_MESSAGE = (
    "Analyze the Excel file at '{input_file_path}' for data quality issues. "
    "Use the available tools to examine the file structure, data types, and values. "
    "Identify any problems that need to be fixed."
)
from tools import (
    check_value_consistency,
    detect_empty_rows,
    detect_patterns,
    find_outliers,
    get_column_statistics,
    get_column_values,
    read_excel_file,
    read_sheet_data,
)


@dynamic_prompt
def analyzer_prompt(request: ModelRequest) -> str:
    """Generate dynamic system prompt for the analyzer agent.

    Incorporates runtime state information into the prompt to provide
    context about the current file and iteration.
    """
    state = request.state
    file_path = state.get("input_file_path", "unknown")
    iteration = state.get("iteration_count", 0)
    previous_issues = state.get("detected_issues", [])

    # Build context about previous iterations
    iteration_context = ""
    if iteration > 0 and previous_issues:
        iteration_context = f"""
This is iteration {iteration + 1} of the analysis.
Previously detected issues that may still need attention:
{_format_previous_issues(previous_issues)}

Focus on verifying if previous issues have been resolved and identifying any new issues.
"""

    return f"""You are an Excel Data Analyzer specializing in identifying data quality issues in spreadsheets.

Current file: {file_path}
Analysis iteration: {iteration + 1}
{iteration_context}

Available Tools:
- read_excel_file: Get overview of file structure, sheets, columns
- read_sheet_data: Read actual data from a sheet
- get_column_values: Get values from a specific column
- get_column_statistics: Get statistical analysis (mean, median, min, max, nulls)
- find_outliers: Detect statistical outliers using IQR or z-score method
- detect_patterns: Find pattern inconsistencies (date formats, case, whitespace)
- detect_empty_rows: Find rows that are completely empty or whitespace-only
- check_value_consistency: Find similar values that may be typos/duplicates

Your responsibilities:
1. First, use read_excel_file to understand the file structure
2. Use detect_empty_rows to find and report empty/whitespace-only rows
3. For each column, use get_column_statistics to assess data quality
4. For numeric columns, use find_outliers to detect anomalies
5. Use detect_patterns to find formatting inconsistencies
6. Use check_value_consistency for text columns to find potential duplicates

Identify data quality issues including:
- Missing values in specific columns (report which columns have missing data)
  * For NUMERIC columns with NaN/None/N/A: these should be filled with 0
  * For CATEGORICAL columns with missing values: these should be imputed with mode
- Completely empty rows (ALL columns are empty/whitespace) - these should be removed
- Note: Rows with SOME missing values should NOT be removed, only filled
- Duplicate rows or values
- Inconsistent formatting (dates, numbers, text, case)
- Excel serial numbers in date columns (5-digit integers like 45321 that represent dates)
- Data type mismatches within columns
- Spelling errors and typos in text columns (e.g., "Complted" → "Completed")
- Invalid entries and outliers
- Structural problems:
  * Title/report name rows before the actual headers (e.g., "Monthly Sales Report - Q1 2024")
  * Merged cells at the top of the file
  * Header row not on row 1 (data starts after metadata rows)
- Inconsistent capitalization (e.g., "COMPLETED" vs "Completed")

CRITICAL: If the file has title rows or metadata before the actual column headers, 
report this as a "structural_problems" issue with severity "high" and note which row 
contains the actual headers (e.g., "Headers are on row 3, rows 1-2 contain title/metadata").

Document your findings clearly with specific examples and locations

IMPORTANT: After using tools to analyze the file, you MUST provide your final analysis.
For each issue found, specify:
- The type of issue (use standard types: missing_values, empty_rows,duplicates, inconsistent_formatting, data_type_mismatch, invalid_entries, outliers, structural_problems, or other)
- The severity (critical, high, medium, low)
- The location (sheet name, column name, row range)
- Specific examples of the issue

Be thorough but concise. Focus on actionable insights that will guide the cleaning process.
"""


def _format_previous_issues(issues: list[dict]) -> str:
    """Format previous issues for inclusion in prompt."""
    if not issues:
        return "None"

    formatted = []
    for i, issue in enumerate(issues[:5], 1):  # Limit to 5 issues
        issue_type = issue.get("type", "unknown")
        description = issue.get("description", "No description")
        severity = issue.get("severity", "unknown")
        formatted.append(f"  {i}. [{severity}] {issue_type}: {description}")

    if len(issues) > 5:
        formatted.append(f"  ... and {len(issues) - 5} more issues")

    return "\n".join(formatted)


def create_analyzer_agent() -> CompiledStateGraph:
    """Create the analyzer agent with Excel reading and analysis tools.

    Returns:
        Compiled agent graph for analyzing Excel files.
    """
    tools = [
        # Basic reading
        read_excel_file,
        read_sheet_data,
        get_column_values,
        # Advanced analysis
        get_column_statistics,
        find_outliers,
        detect_patterns,
        detect_empty_rows,
        check_value_consistency,
    ]

    agent: CompiledStateGraph = create_agent(
        model=get_llm(),
        tools=tools,
        middleware=[
            get_model_retry_middleware(),
            analyzer_prompt,
        ],
        state_schema=ExcelProcessorState,
        response_format=ToolStrategy(AnalysisResult),
    )

    return agent
