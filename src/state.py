"""State definitions for the Excel Processor workflow."""

from typing import Any
from enum import Enum

from langchain.agents import AgentState


class WorkflowStatus(str, Enum):
    """Status of the workflow execution."""

    INITIALIZED = "initialized"
    ANALYZING = "analyzing"
    PLANNING = "planning"
    AWAITING_PLAN_APPROVAL = "awaiting_plan_approval"
    GENERATING_CODE = "generating_code"
    AWAITING_CODE_APPROVAL = "awaiting_code_approval"
    EXECUTING = "executing"
    VALIDATING = "validating"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ExcelProcessorState(AgentState):
    """State for the Excel processor workflow.

    Extends AgentState (TypedDict) with Excel-specific fields.
    The base AgentState provides:
        - messages: Annotated[list[AnyMessage], add_messages]
    """

    # Input/Output files
    input_file_path: str
    output_file_path: str
    working_file_path: str
    file_fingerprint: str

    # Sheet and column metadata
    sheet_names: list[str]
    column_info: dict[str, Any]

    # Issue detection
    detected_issues: list[dict[str, Any]]
    issues_summary: str

    # Fix planning
    fix_plan: dict[str, Any]
    plan_approved: bool
    plan_feedback: str

    # Code generation
    generated_code: list[dict[str, Any]]
    code_approved: bool
    code_feedback: str

    # Code validation (for retry logic)
    code_validation_errors: list[dict[str, Any]]
    code_generation_retries: int
    max_code_generation_retries: int

    # Execution
    backup_path: str  # Path to backup file (empty if not created yet)
    execution_results: list[dict[str, Any]]

    # Validation
    remaining_issues: list[dict[str, Any]]
    validation_passed: bool

    # Workflow control
    status: str  # WorkflowStatus value
    iteration_count: int
    max_iterations: int
    error_message: str
