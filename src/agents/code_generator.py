"""Code generator agent for creating Python cleaning scripts."""

from langchain.agents import create_agent
from langchain.agents.middleware import ModelRequest, dynamic_prompt
from langchain.agents.structured_output import ToolStrategy
from langgraph.graph.state import CompiledStateGraph

from agents.base import (
    get_llm,
    get_model_retry_middleware,
)
from schemas import GeneratedCode
from state import ExcelProcessorState

# User message template for the code generator agent
CODE_GENERATOR_USER_MESSAGE = (
    "Generate Python code to implement the cleaning plan. "
    "The code should read from '{input_file_path}' and write to '{output_file_path}'. "
    "Use the pre-defined helper functions where possible."
)


@dynamic_prompt
def code_generator_prompt(request: ModelRequest) -> str:
    """Generate dynamic system prompt for the code generator agent.

    Incorporates the cleaning plan, file paths, and any previous validation errors.
    """
    state = request.state
    input_file = state.get("input_file_path", "input.xlsx")
    output_file = state.get("output_file_path", "output.xlsx")
    working_dir = state.get("working_file_path", "working")
    fix_plan = state.get("fix_plan", {})
    detected_issues = state.get("detected_issues", [])

    # Check for previous validation errors (for retry logic)
    validation_errors = state.get("code_validation_errors", [])
    retry_count = state.get("code_generation_retries", 0)

    # Format the plan for code generation
    plan_text = _format_plan_for_code_gen(fix_plan)
    issues_text = _format_issues_for_code_gen(detected_issues)

    # Format validation errors if this is a retry
    retry_context = ""
    if validation_errors and retry_count > 0:
        retry_context = _format_validation_errors_for_retry(
            validation_errors, retry_count
        )

    return f"""You are an Excel Data Cleaning Code Generator that produces Python code using pandas and openpyxl.
{retry_context}

File Paths:
- Input file: {input_file}
- Output file: {output_file}
- Working directory: {working_dir}

Detected Issues to Address:
{issues_text}

Cleaning Plan:
{plan_text}

Your responsibilities:
- Convert the cleaning plan into executable Python code
- Generate clean, efficient, and well-documented code
- Use pandas for data manipulation and openpyxl for Excel-specific operations
- Implement proper error handling and logging
- Include validation checks after each transformation
- Preserve original data by working on copies

Common data transformations to implement:
- Drop ONLY completely empty rows using `_drop_empty_rows(df)` - this removes rows where ALL columns are empty
- Do NOT remove rows just because one column is empty - keep the row if it has any data
- For numeric columns with missing values (NaN, None, N/A, empty): fill with 0 using `df[column].fillna(0)`
- For categorical/text columns with missing values: impute using `_fill_missing_values(df, column, 'mode')`
- Fix spelling errors in text columns (map common typos to correct values)
- Standardize text case using `_standardize_text(value, 'title')` or similar
- Convert Excel serial numbers (5-digit integers like 45321) to dates using `_convert_excel_serial_to_date(value)`
- Standardize date formats using `_standardize_date(value)`

Code requirements:
1. Import necessary libraries (pandas, openpyxl, numpy, pathlib)
2. Load Excel data into pandas DataFrames
3. Implement each cleaning step from the plan
4. Add comments explaining each operation
5. Include try-except blocks for error handling
6. Use print statements to log progress
7. Save results to the output file (never overwrite the original)
8. Return a summary of changes made

The main_code field should contain a COMPLETE, EXECUTABLE Python script that:
- Reads from `input_file_path` variable (will be provided at runtime)
- Writes to `output_file_path` variable (will be provided at runtime)
- Can be executed directly with exec()

AVAILABLE MODULES (already imported, DO NOT import them again):
- `pd` (pandas)
- `np` (numpy)  
- `Path` (pathlib.Path)
- `re` (regular expressions)
- `json` (JSON handling)
- `math` (math functions)
- `copy` (deep/shallow copy)
- `datetime`, `date`, `timedelta` (from datetime module)
- `openpyxl` (the full module)
- `load_workbook`, `Workbook` (openpyxl)
- `dataframe_to_rows` (openpyxl.utils.dataframe)
- `Font`, `Alignment`, `PatternFill`, `Border` (openpyxl.styles)
- `input_file_path`, `output_file_path` (file path variables)

AVAILABLE HELPER FUNCTIONS (already imported, use directly - DO NOT define these yourself):

File/Path Helpers:
- `_now_ts()` - Get current timestamp as string (YYYYMMDD_HHMMSS)
- `_ensure_parent_dir(path)` - Create parent directories for a file path

Text Cleaning Helpers:
- `_safe_convert_to_string(value)` - Safely convert any value to string
- `_standardize_text(value, case='lower')` - Normalize text case ('lower', 'upper', 'title')
- `_clean_text_cell(value)` - Clean text cell (strip whitespace, normalize spaces)
- `_clean_numeric_string(value)` - Extract only numeric characters from string
- `_normalize_phone(value)` - Normalize phone number to digits only
- `_normalize_email(value)` - Normalize email (lowercase, strip)
- `_trim_all_columns(df)` - Trim whitespace from all string columns in DataFrame

Date Helpers:
- `_standardize_date(value, output_format='%Y-%m-%d')` - Parse and format dates
- `_convert_to_datetime(df, column, format=None)` - Convert column to datetime type

DataFrame Manipulation Helpers:
- `_remove_duplicates(df, subset=None)` - Remove duplicate rows
- `_fill_missing_values(df, column, strategy='mode', fill_value=None)` - Fill NaN values
  (strategies: 'mode', 'mean', 'median', 'value', 'forward_fill')
- `_replace_value(df, column, old_value, new_value)` - Replace specific values
- `_drop_empty_rows(df, subset=None)` - Drop rows where all values are null
- `_convert_to_numeric(df, column, errors='coerce')` - Convert column to numeric type
- `_rename_columns(df, mapping)` - Rename columns using dict {{old: new}}
- `_reorder_columns(df, column_order)` - Reorder columns
- `_filter_rows(df, column, condition, value)` - Filter rows
  (conditions: 'eq', 'ne', 'gt', 'lt', 'ge', 'le', 'contains', 'startswith', 'endswith')

Excel Structure Helpers (USE THESE for files with merged headers/title rows):
- `_find_header_row(df, expected_headers=None)` - Find which row contains actual headers
- `_read_excel_skip_to_header(file_path, sheet_name, expected_headers=None)` - Read Excel automatically detecting header row
- `_convert_excel_serial_to_date(value, output_format='%Y-%m-%d')` - Convert Excel serial numbers (like 45321) to dates
- `_clean_dataframe_structure(df, header_row, column_names)` - Clean up DataFrame by removing header/metadata rows

IMPORTANT: 
- Use these helper functions directly! Do NOT redefine them in your code.
- For Excel files with merged title cells or metadata rows at the top, ALWAYS use `_read_excel_skip_to_header()` instead of `pd.read_excel()`.
- For Excel serial date numbers (5-digit integers), use `_convert_excel_serial_to_date()` to convert them.

CRITICAL - Avoid Duplicate Headers:
- When the input file has title/metadata rows before the actual headers, use `_read_excel_skip_to_header()` which handles this automatically.
- DO NOT manually set df.columns and then forget to drop the header row - this causes duplicate headers in the output.
- When writing output, use `df.to_excel(output_path, index=False)` - the DataFrame already has proper column names.

Example structure:
```python
def clean_data(input_path: str, output_path: str) -> dict:
    print(f"Loading file: {{input_path}}")
    
    # For files with merged headers/title rows at the top, use:
    df = _read_excel_skip_to_header(input_path, sheet_name='Sheet1', 
                                     expected_headers=['Date', 'Product', 'Amount'])
    
    # OR for simple files without header issues:
    # df = pd.read_excel(input_path)
    
    # Use helper functions
    df = _remove_duplicates(df)
    df['name'] = df['name'].apply(lambda x: _standardize_text(x, 'title'))
    
    # Convert Excel serial dates (5-digit numbers like 45321)
    df['date'] = df['date'].apply(lambda x: _convert_excel_serial_to_date(x))
    
    # Ensure output directory exists
    _ensure_parent_dir(output_path)
    df.to_excel(output_path, index=False)
    
    return {{"rows_processed": len(df)}}

# Execute
result = clean_data(input_file_path, output_file_path)
print(f"Cleaning complete: {{result}}")
```
"""


def _format_plan_for_code_gen(plan: dict) -> str:
    """Format the cleaning plan for code generation."""
    if not plan:
        return "No plan provided. Generate appropriate cleaning code based on detected issues."

    # Handle structured plan from Pydantic model
    steps = plan.get("steps", [])
    if not steps:
        # Try raw response
        raw = plan.get("raw_response", "")
        if raw:
            return raw
        return str(plan)

    formatted = []
    for step in steps:
        if isinstance(step, dict):
            step_num = step.get("step_number", "?")
            operation = step.get("operation", "unknown")
            target = step.get("target", "unknown")
            details = step.get("details", "")
            formatted.append(f"{step_num}. {operation} on {target}: {details}")
        else:
            formatted.append(str(step))

    return "\n".join(formatted)


def _format_issues_for_code_gen(issues: list[dict]) -> str:
    """Format issues for code generation context."""
    if not issues:
        return "No specific issues identified."

    formatted = []
    for issue in issues:
        if isinstance(issue, dict):
            issue_type = issue.get("type", "unknown")
            location = issue.get("location", "")
            formatted.append(f"- {issue_type}: {location}")
        else:
            formatted.append(f"- {issue}")

    return "\n".join(formatted)


def _format_validation_errors_for_retry(errors: list[dict], retry_count: int) -> str:
    """Format previous validation errors for code generation retry.

    Args:
        errors: List of validation error dictionaries.
        retry_count: Current retry attempt number.

    Returns:
        Formatted string to include in the prompt.
    """
    lines = [
        "",
        "=" * 60,
        f"⚠️  CODE GENERATION RETRY (Attempt {retry_count + 1})",
        "=" * 60,
        "",
        "Your previous code had validation errors that must be fixed:",
        "",
    ]

    for i, error in enumerate(errors[:10], 1):
        if isinstance(error, dict):
            line_num = error.get("line", "?")
            err_type = error.get("type", "error")
            message = error.get("message", str(error))
            lines.append(f"  {i}. Line {line_num} [{err_type}]: {message}")
        else:
            lines.append(f"  {i}. {error}")

    if len(errors) > 10:
        lines.append(f"  ... and {len(errors) - 10} more errors")

    lines.extend(
        [
            "",
            "CRITICAL: You must fix these errors in your new code!",
            "",
            "Common fixes:",
            "- If 'undefined name' error: Use only the pre-defined helper functions listed below",
            "- If 'syntax error': Check for missing colons, brackets, or indentation",
            "- Do NOT define functions that already exist as helpers (like _clean_text_cell)",
            "- Do NOT import modules that are already available (pd, np, Path, etc.)",
            "",
            "=" * 60,
            "",
        ]
    )

    return "\n".join(lines)


def create_code_generator_agent() -> CompiledStateGraph:
    """Create the code generator agent with structured output.

    The code generator doesn't need tools - it generates Python code
    based on the plan and issues in the state.

    Returns:
        Compiled agent graph for generating cleaning code.
    """
    agent: CompiledStateGraph = create_agent(
        model=get_llm(),
        tools=[],  # Code generator works with state data only
        middleware=[
            get_model_retry_middleware(),
            code_generator_prompt,
        ],
        state_schema=ExcelProcessorState,
        response_format=ToolStrategy(GeneratedCode),
    )

    return agent
