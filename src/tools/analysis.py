"""Statistical analysis tools for Excel data."""

import json
import re
from typing import Any

import mlflow
import pandas as pd
from langchain.tools import tool
from loguru import logger


@tool
@mlflow.trace(name="get_column_statistics", span_type="tool")
def get_column_statistics(
    file_path: str,
    sheet_name: str,
    column: str,
) -> str:
    """Get detailed statistics for a specific column.

    Provides statistical analysis including count, mean, std, min, max,
    quartiles, null count, unique values, and data type information.

    Args:
        file_path: Path to the Excel file.
        sheet_name: Name of the sheet.
        column: Column name to analyze.

    Returns:
        JSON string with comprehensive column statistics.
    """
    try:
        df = pd.read_excel(file_path, sheet_name=sheet_name)

        if column not in df.columns:
            return json.dumps({"error": f"Column '{column}' not found"})

        series = df[column]
        stats: dict[str, Any] = {
            "column": column,
            "total_count": len(series),
            "null_count": int(series.isna().sum()),
            "null_percentage": round(series.isna().sum() / len(series) * 100, 2),
            "non_null_count": int(series.notna().sum()),
            "unique_count": int(series.nunique()),
            "dtype": str(series.dtype),
        }

        # Add numeric statistics if applicable
        if pd.api.types.is_numeric_dtype(series):
            numeric_series = series.dropna()
            if len(numeric_series) > 0:
                stats["numeric_stats"] = {
                    "mean": round(float(numeric_series.mean()), 4),
                    "median": round(float(numeric_series.median()), 4),
                    "std": round(float(numeric_series.std()), 4),
                    "min": float(numeric_series.min()),
                    "max": float(numeric_series.max()),
                    "q1": round(float(numeric_series.quantile(0.25)), 4),
                    "q3": round(float(numeric_series.quantile(0.75)), 4),
                }

        # Add top values
        value_counts = series.value_counts().head(10)
        stats["top_values"] = [
            {"value": str(val), "count": int(count)}
            for val, count in value_counts.items()
        ]

        # Sample values
        sample = series.dropna().head(5).tolist()
        stats["sample_values"] = [str(v) for v in sample]

        return json.dumps(stats, indent=2)

    except Exception as e:
        logger.error(f"Failed to get column statistics: {e}")
        return json.dumps({"error": str(e)})


@tool
@mlflow.trace(name="find_outliers", span_type="tool")
def find_outliers(
    file_path: str,
    sheet_name: str,
    column: str,
    method: str = "iqr",
    threshold: float = 1.5,
) -> str:
    """Find statistical outliers in a numeric column.

    Args:
        file_path: Path to the Excel file.
        sheet_name: Name of the sheet.
        column: Column name to analyze (must be numeric).
        method: Detection method - 'iqr' (interquartile range) or 'zscore'.
        threshold: For IQR method, multiplier (default 1.5). For zscore, number of std devs.

    Returns:
        JSON string with outlier information.
    """
    try:
        import numpy as np

        df = pd.read_excel(file_path, sheet_name=sheet_name)

        if column not in df.columns:
            return json.dumps({"error": f"Column '{column}' not found"})

        series = df[column].dropna()

        if not pd.api.types.is_numeric_dtype(series):
            return json.dumps({"error": f"Column '{column}' is not numeric"})

        outliers: list[dict[str, Any]] = []

        if method == "iqr":
            q1 = series.quantile(0.25)
            q3 = series.quantile(0.75)
            iqr = q3 - q1
            lower_bound = q1 - threshold * iqr
            upper_bound = q3 + threshold * iqr

            outlier_mask = (series < lower_bound) | (series > upper_bound)
            outlier_indices = df[df[column].notna()].index[outlier_mask].tolist()

            for idx in outlier_indices[:50]:  # Limit to 50
                value = float(df.loc[idx, column])
                outliers.append(
                    {
                        "row": int(idx) + 2,  # Excel row (1-indexed + header)
                        "value": value,
                        "type": "low" if value < lower_bound else "high",
                    }
                )

            result = {
                "method": "iqr",
                "threshold": threshold,
                "lower_bound": round(float(lower_bound), 4),
                "upper_bound": round(float(upper_bound), 4),
                "outlier_count": int(outlier_mask.sum()),
                "outliers": outliers,
            }

        elif method == "zscore":
            mean = series.mean()
            std = series.std()

            if std == 0:
                return json.dumps(
                    {"error": "Standard deviation is 0, cannot calculate z-scores"}
                )

            z_scores = np.abs((series - mean) / std)
            outlier_mask = z_scores > threshold
            outlier_indices = df[df[column].notna()].index[outlier_mask].tolist()

            for idx in outlier_indices[:50]:
                value = float(df.loc[idx, column])
                z = float((value - mean) / std)
                outliers.append(
                    {
                        "row": int(idx) + 2,
                        "value": value,
                        "zscore": round(z, 2),
                    }
                )

            result = {
                "method": "zscore",
                "threshold": threshold,
                "mean": round(float(mean), 4),
                "std": round(float(std), 4),
                "outlier_count": int(outlier_mask.sum()),
                "outliers": outliers,
            }
        else:
            return json.dumps({"error": f"Unknown method: {method}"})

        return json.dumps(result, indent=2)

    except Exception as e:
        logger.error(f"Failed to find outliers: {e}")
        return json.dumps({"error": str(e)})


@tool
@mlflow.trace(name="detect_patterns", span_type="tool")
def detect_patterns(
    file_path: str,
    sheet_name: str,
    column: str,
    pattern_type: str = "auto",
) -> str:
    """Detect data patterns and inconsistencies in a column.

    Analyzes a column for pattern issues like inconsistent formatting,
    mixed date formats, phone number formats, etc.

    Args:
        file_path: Path to the Excel file.
        sheet_name: Name of the sheet.
        column: Column name to analyze.
        pattern_type: Type of pattern to detect - 'auto', 'date', 'phone',
                      'email', 'numeric_string', or 'case'.

    Returns:
        JSON string with pattern analysis results.
    """
    try:
        df = pd.read_excel(file_path, sheet_name=sheet_name)

        if column not in df.columns:
            return json.dumps({"error": f"Column '{column}' not found"})

        series = df[column].dropna().astype(str)

        patterns_found: dict[str, list[dict[str, Any]]] = {}

        if pattern_type in ["auto", "date"]:
            # Detect various date formats
            date_patterns = {
                "YYYY-MM-DD": r"^\d{4}-\d{2}-\d{2}$",
                "MM/DD/YYYY": r"^\d{1,2}/\d{1,2}/\d{4}$",
                "DD/MM/YYYY": r"^\d{1,2}/\d{1,2}/\d{4}$",
                "MM-DD-YYYY": r"^\d{1,2}-\d{1,2}-\d{4}$",
                "YYYY/MM/DD": r"^\d{4}/\d{1,2}/\d{1,2}$",
                "Month DD, YYYY": r"^[A-Za-z]+ \d{1,2}, \d{4}$",
            }

            date_format_counts: dict[str, int] = {}
            for fmt, pattern in date_patterns.items():
                count = series.str.match(pattern).sum()
                if count > 0:
                    date_format_counts[fmt] = int(count)

            if len(date_format_counts) > 1:
                patterns_found["mixed_date_formats"] = [
                    {"format": fmt, "count": count}
                    for fmt, count in date_format_counts.items()
                ]

        if pattern_type in ["auto", "case"]:
            # Detect case inconsistencies
            lowercase_count = series.str.islower().sum()
            uppercase_count = series.str.isupper().sum()
            titlecase_count = series.str.istitle().sum()
            mixed_count = (
                len(series) - lowercase_count - uppercase_count - titlecase_count
            )

            if (
                sum(
                    [
                        lowercase_count > 0,
                        uppercase_count > 0,
                        titlecase_count > 0,
                        mixed_count > 0,
                    ]
                )
                > 1
            ):
                patterns_found["case_inconsistency"] = [
                    {"case": "lowercase", "count": int(lowercase_count)},
                    {"case": "uppercase", "count": int(uppercase_count)},
                    {"case": "titlecase", "count": int(titlecase_count)},
                    {"case": "mixed", "count": int(mixed_count)},
                ]

        if pattern_type in ["auto", "whitespace"]:
            # Detect whitespace issues
            leading_space = series.str.match(r"^\s+").sum()
            trailing_space = series.str.match(r".*\s+$").sum()
            multiple_spaces = series.str.contains(r"\s{2,}").sum()

            whitespace_issues = []
            if leading_space > 0:
                whitespace_issues.append(
                    {"type": "leading_spaces", "count": int(leading_space)}
                )
            if trailing_space > 0:
                whitespace_issues.append(
                    {"type": "trailing_spaces", "count": int(trailing_space)}
                )
            if multiple_spaces > 0:
                whitespace_issues.append(
                    {"type": "multiple_spaces", "count": int(multiple_spaces)}
                )

            if whitespace_issues:
                patterns_found["whitespace_issues"] = whitespace_issues

        if pattern_type in ["auto", "email"]:
            # Check email format consistency
            email_pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
            valid_emails = series.str.match(email_pattern).sum()
            if valid_emails > 0 and valid_emails < len(series):
                patterns_found["invalid_emails"] = [
                    {
                        "valid_count": int(valid_emails),
                        "invalid_count": int(len(series) - valid_emails),
                    }
                ]

        result = {
            "column": column,
            "total_values": len(series),
            "patterns_detected": patterns_found,
            "has_issues": len(patterns_found) > 0,
        }

        return json.dumps(result, indent=2)

    except Exception as e:
        logger.error(f"Failed to detect patterns: {e}")
        return json.dumps({"error": str(e)})


@tool
@mlflow.trace(name="check_value_consistency", span_type="tool")
def check_value_consistency(
    file_path: str,
    sheet_name: str,
    column: str,
    similarity_threshold: float = 0.85,
) -> str:
    """Check for inconsistent values that may be duplicates with typos.

    Uses fuzzy matching to find values that are similar but not identical,
    which may indicate data entry errors or inconsistent naming.

    Args:
        file_path: Path to the Excel file.
        sheet_name: Name of the sheet.
        column: Column name to analyze.
        similarity_threshold: Minimum similarity ratio (0-1) to consider as potential duplicate.

    Returns:
        JSON string with potential inconsistencies.
    """
    try:
        from thefuzz import fuzz

        df = pd.read_excel(file_path, sheet_name=sheet_name)

        if column not in df.columns:
            return json.dumps({"error": f"Column '{column}' not found"})

        # Get unique values
        unique_values = df[column].dropna().unique()
        unique_strings = [str(v).strip() for v in unique_values if str(v).strip()]

        # Limit to prevent combinatorial explosion
        if len(unique_strings) > 500:
            unique_strings = unique_strings[:500]

        similar_pairs: list[dict[str, Any]] = []

        # Compare each pair
        for i, val1 in enumerate(unique_strings):
            for val2 in unique_strings[i + 1 :]:
                if val1.lower() == val2.lower():
                    # Exact match (case-insensitive)
                    similar_pairs.append(
                        {
                            "value1": val1,
                            "value2": val2,
                            "similarity": 1.0,
                            "issue": "case_mismatch",
                        }
                    )
                else:
                    ratio = fuzz.ratio(val1.lower(), val2.lower()) / 100
                    if ratio >= similarity_threshold:
                        similar_pairs.append(
                            {
                                "value1": val1,
                                "value2": val2,
                                "similarity": round(ratio, 2),
                                "issue": "similar_values",
                            }
                        )

        result = {
            "column": column,
            "unique_values_checked": len(unique_strings),
            "potential_inconsistencies": len(similar_pairs),
            "similar_pairs": similar_pairs[:20],  # Limit output
        }

        return json.dumps(result, indent=2)

    except ImportError:
        return json.dumps({"error": "thefuzz package not installed"})
    except Exception as e:
        logger.error(f"Failed to check value consistency: {e}")
        return json.dumps({"error": str(e)})


@tool
@mlflow.trace(name="find_anomalies", span_type="tool")
def find_anomalies(
    file_path: str,
    sheet_name: str,
    column: str,
) -> str:
    """Find anomalies and unusual values in a column.

    Combines multiple detection methods to identify potential data issues
    including outliers, unusual patterns, and inconsistent values.

    Args:
        file_path: Path to the Excel file.
        sheet_name: Name of the sheet.
        column: Column name to analyze.

    Returns:
        JSON string with detected anomalies.
    """
    try:
        df = pd.read_excel(file_path, sheet_name=sheet_name)

        if column not in df.columns:
            return json.dumps({"error": f"Column '{column}' not found"})

        series = df[column]
        anomalies: list[dict[str, Any]] = []

        # Check for empty/whitespace-only strings
        if series.dtype == object:
            str_series = series.dropna().astype(str)
            empty_count = (str_series.str.strip() == "").sum()
            if empty_count > 0:
                anomalies.append(
                    {
                        "type": "empty_strings",
                        "count": int(empty_count),
                        "description": "Values that are empty or contain only whitespace",
                    }
                )

            # Check for very long values
            lengths = str_series.str.len()
            if len(lengths) > 0:
                mean_len = lengths.mean()
                std_len = lengths.std()
                if std_len > 0:
                    long_threshold = mean_len + 3 * std_len
                    long_values = lengths[lengths > long_threshold]
                    if len(long_values) > 0:
                        anomalies.append(
                            {
                                "type": "unusually_long_values",
                                "count": len(long_values),
                                "threshold": int(long_threshold),
                                "description": f"Values longer than {int(long_threshold)} characters",
                            }
                        )

            # Check for special characters
            special_char_pattern = r"[^\w\s\-.,@#$%&*()\[\]{}:;\"\'<>?/\\+=]"
            special_char_count = str_series.str.contains(
                special_char_pattern, regex=True
            ).sum()
            if special_char_count > 0:
                anomalies.append(
                    {
                        "type": "special_characters",
                        "count": int(special_char_count),
                        "description": "Values containing unusual special characters",
                    }
                )

        # Check for numeric outliers using IQR
        if pd.api.types.is_numeric_dtype(series):
            numeric_series = series.dropna()
            if len(numeric_series) > 4:  # Need enough data for quartiles
                q1 = numeric_series.quantile(0.25)
                q3 = numeric_series.quantile(0.75)
                iqr = q3 - q1
                lower_bound = q1 - 1.5 * iqr
                upper_bound = q3 + 1.5 * iqr

                outlier_count = (
                    (numeric_series < lower_bound) | (numeric_series > upper_bound)
                ).sum()
                if outlier_count > 0:
                    anomalies.append(
                        {
                            "type": "numeric_outliers",
                            "count": int(outlier_count),
                            "lower_bound": float(lower_bound),
                            "upper_bound": float(upper_bound),
                            "description": f"Values outside range [{lower_bound:.2f}, {upper_bound:.2f}]",
                        }
                    )

                # Check for zeros if most values are non-zero
                zero_count = (numeric_series == 0).sum()
                non_zero_pct = (numeric_series != 0).sum() / len(numeric_series)
                if zero_count > 0 and non_zero_pct > 0.9:
                    anomalies.append(
                        {
                            "type": "unexpected_zeros",
                            "count": int(zero_count),
                            "description": "Zero values in a predominantly non-zero column",
                        }
                    )

                # Check for negative values
                negative_count = (numeric_series < 0).sum()
                positive_pct = (numeric_series > 0).sum() / len(numeric_series)
                if negative_count > 0 and positive_pct > 0.9:
                    anomalies.append(
                        {
                            "type": "unexpected_negatives",
                            "count": int(negative_count),
                            "description": "Negative values in a predominantly positive column",
                        }
                    )

        result = {
            "column": column,
            "total_values": len(series),
            "null_count": int(series.isna().sum()),
            "anomaly_types_found": len(anomalies),
            "anomalies": anomalies,
        }

        return json.dumps(result, indent=2)

    except Exception as e:
        logger.error(f"Failed to find anomalies: {e}")
        return json.dumps({"error": str(e)})


@tool
@mlflow.trace(name="detect_empty_rows", span_type="tool")
def detect_empty_rows(
    file_path: str,
    sheet_name: str | None = None,
) -> str:
    """Detect empty rows in an Excel file.

    A row is considered empty if all columns are either:
    - Null/NaN values
    - Empty strings
    - Strings containing only whitespace

    Args:
        file_path: Path to the Excel file.
        sheet_name: Optional sheet name. If None, checks all sheets.

    Returns:
        JSON string with empty row detection results.
    """
    try:
        logger.debug(f"Detecting empty rows in: {file_path}")

        # Load Excel file
        excel_file = pd.ExcelFile(file_path)
        sheets_to_check = [sheet_name] if sheet_name else excel_file.sheet_names

        results: dict[str, Any] = {
            "file_path": file_path,
            "sheets_analyzed": [],
            "total_empty_rows": 0,
        }

        for sheet in sheets_to_check:
            df = pd.read_excel(file_path, sheet_name=sheet, header=None)

            # Create a mask for empty cells
            # A cell is empty if it's NaN OR if it's a string that's empty/whitespace
            def is_empty_cell(val: Any) -> bool:
                if pd.isna(val):
                    return True
                if isinstance(val, str) and val.strip() == "":
                    return True
                return False

            # Apply to all cells
            empty_mask = df.map(is_empty_cell)

            # A row is empty if ALL cells in that row are empty
            empty_rows_mask = empty_mask.all(axis=1)
            empty_row_indices = df.index[empty_rows_mask].tolist()

            sheet_result = {
                "sheet_name": sheet,
                "total_rows": len(df),
                "empty_row_count": len(empty_row_indices),
                "empty_row_indices": empty_row_indices[:50],  # Limit to first 50
                "empty_row_percentage": round(
                    len(empty_row_indices) / len(df) * 100, 2
                ) if len(df) > 0 else 0,
            }

            if len(empty_row_indices) > 50:
                sheet_result["note"] = (
                    f"Showing first 50 of {len(empty_row_indices)} empty rows"
                )

            results["sheets_analyzed"].append(sheet_result)
            results["total_empty_rows"] += len(empty_row_indices)

        logger.info(
            f"Found {results['total_empty_rows']} empty rows across "
            f"{len(sheets_to_check)} sheet(s)"
        )

        return json.dumps(results, indent=2)

    except Exception as e:
        logger.error(f"Failed to detect empty rows: {e}")
        return json.dumps({"error": str(e)})
