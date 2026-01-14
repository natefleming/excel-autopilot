# Databricks notebook source
# MAGIC %pip install --quiet --upgrade --requirement ../requirements.txt
# MAGIC %restart_python

# COMMAND ----------

# Verify installed packages
from importlib.metadata import version

print(f"databricks-langchain=={version('databricks-langchain')}")
print(f"databricks-sdk=={version('databricks-sdk')}")
print(f"dateparser=={version('dateparser')}")
print(f"langchain=={version('langchain')}")
print(f"langgraph=={version('langgraph')}")
print(f"loguru=={version('loguru')}")
print(f"mlflow=={version('mlflow')}")
print(f"openpyxl=={version('openpyxl')}")
print(f"pandas=={version('pandas')}")
print(f"pyflakes=={version('pyflakes')}")
print(f"pydantic=={version('pydantic')}")
print(f"python-dotenv=={version('python-dotenv')}")
print(f"python-Levenshtein=={version('python-Levenshtein')}")
print(f"thefuzz=={version('thefuzz')}")

# COMMAND ----------

# Add src directory to path for imports
import sys

sys.path.append("../src")

# COMMAND ----------

# Configure logging for notebook environment
import sys
from loguru import logger

logger.remove()
logger.add(
    sys.stderr,
    format=(
        "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
        "<level>{level: <8}</level> | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
        "<level>{message}</level>"
    ),
    level="INFO",
    colorize=True,
)

# COMMAND ----------

# Enable autoreload for development
%load_ext autoreload
%autoreload 2

# COMMAND ----------

# Load environment variables from .env file
from dotenv import find_dotenv, load_dotenv

_ = load_dotenv(find_dotenv())

# COMMAND ----------

# Enable MLflow tracing
import mlflow

mlflow.langchain.autolog()
print("MLflow LangChain autolog enabled")

# COMMAND ----------

# Create the workflow
from langgraph.graph.state import CompiledStateGraph
from graph import create_workflow

workflow: CompiledStateGraph = create_workflow()

print("Workflow created successfully!")
print(f"Workflow nodes: {list(workflow.nodes.keys())}")

# COMMAND ----------

# Display the workflow graph
from IPython.display import Image, display

try:
    display(Image(workflow.get_graph(xray=True).draw_mermaid_png()))
except Exception as e:
    print(f"Could not render graph image: {e}")
    print("Graph structure:")
    print(workflow.get_graph().draw_ascii())

# COMMAND ----------

# Prepare initial state for workflow execution
from pathlib import Path
from typing import Any

from state import ExcelProcessorState, WorkflowStatus

# Define file paths
input_file_path = Path("../incoming/test_data_invalid.xlsx").resolve()
output_file_path = Path("../processed/test_data_clean.xlsx").resolve()
working_file_path = Path("../working").resolve()

# Ensure working directory exists
working_file_path.mkdir(parents=True, exist_ok=True)

print(f"Input file: {input_file_path}")
print(f"Output file: {output_file_path}")
print(f"Working directory: {working_file_path}")
print(f"Input file exists: {input_file_path.exists()}")

# COMMAND ----------

# Create initial state
initial_state: dict[str, Any] = {
    "messages": [],
    "input_file_path": str(input_file_path),
    "output_file_path": str(output_file_path),
    "working_file_path": str(working_file_path),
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
    "max_iterations": 3,
    "error_message": "",
}

print("Initial state created")
print(f"Status: {initial_state['status']}")
print(f"Max iterations: {initial_state['max_iterations']}")

# COMMAND ----------

# Run the workflow
config: dict[str, Any] = {}

print("Starting workflow execution...")
result = await workflow.ainvoke(input=initial_state, config=config)
print("Workflow execution complete!")

# COMMAND ----------

# Display results summary
print("\n" + "=" * 60)
print("WORKFLOW RESULTS")
print("=" * 60)

print(f"\nFinal Status: {result.get('status')}")
print(f"Validation Passed: {result.get('validation_passed')}")
print(f"Iterations: {result.get('iteration_count')}")

detected_issues = result.get("detected_issues", [])
print(f"\nDetected Issues ({len(detected_issues)}):")
for i, issue in enumerate(detected_issues[:10], 1):
    issue_type = issue.get("type", "unknown")
    severity = issue.get("severity", "unknown")
    description = issue.get("description", "")
    print(f"  {i}. [{severity}] {issue_type}: {description[:50]}")

remaining_issues = result.get("remaining_issues", [])
if remaining_issues:
    print(f"\nRemaining Issues ({len(remaining_issues)}):")
    for i, issue in enumerate(remaining_issues[:5], 1):
        print(f"  {i}. {issue}")

error_message = result.get("error_message")
if error_message:
    print(f"\nError: {error_message}")

print("=" * 60)

# COMMAND ----------

# Display issues summary from analysis
issues_summary = result.get("issues_summary", "")
if issues_summary:
    print("Issues Summary:")
    print("-" * 40)
    print(issues_summary)

# COMMAND ----------

# Display fix plan
fix_plan = result.get("fix_plan", {})
if fix_plan:
    print("Fix Plan:")
    print("=" * 60)
    
    # Display summary
    summary = fix_plan.get("summary", "")
    if summary:
        print(f"\nSummary:\n{summary}\n")
    
    # Display steps
    steps = fix_plan.get("steps", [])
    if steps:
        print(f"Cleaning Steps ({len(steps)}):")
        print("-" * 60)
        for step in steps:
            if isinstance(step, dict):
                step_num = step.get("step_number", "?")
                operation = step.get("operation", "unknown")
                target = step.get("target", "")
                details = step.get("details", "")
                print(f"\n{step_num}. {operation.upper()}")
                if target:
                    print(f"   Target: {target}")
                if details:
                    print(f"   Details: {details}")
            else:
                print(f"\n- {step}")
    
    # Display impact and strategy
    print("\n" + "-" * 60)
    estimated_impact = fix_plan.get("estimated_row_impact", "unknown")
    print(f"Estimated Row Impact: {estimated_impact}")
    
    rollback = fix_plan.get("rollback_strategy", "")
    if rollback:
        print(f"Rollback Strategy: {rollback}")
    
    prerequisites = fix_plan.get("prerequisites", [])
    if prerequisites:
        print(f"\nPrerequisites:")
        for prereq in prerequisites:
            print(f"  - {prereq}")
    
    print("=" * 60)

# COMMAND ----------

# Display generated code
generated_code = result.get("generated_code", {})
if generated_code:
    print("Generated Code")
    print("-" * 40)
    
    # Display description
    description = generated_code.get("description", "")
    if description:
        print(f"\nDescription: {description}\n")
    
    # Display imports required
    imports_required = generated_code.get("imports_required", [])
    if imports_required:
        print(f"Imports Required: {', '.join(imports_required)}\n")
    
    # Display main code
    main_code = generated_code.get("main_code", "")
    if main_code:
        # Unescape common escape sequences from JSON serialization
        main_code = main_code.replace("\\n", "\n")
        main_code = main_code.replace("\\t", "\t")
        main_code = main_code.replace('\\"', '"')
        main_code = main_code.replace("\\'", "'")
        
        print("\n--- Main Code ---")
        code_lines = main_code.split("\n")
        print("\n".join(code_lines[:50]))
        if len(code_lines) > 50:
            print(f"... (showing 50 of {len(code_lines)} lines)")
    
    # Display helper functions if any
    helper_functions = generated_code.get("helper_functions", [])
    if helper_functions:
        print(f"\n\n--- Helper Functions ({len(helper_functions)}) ---")
        for i, helper in enumerate(helper_functions, 1):
            if isinstance(helper, dict):
                func_name = helper.get("function_name", f"helper_{i}")
                print(f"\n{i}. {func_name}")
            else:
                print(f"\n{i}. {helper}")

# COMMAND ----------

# Display execution results
execution_results = result.get("execution_results", [])
if execution_results:
    print(f"Execution Results: {len(execution_results)}")
    print("-" * 40)
    for i, exec_result in enumerate(execution_results, 1):
        print(f"\n--- Result {i} ---")
        if isinstance(exec_result, dict):
            status = exec_result.get("status", "unknown")
            print(f"Status: {status}")
            raw = exec_result.get("raw_response", "")
            if raw:
                print(raw[:500])
        else:
            print(str(exec_result)[:500])

# COMMAND ----------

# Check messages history
from langchain_core.messages import BaseMessage

messages = result.get("messages", [])
print(f"Total messages in conversation: {len(messages)}")
print("-" * 40)

# Show last few messages
for msg in messages[-5:]:
    if isinstance(msg, BaseMessage):
        role = msg.type
        content = msg.content
    else:
        role = "unknown"
        content = str(msg)
    print(f"\n[{role}]")
    if isinstance(content, str):
        print(content[:300] + ("..." if len(content) > 300 else ""))
    else:
        print(str(content)[:300])

# COMMAND ----------

# Verify output file was created (if workflow succeeded)
if result.get("validation_passed"):
    output_path = Path(result.get("output_file_path", ""))
    if output_path.exists():
        print(f"✓ Output file created: {output_path}")
        print(f"  Size: {output_path.stat().st_size / 1024:.1f} KB")
    else:
        print(f"✗ Output file not found: {output_path}")
else:
    print("Workflow did not complete successfully - no output file expected")

# COMMAND ----------

import pandas as pd
from pyspark.sql import SparkSession

def load_excel_sheet(file_path: str, sheet_index: int = 0, header_row: int = None):
    """
    Load Excel sheet by index and return Spark DataFrame.
    
    Args:
        file_path: Path to Excel file in workspace
        sheet_index: Sheet index (0-based, default is first sheet)
        header_row: Header row index (if None, auto-detect)
    
    Returns:
        Spark DataFrame
    """
    spark = SparkSession.builder.getOrCreate()
    
    # Auto-detect header row if not specified
    if header_row is None:
        df_raw = pd.read_excel(file_path, sheet_name=sheet_index, header=None, nrows=10)
        
        # Find first row that looks like a header (mostly text, mostly non-null)
        header_row = 0
        for idx in range(len(df_raw)):
            row = df_raw.iloc[idx]
            non_null_ratio = row.notna().sum() / len(row)
            text_ratio = sum(isinstance(val, str) for val in row) / len(row)
            
            if non_null_ratio > 0.5 and text_ratio > 0.5:
                header_row = idx
                break
    
    # Read with correct header row
    df_pandas = pd.read_excel(file_path, sheet_name=sheet_index, header=header_row)
    
    # Clean column names
    df_pandas.columns = [str(col).strip().replace('\n', ' ') for col in df_pandas.columns]
    
    # Drop completely empty rows and columns
    df_pandas = df_pandas.dropna(how='all').dropna(axis=1, how='all')
    
    # Replace inf values with None
    df_pandas = df_pandas.replace([float('inf'), float('-inf')], None)
    
    # Convert object columns to string properly
    for col in df_pandas.select_dtypes(include=['object']).columns:
        df_pandas[col] = df_pandas[col].astype(str).replace('nan', None)
    
    # Convert to Spark
    df_spark = spark.createDataFrame(df_pandas)
    
    return df_spark


# COMMAND ----------

# Usage in Databricks

df = load_excel_sheet(input_file_path, sheet_index=0)
df.show()

# COMMAND ----------

df = load_excel_sheet(output_file_path, sheet_index=0)
df.show()