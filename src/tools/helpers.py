"""Shared dataclasses and utility functions for Excel tools."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd
from openpyxl.drawing.image import Image as OpenpyxlImage
from openpyxl.worksheet.worksheet import Worksheet


# =============================================================================
# Dataclasses
# =============================================================================


@dataclass
class ImageInfo:
    """Information about an image in an Excel file."""

    sheet_name: str
    anchor_cell: str
    width: int
    height: int
    image_index: int

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "sheet_name": self.sheet_name,
            "anchor_cell": self.anchor_cell,
            "width": self.width,
            "height": self.height,
            "image_index": self.image_index,
        }


@dataclass
class SheetInfo:
    """Information about a single worksheet."""

    name: str
    row_count: int
    column_count: int
    columns: list[str]
    dtypes: dict[str, str]
    sample_data: list[dict[str, Any]]
    merged_cells: list[str]
    has_images: bool
    image_count: int

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "name": self.name,
            "row_count": self.row_count,
            "column_count": self.column_count,
            "columns": self.columns,
            "dtypes": self.dtypes,
            "sample_data": self.sample_data,
            "merged_cells": self.merged_cells,
            "has_images": self.has_images,
            "image_count": self.image_count,
        }


@dataclass
class ExcelFileInfo:
    """Complete information about an Excel file."""

    file_path: str
    file_size_bytes: int
    sheet_count: int
    sheets: list[SheetInfo]
    images: list[ImageInfo]
    fingerprint: str  # Hash for similarity matching

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "file_path": self.file_path,
            "file_size_bytes": self.file_size_bytes,
            "sheet_count": self.sheet_count,
            "sheets": [s.to_dict() for s in self.sheets],
            "images": [i.to_dict() for i in self.images],
            "fingerprint": self.fingerprint,
        }

    def get_summary(self) -> str:
        """Get a human-readable summary of the file."""
        lines = [
            f"File: {self.file_path}",
            f"Size: {self.file_size_bytes / 1024:.1f} KB",
            f"Sheets: {self.sheet_count}",
            f"Total Images: {len(self.images)}",
            "",
        ]

        for sheet in self.sheets:
            lines.append(f"Sheet '{sheet.name}':")
            lines.append(f"  - Rows: {sheet.row_count}, Columns: {sheet.column_count}")
            lines.append(f"  - Columns: {', '.join(sheet.columns[:10])}")
            if len(sheet.columns) > 10:
                lines.append(f"    ... and {len(sheet.columns) - 10} more")
            if sheet.merged_cells:
                lines.append(f"  - Merged cells: {len(sheet.merged_cells)}")
            if sheet.has_images:
                lines.append(f"  - Images: {sheet.image_count}")
            lines.append("")

        return "\n".join(lines)


@dataclass
class ValidationResult:
    """Result of data validation."""

    is_valid: bool
    total_rows: int
    total_columns: int
    issues_found: list[dict[str, Any]]
    quality_score: float  # 0.0 to 1.0
    summary: str

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "is_valid": self.is_valid,
            "total_rows": self.total_rows,
            "total_columns": self.total_columns,
            "issues_found": self.issues_found,
            "quality_score": self.quality_score,
            "summary": self.summary,
        }


@dataclass
class CodeExecutionResult:
    """Result of Python code execution."""

    success: bool
    output: str
    error: str | None
    variables: dict[str, str]  # Variable names and their string representations

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "success": self.success,
            "output": self.output,
            "error": self.error,
            "variables": self.variables,
        }


# =============================================================================
# Helper Functions
# =============================================================================


def get_cell_anchor(image: OpenpyxlImage) -> str:
    """Extract the anchor cell reference from an image.

    Note: Uses openpyxl internal attributes (_from) which don't have
    stable public APIs, so we access them directly with proper None checks.
    """
    if image.anchor is None:
        return "Unknown"

    # Handle different anchor types - access internal _from attribute directly
    anchor: Any = image.anchor
    from_cell: Any = anchor._from if "_from" in dir(anchor) else None

    if from_cell is None:
        return "Unknown"

    # Access col and row directly - these are standard attributes on AnchorMarker
    col: int | None = from_cell.col if "col" in dir(from_cell) else None
    row: int | None = from_cell.row if "row" in dir(from_cell) else None

    if col is not None and row is not None:
        from openpyxl.utils import get_column_letter

        col_letter = get_column_letter(col + 1)
        return f"{col_letter}{row + 1}"

    return "Unknown"


def extract_images_from_sheet(sheet: Worksheet, sheet_name: str) -> list[ImageInfo]:
    """Extract image information from a worksheet.

    Note: Uses openpyxl internal attribute (_images) which is not part of the
    public API but is the only way to access embedded images.
    """
    images: list[ImageInfo] = []

    # Access internal _images list directly - it may not exist on all worksheet types
    sheet_images: list[Any] = sheet._images if "_images" in dir(sheet) else []

    for idx, img in enumerate(sheet_images):
        anchor_cell = get_cell_anchor(img)
        # Access width/height directly with fallback defaults
        width: int = img.width if img.width is not None else 0
        height: int = img.height if img.height is not None else 0
        images.append(
            ImageInfo(
                sheet_name=sheet_name,
                anchor_cell=anchor_cell,
                width=width,
                height=height,
                image_index=idx,
            )
        )

    return images


def infer_dtype_str(series: pd.Series) -> str:
    """Infer a string representation of the data type."""
    import re

    dtype = series.dtype

    if pd.api.types.is_datetime64_any_dtype(dtype):
        return "datetime"
    elif pd.api.types.is_numeric_dtype(dtype):
        if pd.api.types.is_integer_dtype(dtype):
            return "integer"
        return "float"
    elif pd.api.types.is_bool_dtype(dtype):
        return "boolean"
    else:
        # Check if it looks like dates stored as strings
        sample = series.dropna().head(10)
        if len(sample) > 0:
            date_patterns = [
                r"\d{1,2}[/-]\d{1,2}[/-]\d{2,4}",
                r"\d{4}[/-]\d{1,2}[/-]\d{1,2}",
            ]
            for pattern in date_patterns:
                matches = sum(1 for v in sample if re.match(pattern, str(v)))
                if matches / len(sample) > 0.5:
                    return "date_string"
        return "string"


def compute_fingerprint(sheets: list[SheetInfo]) -> str:
    """Compute a fingerprint hash based on file structure."""
    structure = {
        "sheets": [
            {
                "name": s.name,
                "columns": sorted(s.columns),
                "dtypes": s.dtypes,
            }
            for s in sheets
        ]
    }
    structure_str = json.dumps(structure, sort_keys=True)
    return hashlib.sha256(structure_str.encode()).hexdigest()[:16]


def ensure_parent_dir(file_path: str | Path) -> Path:
    """Ensure the parent directory exists for a file path.

    Args:
        file_path: Path to a file.

    Returns:
        The Path object for the file.
    """
    path = Path(file_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def safe_convert_to_string(value: Any) -> str:
    """Safely convert any value to string."""
    if pd.isna(value):
        return ""
    return str(value).strip()


def standardize_date(value: Any, output_format: str = "%Y-%m-%d") -> str | None:
    """Try to parse and standardize a date value."""
    import dateparser

    if pd.isna(value):
        return None

    try:
        parsed = dateparser.parse(str(value))
        if parsed:
            return parsed.strftime(output_format)
    except Exception:
        pass
    return str(value)


def remove_duplicates(
    df: pd.DataFrame, subset: list[str] | None = None
) -> pd.DataFrame:
    """Remove duplicate rows from a DataFrame."""
    return df.drop_duplicates(subset=subset, keep="first")


def fill_missing_values(
    df: pd.DataFrame, column: str, strategy: str = "mode", fill_value: Any = None
) -> pd.DataFrame:
    """Fill missing values in a column.

    Args:
        df: DataFrame to modify.
        column: Column name.
        strategy: 'mode', 'mean', 'median', 'value', or 'forward_fill'.
        fill_value: Value to use if strategy is 'value'.
    """
    df = df.copy()

    if strategy == "mode":
        mode_val = df[column].mode()
        if len(mode_val) > 0:
            df[column] = df[column].fillna(mode_val[0])
    elif strategy == "mean":
        df[column] = df[column].fillna(df[column].mean())
    elif strategy == "median":
        df[column] = df[column].fillna(df[column].median())
    elif strategy == "value":
        df[column] = df[column].fillna(fill_value)
    elif strategy == "forward_fill":
        df[column] = df[column].ffill()

    return df


def standardize_text(value: Any, case: str = "lower") -> str:
    """Standardize text value."""
    if pd.isna(value):
        return ""

    text = str(value).strip()

    if case == "lower":
        return text.lower()
    elif case == "upper":
        return text.upper()
    elif case == "title":
        return text.title()

    return text


def score_to_grade(score: float) -> str:
    """Convert quality score to letter grade."""
    if score >= 0.95:
        return "A+"
    elif score >= 0.90:
        return "A"
    elif score >= 0.85:
        return "B+"
    elif score >= 0.80:
        return "B"
    elif score >= 0.75:
        return "C+"
    elif score >= 0.70:
        return "C"
    elif score >= 0.60:
        return "D"
    else:
        return "F"


# =============================================================================
# Text Cleaning Helper Functions
# =============================================================================


def clean_text_cell(value: Any) -> str:
    """Clean a text cell by stripping whitespace and normalizing.

    Args:
        value: The cell value to clean.

    Returns:
        Cleaned string value.
    """
    import re

    if pd.isna(value):
        return ""

    text = str(value)
    # Remove leading/trailing whitespace
    text = text.strip()
    # Normalize multiple spaces to single space
    text = re.sub(r"\s+", " ", text)
    # Remove non-printable characters
    text = "".join(char for char in text if char.isprintable() or char in "\n\t")

    return text


def clean_numeric_string(value: Any) -> str | None:
    """Clean a string that should be numeric, removing non-numeric chars.

    Args:
        value: The value to clean.

    Returns:
        Cleaned numeric string or None if empty.
    """
    import re

    if pd.isna(value):
        return None

    text = str(value).strip()
    # Keep only digits, decimal point, minus sign
    cleaned = re.sub(r"[^\d.\-]", "", text)

    return cleaned if cleaned else None


def normalize_phone(value: Any) -> str:
    """Normalize a phone number to digits only.

    Args:
        value: Phone number value.

    Returns:
        Normalized phone number (digits only).
    """
    import re

    if pd.isna(value):
        return ""

    # Extract only digits
    digits = re.sub(r"\D", "", str(value))
    return digits


def normalize_email(value: Any) -> str:
    """Normalize an email address (lowercase, strip).

    Args:
        value: Email value.

    Returns:
        Normalized email address.
    """
    if pd.isna(value):
        return ""

    return str(value).strip().lower()


def trim_all_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Trim whitespace from all string columns in a DataFrame.

    Args:
        df: DataFrame to process.

    Returns:
        DataFrame with trimmed string columns.
    """
    df = df.copy()
    for col in df.columns:
        if df[col].dtype == object:
            df[col] = df[col].apply(lambda x: x.strip() if isinstance(x, str) else x)
    return df


def replace_value(
    df: pd.DataFrame, column: str, old_value: Any, new_value: Any
) -> pd.DataFrame:
    """Replace a specific value in a column.

    Args:
        df: DataFrame to modify.
        column: Column name.
        old_value: Value to replace.
        new_value: Replacement value.

    Returns:
        DataFrame with replaced values.
    """
    df = df.copy()
    df[column] = df[column].replace(old_value, new_value)
    return df


def drop_empty_rows(df: pd.DataFrame, subset: list[str] | None = None) -> pd.DataFrame:
    """Drop rows where all specified columns are empty/null.

    Args:
        df: DataFrame to process.
        subset: Columns to check. If None, checks all columns.

    Returns:
        DataFrame with empty rows removed.
    """
    return df.dropna(how="all", subset=subset)


def convert_to_numeric(
    df: pd.DataFrame, column: str, errors: str = "coerce"
) -> pd.DataFrame:
    """Convert a column to numeric type.

    Args:
        df: DataFrame to modify.
        column: Column to convert.
        errors: How to handle errors ('raise', 'coerce', 'ignore').

    Returns:
        DataFrame with converted column.
    """
    df = df.copy()
    df[column] = pd.to_numeric(df[column], errors=errors)
    return df


def convert_to_datetime(
    df: pd.DataFrame, column: str, format: str | None = None
) -> pd.DataFrame:
    """Convert a column to datetime type.

    Args:
        df: DataFrame to modify.
        column: Column to convert.
        format: Date format string (optional).

    Returns:
        DataFrame with converted column.
    """
    df = df.copy()
    df[column] = pd.to_datetime(df[column], format=format, errors="coerce")
    return df


def rename_columns(df: pd.DataFrame, mapping: dict[str, str]) -> pd.DataFrame:
    """Rename columns in a DataFrame.

    Args:
        df: DataFrame to modify.
        mapping: Dictionary of old_name -> new_name.

    Returns:
        DataFrame with renamed columns.
    """
    return df.rename(columns=mapping)


def reorder_columns(df: pd.DataFrame, column_order: list[str]) -> pd.DataFrame:
    """Reorder columns in a DataFrame.

    Args:
        df: DataFrame to modify.
        column_order: List of column names in desired order.

    Returns:
        DataFrame with reordered columns.
    """
    # Include any columns not in the order list at the end
    remaining = [c for c in df.columns if c not in column_order]
    return df[column_order + remaining]


def filter_rows(
    df: pd.DataFrame, column: str, condition: str, value: Any
) -> pd.DataFrame:
    """Filter rows based on a condition.

    Args:
        df: DataFrame to filter.
        column: Column to check.
        condition: One of 'eq', 'ne', 'gt', 'lt', 'ge', 'le', 'contains', 'startswith', 'endswith'.
        value: Value to compare against.

    Returns:
        Filtered DataFrame.
    """
    if condition == "eq":
        return df[df[column] == value]
    elif condition == "ne":
        return df[df[column] != value]
    elif condition == "gt":
        return df[df[column] > value]
    elif condition == "lt":
        return df[df[column] < value]
    elif condition == "ge":
        return df[df[column] >= value]
    elif condition == "le":
        return df[df[column] <= value]
    elif condition == "contains":
        return df[df[column].astype(str).str.contains(str(value), na=False)]
    elif condition == "startswith":
        return df[df[column].astype(str).str.startswith(str(value), na=False)]
    elif condition == "endswith":
        return df[df[column].astype(str).str.endswith(str(value), na=False)]
    else:
        return df


# =============================================================================
# Excel Structure Helper Functions
# =============================================================================


def find_header_row(df: pd.DataFrame, expected_headers: list[str] | None = None) -> int:
    """Find the row index that contains the actual column headers.

    Detects header rows by looking for:
    1. Rows where most cells contain text (not numbers or dates)
    2. Rows that match expected header names if provided
    3. Rows that don't look like data (no numeric values)

    Args:
        df: DataFrame loaded with header=None.
        expected_headers: Optional list of expected header names to match.

    Returns:
        Row index (0-based) containing the headers, or 0 if not found.
    """
    max_rows_to_check = min(10, len(df))

    for idx in range(max_rows_to_check):
        row = df.iloc[idx]
        non_null_values = row.dropna()

        if len(non_null_values) == 0:
            continue

        # Check if this row matches expected headers
        if expected_headers:
            row_values = [str(v).strip().lower() for v in non_null_values]
            expected_lower = [h.lower() for h in expected_headers]
            matches = sum(1 for v in row_values if v in expected_lower)
            if matches >= len(expected_headers) * 0.5:
                return idx

        # Check if row looks like headers (text values, no pure numbers)
        text_count = 0
        numeric_count = 0
        for val in non_null_values:
            val_str = str(val).strip()
            # Skip empty strings
            if not val_str:
                continue
            # Check if it's a pure number
            try:
                float(val_str.replace(",", ""))
                numeric_count += 1
            except ValueError:
                # Check if it looks like a date
                if any(c.isdigit() for c in val_str) and (
                    "/" in val_str or "-" in val_str
                ):
                    numeric_count += 1
                else:
                    text_count += 1

        # If mostly text and at least half the columns have values, likely headers
        if (
            text_count > 0
            and text_count >= numeric_count
            and len(non_null_values) >= len(df.columns) * 0.5
        ):
            return idx

    return 0


def read_excel_skip_to_header(
    file_path: str,
    sheet_name: str | int = 0,
    expected_headers: list[str] | None = None,
) -> pd.DataFrame:
    """Read Excel file, automatically detecting and skipping to the header row.

    Handles common Excel patterns like:
    - Merged title cells at the top
    - Empty rows before headers
    - Report metadata before the actual data table

    Args:
        file_path: Path to Excel file.
        sheet_name: Sheet name or index.
        expected_headers: Optional list of expected header names.

    Returns:
        DataFrame with proper headers and data (non-data rows removed).
    """
    # First, read without headers to detect structure
    df_raw = pd.read_excel(file_path, sheet_name=sheet_name, header=None)

    # Find the header row
    header_row = find_header_row(df_raw, expected_headers)

    # Re-read with the correct header row
    df = pd.read_excel(file_path, sheet_name=sheet_name, header=header_row)

    # Clean up column names (remove 'Unnamed:' columns if they exist with actual names)
    new_columns = []
    for col in df.columns:
        col_str = str(col)
        if col_str.startswith("Unnamed:"):
            new_columns.append("")
        else:
            new_columns.append(col_str)
    df.columns = new_columns

    return df


def convert_excel_serial_to_date(value: Any, output_format: str = "%Y-%m-%d") -> str:
    """Convert Excel serial number to date string.

    Excel serial dates count days since 1899-12-30 (with a leap year bug adjustment).

    Args:
        value: The value to convert (could be serial number or already a date string).
        output_format: Output date format.

    Returns:
        Formatted date string, or original value if conversion fails.
    """
    from datetime import datetime, timedelta

    if pd.isna(value):
        return value

    val_str = str(value).strip()

    # Check if it's a pure integer (Excel serial number)
    if val_str.isdigit():
        try:
            serial_num = int(val_str)
            # Excel epoch: 1899-12-30 (adjusted for Excel's leap year bug)
            base_date = datetime(1899, 12, 30)
            result_date = base_date + timedelta(days=serial_num)
            return result_date.strftime(output_format)
        except (ValueError, OverflowError):
            pass

    return value


def clean_dataframe_structure(
    df: pd.DataFrame,
    header_row: int,
    column_names: list[str],
) -> pd.DataFrame:
    """Clean up DataFrame structure by removing header/metadata rows.

    Use this when you have a DataFrame loaded with header=None and need to:
    1. Set proper column names
    2. Remove the rows that contained headers/metadata

    Args:
        df: DataFrame loaded with header=None.
        header_row: The row index that contains the actual headers.
        column_names: List of column names to use.

    Returns:
        Cleaned DataFrame with proper structure.
    """
    # Set column names
    df = df.copy()
    df.columns = column_names

    # Drop all rows up to and including the header row
    rows_to_drop = list(range(header_row + 1))
    df = df.drop(index=rows_to_drop, errors="ignore")

    # Reset index
    df = df.reset_index(drop=True)

    return df
