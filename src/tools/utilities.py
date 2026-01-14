"""Utility tools for Excel file operations."""

import json
import shutil
from datetime import datetime
from pathlib import Path

import mlflow
import pandas as pd
from langchain.tools import tool
from loguru import logger


@tool
@mlflow.trace(name="create_backup", span_type="tool")
def create_backup(
    file_path: str,
    backup_suffix: str = "_backup",
) -> str:
    """Create a backup copy of an Excel file.

    Args:
        file_path: Path to the Excel file to backup.
        backup_suffix: Suffix to add to the backup filename.

    Returns:
        JSON string with backup result.
    """
    try:
        source = Path(file_path)
        if not source.exists():
            return json.dumps(
                {"success": False, "error": f"File not found: {file_path}"}
            )

        # Create backup filename with timestamp
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_name = f"{source.stem}{backup_suffix}_{timestamp}{source.suffix}"
        backup_path = source.parent / backup_name

        # Copy the file
        shutil.copy2(source, backup_path)

        logger.info(f"Created backup: {backup_path}")

        return json.dumps(
            {
                "success": True,
                "original_path": str(source),
                "backup_path": str(backup_path),
                "backup_size_bytes": backup_path.stat().st_size,
            }
        )

    except Exception as e:
        logger.error(f"Failed to create backup: {e}")
        return json.dumps({"success": False, "error": str(e)})


@tool
@mlflow.trace(name="compare_excel_files", span_type="tool")
def compare_excel_files(
    original_path: str,
    modified_path: str,
    sheet_name: str | int | None = None,
) -> str:
    """Compare two Excel files to show differences.

    Args:
        original_path: Path to the original Excel file.
        modified_path: Path to the modified Excel file.
        sheet_name: Specific sheet to compare. Compares first sheet (index 0) if None.

    Returns:
        JSON string with comparison results.
    """
    try:
        # Default to first sheet if none specified
        target_sheet: str | int = sheet_name if sheet_name is not None else 0

        df_original = pd.read_excel(original_path, sheet_name=target_sheet)
        df_modified = pd.read_excel(modified_path, sheet_name=target_sheet)

        comparison = {
            "sheet": str(target_sheet),
            "original": {
                "rows": len(df_original),
                "columns": len(df_original.columns),
                "null_count": int(df_original.isna().sum().sum()),
            },
            "modified": {
                "rows": len(df_modified),
                "columns": len(df_modified.columns),
                "null_count": int(df_modified.isna().sum().sum()),
            },
            "differences": {
                "row_change": len(df_modified) - len(df_original),
                "column_change": len(df_modified.columns) - len(df_original.columns),
                "null_change": int(
                    df_modified.isna().sum().sum() - df_original.isna().sum().sum()
                ),
            },
            "columns_added": [],
            "columns_removed": [],
        }

        # Check column differences
        orig_cols = set(df_original.columns)
        mod_cols = set(df_modified.columns)

        comparison["columns_added"] = list(mod_cols - orig_cols)
        comparison["columns_removed"] = list(orig_cols - mod_cols)

        return json.dumps(comparison, indent=2)

    except Exception as e:
        logger.error(f"Comparison failed: {e}")
        return json.dumps({"error": str(e)})
