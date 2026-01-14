"""Pydantic schemas for structured agent outputs.

These schemas define the expected output format for each agent in the
Excel Processor workflow. Using structured output ensures reliable
parsing and validation of agent responses.
"""

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


# =============================================================================
# Shared Enums
# =============================================================================


class IssueSeverity(str, Enum):
    """Severity levels for detected issues."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class IssueType(str, Enum):
    """Types of data quality issues."""

    MISSING_VALUES = "missing_values"
    DUPLICATES = "duplicates"
    INCONSISTENT_FORMATTING = "inconsistent_formatting"
    DATA_TYPE_MISMATCH = "data_type_mismatch"
    INVALID_ENTRIES = "invalid_entries"
    OUTLIERS = "outliers"
    STRUCTURAL_PROBLEMS = "structural_problems"
    OTHER = "other"


class ExecutionStatus(str, Enum):
    """Status of code execution."""

    SUCCESS = "success"
    PARTIAL_SUCCESS = "partial_success"
    FAILED = "failed"


class ValidationStatus(str, Enum):
    """Overall validation assessment."""

    PASSED = "passed"
    NEEDS_REVISION = "needs_revision"
    FAILED = "failed"


class IssueResolutionStatus(str, Enum):
    """Status of issue resolution."""

    RESOLVED = "resolved"
    PARTIALLY_RESOLVED = "partially_resolved"
    NOT_RESOLVED = "not_resolved"


# =============================================================================
# Analyzer Agent Schemas
# =============================================================================


class DetectedIssue(BaseModel):
    """A single data quality issue detected in the Excel file."""

    type: IssueType = Field(description="The category of the issue")
    severity: IssueSeverity = Field(description="How critical is this issue")
    description: str = Field(description="Detailed description of the issue")
    location: str = Field(
        description="Where the issue was found (sheet name, column, row range)"
    )
    count: int = Field(default=0, description="Number of affected cells/rows")
    examples: list[str] = Field(
        default_factory=list, description="Specific examples of the issue (up to 5)"
    )


class AnalysisResult(BaseModel):
    """Structured output from the Analyzer agent."""

    issues: list[DetectedIssue] = Field(
        description="List of all detected data quality issues"
    )
    summary: str = Field(
        description="Brief summary of the overall data quality assessment"
    )
    total_rows_analyzed: int = Field(
        default=0, description="Total number of rows analyzed"
    )
    total_columns_analyzed: int = Field(
        default=0, description="Total number of columns analyzed"
    )
    sheets_analyzed: list[str] = Field(
        default_factory=list, description="Names of sheets that were analyzed"
    )
    recommended_priority: list[str] = Field(
        default_factory=list, description="Recommended order to address issues"
    )


# =============================================================================
# Planner Agent Schemas
# =============================================================================


class CleaningStep(BaseModel):
    """A single step in the cleaning plan."""

    step_number: int = Field(description="Order of execution (1-based)")
    operation: str = Field(
        description="The cleaning operation to perform (e.g., 'remove duplicates', 'standardize date format')"
    )
    target: str = Field(
        description="Target location (sheet name, column name, or 'all')"
    )
    details: str = Field(
        description="Specific details about how to perform the operation"
    )
    expected_outcome: str = Field(
        description="What should be true after this step completes"
    )
    validation_criteria: str = Field(
        description="How to verify the step was successful"
    )
    risk_level: IssueSeverity = Field(
        default=IssueSeverity.LOW,
        description="Potential risk of data loss or corruption",
    )


class CleaningPlan(BaseModel):
    """Structured output from the Planner agent."""

    steps: list[CleaningStep] = Field(
        description="Ordered list of cleaning steps to execute"
    )
    summary: str = Field(description="Brief overview of the cleaning strategy")
    estimated_row_impact: str = Field(
        default="unknown",
        description="Estimated impact on row count (e.g., '-5%', 'no change')",
    )
    backup_recommendation: str = Field(
        default="Always create a backup before executing",
        description="Recommendation for backing up data",
    )
    rollback_strategy: str = Field(
        default="Restore from original file",
        description="How to undo changes if needed",
    )
    prerequisites: list[str] = Field(
        default_factory=list, description="Any prerequisites or dependencies"
    )


# =============================================================================
# Code Generator Agent Schemas
# =============================================================================


class GeneratedCodeBlock(BaseModel):
    """A block of generated Python code."""

    code: str = Field(description="The Python code to execute")
    description: str = Field(description="What this code does")
    target_issues: list[str] = Field(
        default_factory=list, description="Which issues this code addresses"
    )


class GeneratedCode(BaseModel):
    """Structured output from the Code Generator agent."""

    main_code: str = Field(
        description="The complete Python code for the cleaning operation. This should be a complete, executable script."
    )
    helper_functions: list[GeneratedCodeBlock] = Field(
        default_factory=list,
        description="Individual helper functions that are part of the main code",
    )
    imports_required: list[str] = Field(
        default_factory=list,
        description="Python packages required (e.g., ['pandas', 'numpy'])",
    )
    description: str = Field(description="Overall description of what the code does")
    expected_output_format: str = Field(
        default="Excel file", description="What format the output will be in"
    )


# =============================================================================
# Executor Agent Schemas
# =============================================================================


class ExecutionStatistic(BaseModel):
    """A single statistic from execution."""

    name: str = Field(description="Name of the statistic")
    value: str = Field(description="Value of the statistic")


class ExecutionReport(BaseModel):
    """Structured output from the Executor agent."""

    status: ExecutionStatus = Field(description="Overall execution status")
    summary: str = Field(
        description="Brief summary of what was executed and the results"
    )
    steps_executed: int = Field(
        default=0, description="Number of cleaning steps that were executed"
    )
    steps_successful: int = Field(
        default=0, description="Number of steps that completed successfully"
    )
    steps_failed: int = Field(default=0, description="Number of steps that failed")
    statistics: list[ExecutionStatistic] = Field(
        default_factory=list,
        description="Statistics about the execution (rows processed, changes made, etc.)",
    )
    output_file_path: str = Field(
        default="", description="Path to the output file if created"
    )
    errors: list[str] = Field(
        default_factory=list, description="List of errors encountered during execution"
    )
    warnings: list[str] = Field(
        default_factory=list,
        description="List of warnings encountered during execution",
    )


# =============================================================================
# Validator Agent Schemas
# =============================================================================


class IssueResolution(BaseModel):
    """Status of a previously detected issue after cleaning."""

    original_issue_type: str = Field(description="The type of the original issue")
    original_description: str = Field(
        description="Brief description of the original issue"
    )
    resolution_status: IssueResolutionStatus = Field(
        description="Whether the issue was resolved"
    )
    notes: str = Field(default="", description="Additional notes about the resolution")


class NewIssue(BaseModel):
    """A new issue introduced during cleaning."""

    type: str = Field(description="Type of the new issue")
    description: str = Field(description="Description of the issue")
    severity: IssueSeverity = Field(description="Severity of the issue")
    location: str = Field(default="", description="Where the issue was found")


class ValidationResult(BaseModel):
    """Structured output from the Validator agent."""

    status: ValidationStatus = Field(description="Overall validation assessment")
    passed: bool = Field(
        description="Whether validation passed (True) or failed (False)"
    )
    summary: str = Field(description="Brief summary of the validation results")
    issue_resolutions: list[IssueResolution] = Field(
        default_factory=list, description="Status of each original issue"
    )
    new_issues: list[NewIssue] = Field(
        default_factory=list,
        description="Any new issues introduced by the cleaning process",
    )
    quality_score_before: float = Field(
        default=0.0, description="Data quality score before cleaning (0-1)"
    )
    quality_score_after: float = Field(
        default=0.0, description="Data quality score after cleaning (0-1)"
    )
    recommendations: list[str] = Field(
        default_factory=list, description="Recommendations for further improvements"
    )
