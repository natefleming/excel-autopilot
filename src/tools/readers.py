"""Excel file reading tools."""

import json
from pathlib import Path
from typing import Any

import mlflow
import pandas as pd
from langchain.tools import tool
from loguru import logger
from openpyxl import load_workbook

from tools.helpers import (
    ExcelFileInfo,
    ImageInfo,
    SheetInfo,
    compute_fingerprint,
    extract_images_from_sheet,
    infer_dtype_str,
)


@tool
@mlflow.trace(name="read_excel_file", span_type="tool")
def read_excel_file(
    file_path: str,
    sample_rows: int = 5,
    include_images: bool = True,
) -> str:
    """Read an Excel file and extract comprehensive metadata.

    Args:
        file_path: Path to the Excel file.
        sample_rows: Number of sample rows to include for each sheet.
        include_images: Whether to extract image information.

    Returns:
        JSON string containing file metadata, sheet info, and image info.
    """
    path = Path(file_path)
    logger.debug(f"Reading Excel file: {path}")

    if not path.exists():
        logger.error(f"Excel file not found: {path}")
        return json.dumps({"error": f"Excel file not found: {path}"})

    file_size = path.stat().st_size

    # Load with openpyxl for image extraction
    wb = load_workbook(path, data_only=True)

    sheets_info: list[SheetInfo] = []
    all_images: list[ImageInfo] = []

    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]

        # Read data with pandas for easier analysis
        df = pd.read_excel(path, sheet_name=sheet_name)

        # Get column info
        columns = list(df.columns.astype(str))
        dtypes = {col: infer_dtype_str(df[col]) for col in columns}

        # Get sample data
        sample_df = df.head(sample_rows)
        sample_data = sample_df.fillna("").astype(str).to_dict(orient="records")

        # Get merged cells
        merged_ranges = [str(mc) for mc in ws.merged_cells.ranges]

        # Extract images
        sheet_images: list[ImageInfo] = []
        if include_images:
            sheet_images = extract_images_from_sheet(ws, sheet_name)
            all_images.extend(sheet_images)

        sheets_info.append(
            SheetInfo(
                name=sheet_name,
                row_count=len(df),
                column_count=len(columns),
                columns=columns,
                dtypes=dtypes,
                sample_data=sample_data,
                merged_cells=merged_ranges,
                has_images=len(sheet_images) > 0,
                image_count=len(sheet_images),
            )
        )

    wb.close()

    fingerprint = compute_fingerprint(sheets_info)
    logger.info(
        f"Excel file read successfully: {len(sheets_info)} sheet(s), fingerprint={fingerprint}"
    )

    result = ExcelFileInfo(
        file_path=str(path),
        file_size_bytes=file_size,
        sheet_count=len(sheets_info),
        sheets=sheets_info,
        images=all_images,
        fingerprint=fingerprint,
    )

    return json.dumps(result.to_dict(), indent=2)


@tool
@mlflow.trace(name="read_sheet_data", span_type="tool")
def read_sheet_data(
    file_path: str,
    sheet_name: str | None = None,
    max_rows: int | None = None,
) -> str:
    """Read data from a specific sheet and return as JSON.

    Args:
        file_path: Path to the Excel file.
        sheet_name: Name of sheet to read. Reads first sheet if None.
        max_rows: Maximum number of rows to return. Returns all if None.

    Returns:
        JSON string with the sheet's data.
    """
    df = pd.read_excel(file_path, sheet_name=sheet_name)

    if max_rows is not None:
        df = df.head(max_rows)

    # Convert to JSON-serializable format
    result = {
        "columns": list(df.columns.astype(str)),
        "row_count": len(df),
        "data": df.fillna("").astype(str).to_dict(orient="records"),
    }

    return json.dumps(result, indent=2)


@tool
@mlflow.trace(name="get_column_values", span_type="tool")
def get_column_values(
    file_path: str,
    sheet_name: str,
    column: str,
    limit: int | None = None,
) -> str:
    """Get all values from a specific column.

    Args:
        file_path: Path to the Excel file.
        sheet_name: Name of the sheet.
        column: Column name.
        limit: Maximum number of values to return.

    Returns:
        JSON string with column values and statistics.
    """
    df = pd.read_excel(file_path, sheet_name=sheet_name)

    if column not in df.columns:
        return json.dumps({"error": f"Column '{column}' not found in sheet"})

    series = df[column]
    values = series.tolist()

    if limit is not None:
        values = values[:limit]

    # Compute basic statistics
    result = {
        "column": column,
        "total_count": len(series),
        "null_count": int(series.isna().sum()),
        "unique_count": int(series.nunique()),
        "dtype": infer_dtype_str(series),
        "values": [str(v) if pd.notna(v) else None for v in values],
    }

    return json.dumps(result, indent=2)


@tool
@mlflow.trace(name="get_sheet_dimensions", span_type="tool")
def get_sheet_dimensions(
    file_path: str,
    sheet_name: str | None = None,
) -> str:
    """Get the dimensions (rows, columns) of an Excel sheet.

    Args:
        file_path: Path to the Excel file.
        sheet_name: Name of the sheet. Uses first sheet if None.

    Returns:
        JSON string with sheet dimensions.
    """
    try:
        df = pd.read_excel(file_path, sheet_name=sheet_name)

        result = {
            "rows": len(df),
            "columns": len(df.columns),
            "column_names": list(df.columns.astype(str)),
            "total_cells": df.size,
            "non_null_cells": int(df.notna().sum().sum()),
            "null_cells": int(df.isna().sum().sum()),
        }

        return json.dumps(result, indent=2)

    except Exception as e:
        logger.error(f"Failed to get sheet dimensions: {e}")
        return json.dumps({"error": str(e)})


@tool
@mlflow.trace(name="get_unique_values", span_type="tool")
def get_unique_values(
    file_path: str,
    sheet_name: str,
    column: str,
    max_values: int = 100,
) -> str:
    """Get unique values from a column with their counts.

    Args:
        file_path: Path to the Excel file.
        sheet_name: Name of the sheet.
        column: Column name.
        max_values: Maximum number of unique values to return.

    Returns:
        JSON string with unique values and their counts.
    """
    try:
        df = pd.read_excel(file_path, sheet_name=sheet_name)

        if column not in df.columns:
            return json.dumps({"error": f"Column '{column}' not found"})

        value_counts = df[column].value_counts(dropna=False).head(max_values)

        # Convert to list of dicts
        values = []
        for val, count in value_counts.items():
            values.append(
                {
                    "value": str(val) if pd.notna(val) else None,
                    "count": int(count),
                    "percentage": round(count / len(df) * 100, 2),
                }
            )

        result = {
            "column": column,
            "total_rows": len(df),
            "unique_count": int(df[column].nunique()),
            "null_count": int(df[column].isna().sum()),
            "values": values,
        }

        return json.dumps(result, indent=2)

    except Exception as e:
        logger.error(f"Failed to get unique values: {e}")
        return json.dumps({"error": str(e)})
