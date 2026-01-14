"""Excel processing tools for the agentic data pipeline.

This module provides LangChain tools for reading, writing, analyzing,
validating, and executing code on Excel files.
"""

# Dataclasses and helpers
from tools.helpers import (
    CodeExecutionResult,
    ExcelFileInfo,
    ImageInfo,
    SheetInfo,
    ValidationResult,
    clean_dataframe_structure,
    clean_numeric_string,
    clean_text_cell,
    compute_fingerprint,
    convert_excel_serial_to_date,
    convert_to_datetime,
    convert_to_numeric,
    drop_empty_rows,
    ensure_parent_dir,
    extract_images_from_sheet,
    fill_missing_values,
    filter_rows,
    find_header_row,
    get_cell_anchor,
    infer_dtype_str,
    normalize_email,
    normalize_phone,
    read_excel_skip_to_header,
    remove_duplicates,
    rename_columns,
    reorder_columns,
    replace_value,
    safe_convert_to_string,
    score_to_grade,
    standardize_date,
    standardize_text,
    trim_all_columns,
)

# Reading tools
from tools.readers import (
    get_column_values,
    get_sheet_dimensions,
    get_unique_values,
    read_excel_file,
    read_sheet_data,
)

# Writing tools
from tools.writers import write_excel_file

# Analysis tools
from tools.analysis import (
    check_value_consistency,
    detect_empty_rows,
    detect_patterns,
    find_anomalies,
    find_outliers,
    get_column_statistics,
)

# Validation tools
from tools.validation import (
    get_data_quality_score,
    validate_excel_data,
)

# Execution tools
from tools.execution import execute_python_code

# Code validation
from tools.code_validator import (
    ValidationError as CodeValidationError,
    ValidationResult as CodeValidationResult,
    ast_check_undefined,
    compile_check,
    pyflakes_check,
    validate_generated_code,
)

# Utility tools
from tools.utilities import (
    compare_excel_files,
    create_backup,
)


__all__ = [
    # Dataclasses
    "ImageInfo",
    "SheetInfo",
    "ExcelFileInfo",
    "ValidationResult",
    "CodeExecutionResult",
    # Helper functions - core
    "get_cell_anchor",
    "extract_images_from_sheet",
    "infer_dtype_str",
    "compute_fingerprint",
    "ensure_parent_dir",
    "score_to_grade",
    # Helper functions - text cleaning
    "safe_convert_to_string",
    "standardize_text",
    "clean_text_cell",
    "clean_numeric_string",
    "normalize_phone",
    "normalize_email",
    "trim_all_columns",
    # Helper functions - dates
    "standardize_date",
    "convert_to_datetime",
    # Helper functions - DataFrame manipulation
    "remove_duplicates",
    "fill_missing_values",
    "replace_value",
    "drop_empty_rows",
    "convert_to_numeric",
    "rename_columns",
    "reorder_columns",
    "filter_rows",
    # Helper functions - Excel structure
    "find_header_row",
    "read_excel_skip_to_header",
    "convert_excel_serial_to_date",
    "clean_dataframe_structure",
    # Reading tools
    "read_excel_file",
    "read_sheet_data",
    "get_column_values",
    "get_sheet_dimensions",
    "get_unique_values",
    # Writing tools
    "write_excel_file",
    # Analysis tools
    "get_column_statistics",
    "find_outliers",
    "detect_patterns",
    "detect_empty_rows",
    "check_value_consistency",
    "find_anomalies",
    # Validation tools
    "validate_excel_data",
    "get_data_quality_score",
    # Execution tools
    "execute_python_code",
    # Utility tools
    "create_backup",
    "compare_excel_files",
    # Code validation
    "CodeValidationError",
    "CodeValidationResult",
    "compile_check",
    "ast_check_undefined",
    "pyflakes_check",
    "validate_generated_code",
]
