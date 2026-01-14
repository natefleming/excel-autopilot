"""Excel file writing tools."""

import json
from pathlib import Path

import mlflow
import pandas as pd
from langchain.tools import tool
from loguru import logger


@tool
@mlflow.trace(name="write_excel_file", span_type="tool")
def write_excel_file(
    data: str,
    output_path: str,
    sheet_name: str = "Sheet1",
) -> str:
    """Write data to an Excel file.

    Args:
        data: JSON string containing data to write. Should be a list of dictionaries
              where each dictionary represents a row.
        output_path: Path where the Excel file should be saved.
        sheet_name: Name of the sheet to create.

    Returns:
        JSON string with write operation result.
    """
    try:
        # Parse the input data
        parsed_data = json.loads(data)

        if isinstance(parsed_data, dict) and "data" in parsed_data:
            # Handle format from read_sheet_data
            rows = parsed_data["data"]
        elif isinstance(parsed_data, list):
            rows = parsed_data
        else:
            return json.dumps(
                {"success": False, "error": "Data must be a list of dictionaries"}
            )

        df = pd.DataFrame(rows)

        # Ensure output directory exists
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        # Write to Excel
        df.to_excel(output_file, sheet_name=sheet_name, index=False)

        logger.info(f"Successfully wrote {len(df)} rows to {output_path}")

        return json.dumps(
            {
                "success": True,
                "output_path": str(output_file),
                "rows_written": len(df),
                "columns_written": len(df.columns),
            }
        )

    except json.JSONDecodeError as e:
        return json.dumps({"success": False, "error": f"Invalid JSON: {e}"})
    except Exception as e:
        logger.error(f"Error writing Excel file: {e}")
        return json.dumps({"success": False, "error": str(e)})
