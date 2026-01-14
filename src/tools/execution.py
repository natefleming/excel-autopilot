"""Code execution tool for data cleaning operations."""

import json
import sys
import traceback
from io import StringIO
from pathlib import Path
from typing import Any

import mlflow
import pandas as pd
from langchain.tools import tool
from loguru import logger

from tools.code_validator import validate_generated_code
from tools.helpers import (
    CodeExecutionResult,
    clean_dataframe_structure,
    clean_numeric_string,
    clean_text_cell,
    convert_excel_serial_to_date,
    convert_to_datetime,
    convert_to_numeric,
    drop_empty_rows,
    ensure_parent_dir,
    fill_missing_values,
    filter_rows,
    find_header_row,
    normalize_email,
    normalize_phone,
    read_excel_skip_to_header,
    remove_duplicates,
    rename_columns,
    reorder_columns,
    replace_value,
    safe_convert_to_string,
    standardize_date,
    standardize_text,
    trim_all_columns,
)


@tool
@mlflow.trace(name="execute_python_code", span_type="tool")
def execute_python_code(
    code: str,
    input_file_path: str | None = None,
    output_file_path: str | None = None,
) -> str:
    """Execute Python code for data cleaning operations.

    This tool executes Python code in a controlled environment with access to
    pandas, numpy, and openpyxl. The code should operate on Excel data.

    Args:
        code: Python code to execute. The code has access to:

              Variables:
              - `input_file_path`: Path to the input Excel file
              - `output_file_path`: Path where output should be saved

              Modules (already imported):
              - `pd` (pandas), `np` (numpy), `Path`, `re`, `json`, `math`, `copy`
              - `datetime`, `date`, `timedelta`
              - `load_workbook`, `Workbook`, `dataframe_to_rows` (openpyxl)

              Helper Functions:
              - `_now_ts()` - Get current timestamp string
              - `_ensure_parent_dir(path)` - Create parent directories
              - `_clean_text_cell(value)` - Clean text (strip, normalize spaces)
              - `_clean_numeric_string(value)` - Extract numeric chars
              - `_normalize_phone(value)` - Normalize phone to digits
              - `_normalize_email(value)` - Normalize email (lowercase)
              - `_trim_all_columns(df)` - Trim whitespace from all string columns
              - `_standardize_text(value, case)` - Standardize text case
              - `_standardize_date(value, format)` - Parse and format dates
              - `_convert_to_datetime(df, column, format)` - Convert column to datetime
              - `_convert_to_numeric(df, column)` - Convert column to numeric
              - `_remove_duplicates(df, subset)` - Remove duplicate rows
              - `_fill_missing_values(df, column, strategy)` - Fill nulls
              - `_replace_value(df, column, old, new)` - Replace values
              - `_drop_empty_rows(df, subset)` - Drop all-null rows
              - `_rename_columns(df, mapping)` - Rename columns
              - `_reorder_columns(df, order)` - Reorder columns
              - `_filter_rows(df, column, condition, value)` - Filter rows

        input_file_path: Path to the input Excel file (available as variable in code).
        output_file_path: Path for output file (available as variable in code).

    Returns:
        JSON string with execution result including output and any errors.
    """
    import copy
    import math
    import re

    import numpy as np
    import openpyxl
    from datetime import datetime, date, timedelta
    from openpyxl import load_workbook, Workbook
    from openpyxl.utils.dataframe import dataframe_to_rows
    from openpyxl.styles import Font, Alignment, PatternFill, Border

    # Capture stdout
    old_stdout = sys.stdout
    sys.stdout = captured_output = StringIO()

    # Helper function for timestamps
    def _now_ts() -> str:
        """Get current timestamp as string."""
        return datetime.now().strftime("%Y%m%d_%H%M%S")

    # Prepare execution environment with helper functions and common imports
    exec_globals: dict[str, Any] = {
        # Core modules
        "pd": pd,
        "np": np,
        "Path": Path,
        "re": re,
        "json": json,
        "math": math,
        "copy": copy,
        # datetime
        "datetime": datetime,
        "date": date,
        "timedelta": timedelta,
        # openpyxl
        "openpyxl": openpyxl,
        "load_workbook": load_workbook,
        "Workbook": Workbook,
        "dataframe_to_rows": dataframe_to_rows,
        "Font": Font,
        "Alignment": Alignment,
        "PatternFill": PatternFill,
        "Border": Border,
        # File paths
        "input_file_path": input_file_path,
        "output_file_path": output_file_path,
        # Builtins
        "__builtins__": __builtins__,
        # Pre-loaded helper functions - file/path helpers
        "_ensure_parent_dir": ensure_parent_dir,
        "_now_ts": _now_ts,
        # Text cleaning helpers
        "_safe_convert_to_string": safe_convert_to_string,
        "_standardize_text": standardize_text,
        "_clean_text_cell": clean_text_cell,
        "_clean_numeric_string": clean_numeric_string,
        "_normalize_phone": normalize_phone,
        "_normalize_email": normalize_email,
        "_trim_all_columns": trim_all_columns,
        # Date helpers
        "_standardize_date": standardize_date,
        "_convert_to_datetime": convert_to_datetime,
        # DataFrame manipulation helpers
        "_remove_duplicates": remove_duplicates,
        "_fill_missing_values": fill_missing_values,
        "_replace_value": replace_value,
        "_drop_empty_rows": drop_empty_rows,
        "_convert_to_numeric": convert_to_numeric,
        "_rename_columns": rename_columns,
        "_reorder_columns": reorder_columns,
        "_filter_rows": filter_rows,
        # Excel structure helpers
        "_find_header_row": find_header_row,
        "_read_excel_skip_to_header": read_excel_skip_to_header,
        "_convert_excel_serial_to_date": convert_excel_serial_to_date,
        "_clean_dataframe_structure": clean_dataframe_structure,
    }

    # Build set of known names for validation and later filtering
    # Capture this BEFORE exec so we can identify new variables added by the code
    pre_loaded_names = set(exec_globals.keys())
    known_names = pre_loaded_names.copy()

    # Validate code before execution
    validation_result = validate_generated_code(code, known_names)

    if not validation_result.is_valid:
        logger.error(
            f"Code validation failed at stage: {validation_result.stage_passed}"
        )

        # Format validation errors for output
        error_details = []
        for err in validation_result.errors:
            error_details.append(f"  Line {err.line}: [{err.error_type}] {err.message}")

        error_msg = f"Code validation failed:\n" + "\n".join(error_details)

        result_dict = {
            "success": False,
            "output": "",
            "error": error_msg,
            "variables": {},
            "validation_errors": [e.to_dict() for e in validation_result.errors],
            "validation_stage": validation_result.stage_passed,
        }

        sys.stdout = old_stdout
        return json.dumps(result_dict, indent=2)

    logger.info("Code validation passed, executing...")

    try:
        # Execute the validated code
        # Use exec_globals for both globals and locals so that function definitions
        # are accessible to other functions (avoids NameError for nested calls)
        exec(code, exec_globals)

        output = captured_output.getvalue()

        # Get variable summaries (only new names added by the executed code)
        variables: dict[str, str] = {}
        for name, value in exec_globals.items():
            # Skip pre-loaded names and private names
            if name in pre_loaded_names or name.startswith("_"):
                continue
            try:
                if isinstance(value, pd.DataFrame):
                    variables[name] = (
                        f"DataFrame({len(value)} rows, {len(value.columns)} cols)"
                    )
                elif isinstance(value, pd.Series):
                    variables[name] = f"Series({len(value)} items)"
                elif isinstance(value, (list, dict, set)):
                    variables[name] = f"{type(value).__name__}({len(value)} items)"
                elif callable(value):
                    variables[name] = f"<function {name}>"
                else:
                    variables[name] = str(value)[:100]
            except Exception:
                variables[name] = f"<{type(value).__name__}>"

        result = CodeExecutionResult(
            success=True,
            output=output,
            error=None,
            variables=variables,
        )

        logger.info("Code executed successfully")
        return json.dumps(result.to_dict(), indent=2)

    except Exception as e:
        error_msg = f"{type(e).__name__}: {e}\n{traceback.format_exc()}"
        logger.error(f"Code execution failed: {error_msg}")

        result = CodeExecutionResult(
            success=False,
            output=captured_output.getvalue(),
            error=error_msg,
            variables={},
        )

        return json.dumps(result.to_dict(), indent=2)

    finally:
        sys.stdout = old_stdout
