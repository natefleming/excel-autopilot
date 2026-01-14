#!/usr/bin/env python3
"""CLI entry point for the Excel Processor workflow.

This module provides a command-line interface for running the Excel
data cleaning workflow outside of Databricks notebooks.

Usage:
    python main.py input.xlsx -o output.xlsx
    python main.py input.xlsx --max-iterations 5 --verbose
"""

import argparse
import asyncio
import sys
from pathlib import Path
from typing import Any

import mlflow
from loguru import logger

from graph import create_workflow
from state import ExcelProcessorState, WorkflowStatus


def setup_mlflow_tracing() -> None:
    """Configure MLflow tracing and LangChain autologging."""
    # Enable LangChain autolog for automatic tracing of LLM calls
    mlflow.langchain.autolog()
    logger.info("MLflow LangChain autolog enabled")


def setup_logging(verbose: bool = False) -> None:
    """Configure logging for CLI usage.

    Args:
        verbose: If True, enable debug-level logging.
    """
    logger.remove()
    level = "DEBUG" if verbose else "INFO"

    logger.add(
        sys.stderr,
        format=(
            "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
            "<level>{message}</level>"
        ),
        level=level,
        colorize=True,
    )


def create_initial_state(
    input_file: Path,
    output_file: Path,
    working_dir: Path,
    max_iterations: int = 3,
) -> dict[str, Any]:
    """Create the initial workflow state.

    Args:
        input_file: Path to the input Excel file.
        output_file: Path for the output Excel file.
        working_dir: Directory for intermediate files.
        max_iterations: Maximum cleanup iterations.

    Returns:
        Initial state dictionary.
    """
    return {
        "messages": [],
        "input_file_path": str(input_file.resolve()),
        "output_file_path": str(output_file.resolve()),
        "working_file_path": str(working_dir.resolve()),
        "file_fingerprint": "",
        "sheet_names": [],
        "column_info": {},
        "detected_issues": [],
        "issues_summary": "",
        "fix_plan": {},
        "plan_approved": False,
        "plan_feedback": "",
        "generated_code": [],
        "code_approved": False,
        "code_feedback": "",
        "code_validation_errors": [],
        "code_generation_retries": 0,
        "max_code_generation_retries": 3,
        "backup_path": "",
        "execution_results": [],
        "remaining_issues": [],
        "validation_passed": False,
        "status": WorkflowStatus.INITIALIZED.value,
        "iteration_count": 0,
        "max_iterations": max_iterations,
        "error_message": "",
    }


def print_result_summary(result: dict[str, Any]) -> None:
    """Print a summary of the workflow result.

    Args:
        result: Final workflow state.
    """
    status = result.get("status", "unknown")
    validation_passed = result.get("validation_passed", False)
    iteration_count = result.get("iteration_count", 0)
    detected_issues = result.get("detected_issues", [])
    remaining_issues = result.get("remaining_issues", [])
    error_message = result.get("error_message", "")

    print("\n" + "=" * 60)
    print("EXCEL PROCESSOR WORKFLOW SUMMARY")
    print("=" * 60)

    print(f"\nStatus: {status}")
    print(f"Validation Passed: {'Yes' if validation_passed else 'No'}")
    print(f"Iterations: {iteration_count}")
    print(f"Issues Detected: {len(detected_issues)}")
    print(f"Remaining Issues: {len(remaining_issues)}")

    if detected_issues:
        print("\nDetected Issues:")
        for i, issue in enumerate(detected_issues[:5], 1):
            issue_type = issue.get("type", "unknown")
            severity = issue.get("severity", "unknown")
            print(f"  {i}. [{severity}] {issue_type}")
        if len(detected_issues) > 5:
            print(f"  ... and {len(detected_issues) - 5} more")

    if error_message:
        print(f"\nError: {error_message}")

    if validation_passed:
        output_path = result.get("output_file_path", "unknown")
        print(f"\nOutput file: {output_path}")

    print("=" * 60 + "\n")


@mlflow.trace(name="excel_processor_workflow", span_type="workflow")
async def run_workflow(
    input_file: Path,
    output_file: Path,
    working_dir: Path,
    max_iterations: int = 3,
) -> dict[str, Any]:
    """Run the Excel processor workflow.

    Args:
        input_file: Path to the input Excel file.
        output_file: Path for the output Excel file.
        working_dir: Directory for intermediate files.
        max_iterations: Maximum cleanup iterations.

    Returns:
        Final workflow state.
    """
    # Validate input file exists
    if not input_file.exists():
        raise FileNotFoundError(f"Input file not found: {input_file}")

    # Ensure working directory exists
    working_dir.mkdir(parents=True, exist_ok=True)

    # Create initial state
    initial_state = create_initial_state(
        input_file=input_file,
        output_file=output_file,
        working_dir=working_dir,
        max_iterations=max_iterations,
    )

    # Create and run workflow
    logger.info(f"Starting Excel processor workflow for: {input_file}")
    workflow = create_workflow()

    config: dict[str, Any] = {}
    result = await workflow.ainvoke(input=initial_state, config=config)

    logger.info(f"Workflow completed with status: {result.get('status')}")
    return result


def main() -> int:
    """Main CLI entry point.

    Returns:
        Exit code (0 for success, 1 for failure).
    """
    parser = argparse.ArgumentParser(
        description="Excel Data Cleaning Processor - Analyze and fix data quality issues",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    # Basic usage
    python main.py data.xlsx

    # Specify output file
    python main.py data.xlsx -o cleaned_data.xlsx

    # Increase max iterations
    python main.py data.xlsx --max-iterations 5

    # Enable verbose logging
    python main.py data.xlsx -v
        """,
    )

    parser.add_argument(
        "input_file",
        type=Path,
        help="Path to the input Excel file to process",
    )

    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Path for the output Excel file (default: input_clean.xlsx)",
    )

    parser.add_argument(
        "-w",
        "--working-dir",
        type=Path,
        default=Path("working"),
        help="Directory for intermediate files (default: ./working)",
    )

    parser.add_argument(
        "--max-iterations",
        type=int,
        default=3,
        help="Maximum number of cleanup iterations (default: 3)",
    )

    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable verbose logging",
    )

    args = parser.parse_args()

    # Setup logging
    setup_logging(verbose=args.verbose)

    # Setup MLflow tracing
    setup_mlflow_tracing()

    # Determine output file
    if args.output is None:
        output_file = args.input_file.with_stem(args.input_file.stem + "_clean")
    else:
        output_file = args.output

    try:
        # Run the workflow
        result = asyncio.run(
            run_workflow(
                input_file=args.input_file,
                output_file=output_file,
                working_dir=args.working_dir,
                max_iterations=args.max_iterations,
            )
        )

        # Print summary
        print_result_summary(result)

        # Return appropriate exit code
        if result.get("status") == WorkflowStatus.FAILED.value:
            return 1
        if result.get("validation_passed"):
            return 0
        return 1  # Validation didn't pass

    except FileNotFoundError as e:
        logger.error(str(e))
        return 1
    except KeyboardInterrupt:
        logger.warning("Workflow interrupted by user")
        return 130
    except Exception as e:
        logger.exception(f"Workflow failed with error: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
