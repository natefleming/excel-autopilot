"""Data validation tools for Excel files."""

import json
from typing import Any

import mlflow
import pandas as pd
from langchain.tools import tool
from loguru import logger

from tools.helpers import ValidationResult, score_to_grade


@tool
@mlflow.trace(name="validate_excel_data", span_type="tool")
def validate_excel_data(
    file_path: str,
    sheet_name: str | None = None,
    check_nulls: bool = True,
    check_duplicates: bool = True,
    check_dtypes: bool = True,
) -> str:
    """Validate data quality in an Excel file.

    Args:
        file_path: Path to the Excel file to validate.
        sheet_name: Specific sheet to validate. Validates first sheet if None.
        check_nulls: Whether to check for null/missing values.
        check_duplicates: Whether to check for duplicate rows.
        check_dtypes: Whether to check for data type consistency.

    Returns:
        JSON string with validation results including issues found.
    """
    try:
        df = pd.read_excel(file_path, sheet_name=sheet_name)

        issues: list[dict[str, Any]] = []
        total_cells = df.size
        problematic_cells = 0

        # Check for null values
        if check_nulls:
            null_counts = df.isna().sum()
            for col, count in null_counts.items():
                if count > 0:
                    pct = (count / len(df)) * 100
                    issues.append(
                        {
                            "type": "missing_values",
                            "column": str(col),
                            "count": int(count),
                            "percentage": round(pct, 2),
                            "severity": "high"
                            if pct > 20
                            else "medium"
                            if pct > 5
                            else "low",
                        }
                    )
                    problematic_cells += count

        # Check for duplicate rows
        if check_duplicates:
            dup_count = df.duplicated().sum()
            if dup_count > 0:
                pct = (dup_count / len(df)) * 100
                issues.append(
                    {
                        "type": "duplicate_rows",
                        "count": int(dup_count),
                        "percentage": round(pct, 2),
                        "severity": "high"
                        if pct > 10
                        else "medium"
                        if pct > 2
                        else "low",
                    }
                )

        # Check for data type consistency
        if check_dtypes:
            for col in df.columns:
                col_data = df[col].dropna()
                if len(col_data) > 0:
                    # Check for mixed types
                    types_found = set()
                    for val in col_data.head(100):  # Sample first 100
                        types_found.add(type(val).__name__)

                    if len(types_found) > 1:
                        issues.append(
                            {
                                "type": "mixed_types",
                                "column": str(col),
                                "types_found": list(types_found),
                                "severity": "medium",
                            }
                        )

        # Calculate quality score
        if total_cells > 0:
            quality_score = 1.0 - (problematic_cells / total_cells)
        else:
            quality_score = 1.0

        # Adjust for other issues
        if issues:
            high_severity = sum(1 for i in issues if i.get("severity") == "high")
            medium_severity = sum(1 for i in issues if i.get("severity") == "medium")
            quality_score -= high_severity * 0.1
            quality_score -= medium_severity * 0.05
            quality_score = max(0.0, quality_score)

        is_valid = len(issues) == 0

        # Generate summary
        summary_parts = []
        if is_valid:
            summary_parts.append("Data validation passed with no issues found.")
        else:
            summary_parts.append(f"Found {len(issues)} issue(s):")
            for issue in issues[:5]:  # Show first 5
                if issue["type"] == "missing_values":
                    summary_parts.append(
                        f"  - {issue['column']}: {issue['count']} missing values ({issue['percentage']}%)"
                    )
                elif issue["type"] == "duplicate_rows":
                    summary_parts.append(
                        f"  - {issue['count']} duplicate rows ({issue['percentage']}%)"
                    )
                elif issue["type"] == "mixed_types":
                    summary_parts.append(
                        f"  - {issue['column']}: mixed types {issue['types_found']}"
                    )

        result = ValidationResult(
            is_valid=is_valid,
            total_rows=len(df),
            total_columns=len(df.columns),
            issues_found=issues,
            quality_score=round(quality_score, 3),
            summary="\n".join(summary_parts),
        )

        return json.dumps(result.to_dict(), indent=2)

    except Exception as e:
        logger.error(f"Validation failed: {e}")
        return json.dumps(
            {
                "is_valid": False,
                "error": str(e),
                "issues_found": [],
                "quality_score": 0.0,
                "summary": f"Validation failed: {e}",
            }
        )


@tool
@mlflow.trace(name="get_data_quality_score", span_type="tool")
def get_data_quality_score(
    file_path: str,
    sheet_name: str | None = None,
) -> str:
    """Calculate an overall data quality score for an Excel file.

    Evaluates completeness, uniqueness, consistency, and validity
    to produce a quality score from 0 to 1.

    Args:
        file_path: Path to the Excel file.
        sheet_name: Specific sheet to analyze. Analyzes first sheet if None.

    Returns:
        JSON string with quality score and breakdown.
    """
    try:
        df = pd.read_excel(file_path, sheet_name=sheet_name)

        total_cells = df.size
        if total_cells == 0:
            return json.dumps({"error": "Empty dataset"})

        # Completeness: percentage of non-null values
        null_count = df.isna().sum().sum()
        completeness = 1 - (null_count / total_cells)

        # Uniqueness: percentage of non-duplicate rows
        duplicate_rows = df.duplicated().sum()
        uniqueness = 1 - (duplicate_rows / len(df)) if len(df) > 0 else 1.0

        # Consistency: check for mixed types in columns
        type_issues = 0
        for col in df.columns:
            col_data = df[col].dropna()
            if len(col_data) > 0:
                types = col_data.apply(type).nunique()
                if types > 1:
                    type_issues += 1
        consistency = (
            1 - (type_issues / len(df.columns)) if len(df.columns) > 0 else 1.0
        )

        # Overall score (weighted average)
        overall_score = completeness * 0.4 + uniqueness * 0.3 + consistency * 0.3

        result = {
            "overall_score": round(overall_score, 3),
            "breakdown": {
                "completeness": {
                    "score": round(completeness, 3),
                    "weight": 0.4,
                    "null_cells": int(null_count),
                    "total_cells": int(total_cells),
                },
                "uniqueness": {
                    "score": round(uniqueness, 3),
                    "weight": 0.3,
                    "duplicate_rows": int(duplicate_rows),
                    "total_rows": len(df),
                },
                "consistency": {
                    "score": round(consistency, 3),
                    "weight": 0.3,
                    "columns_with_mixed_types": type_issues,
                    "total_columns": len(df.columns),
                },
            },
            "grade": score_to_grade(overall_score),
        }

        return json.dumps(result, indent=2)

    except Exception as e:
        logger.error(f"Failed to calculate quality score: {e}")
        return json.dumps({"error": str(e)})
