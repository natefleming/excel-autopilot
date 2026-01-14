# Agentic Excel Data Processor

An intelligent, multi-agent system for automated Excel data quality detection and cleaning. Built with LangChain v1.0 and LangGraph, this application uses specialized AI agents to analyze, plan, generate code, execute fixes, and validate data quality improvements.

## Features

- **Automated Issue Detection**: Identifies missing values, duplicates, inconsistent formatting, data type mismatches, outliers, and structural problems
- **Intelligent Planning**: Creates prioritized cleaning strategies based on detected issues
- **Code Generation**: Produces executable Python code for data transformations
- **Code Validation**: Three-stage validation (compile, AST, pyflakes) before execution
- **Automatic Retry**: Re-generates code when validation fails with error context
- **Iterative Improvement**: Loops through analyze-plan-fix cycles until quality targets are met
- **Dual Execution**: Runs from CLI or Databricks notebooks
- **Structured Output**: Uses Pydantic models for reliable agent responses
- **Comprehensive Logging**: Tracks node transitions, generated code, and errors
- **MLflow Tracing**: Integrated observability with `mlflow.langchain.autolog()`
- **Rate Limit Handling**: Automatic retry with exponential backoff for LLM API errors
- **Single Backup**: Creates one backup per workflow run (not per retry)

## Architecture

### Workflow

```mermaid
flowchart TD
    Start([Start]) --> A[Analyze Excel File]
    A --> A1{Issues Found?}
    A1 -->|No| End1([End - File Clean])
    A1 -->|Yes| B[Plan Cleaning Strategy]
    B --> C[Generate Python Code]
    C --> D[Validate Code]
    D --> D1{Syntax/AST/Pyflakes<br/>Errors?}
    D1 -->|Yes & retries left| C
    D1 -->|No| E[Execute Code]
    D1 -->|Max retries| E
    E --> F[Validate Results]
    F --> G{Data Quality<br/>Improved?}
    G -->|No & iterations left| A
    G -->|Yes| End2([End - Success])
    G -->|Max iterations reached| End3([End - Partial])
```

### Key Features

- **Two Retry Loops**: Inner loop retries code generation on validation errors; outer loop re-analyzes if issues remain
- **Graceful Termination**: Exits cleanly when file is clean, max retries reached, or errors occur
- **State Preservation**: Each node updates shared state for downstream agents

## Components

### Agents (`src/agents/`)

| Agent | Purpose | Tools | Structured Output |
|-------|---------|-------|-------------------|
| **Analyzer** | Detects data quality issues | `read_excel_file`, `get_column_statistics`, `find_outliers`, `detect_patterns` | `AnalysisResult` |
| **Planner** | Creates cleaning strategy | None (uses state) | `CleaningPlan` |
| **Code Generator** | Produces Python cleaning code | None (uses state) | `GeneratedCode` |
| **Executor** | Runs generated code safely | `create_backup`, `execute_python_code`, `compare_excel_files` | `ExecutionReport` |
| **Validator** | Verifies cleaning results | `validate_excel_data`, `get_data_quality_score` | `ValidationResult` |

### Tools (`src/tools/`)

#### Reading Tools (`readers.py`)
- `read_excel_file` - Extract metadata, sheets, columns, images
- `read_sheet_data` - Get data from specific sheets
- `get_column_values` - Retrieve column values with statistics
- `get_sheet_dimensions` - Get row/column counts
- `get_unique_values` - Get unique values with counts

#### Analysis Tools (`analysis.py`)
- `get_column_statistics` - Mean, median, min, max, quartiles
- `find_outliers` - IQR or z-score outlier detection
- `detect_patterns` - Find format inconsistencies (dates, case, whitespace)
- `check_value_consistency` - Fuzzy matching for typos
- `find_anomalies` - Combined anomaly detection

#### Validation Tools (`validation.py`)
- `validate_excel_data` - Check nulls, duplicates, type consistency
- `get_data_quality_score` - Calculate quality score (0-1) with letter grade

#### Execution Tools (`execution.py`)
- `execute_python_code` - Run generated code in sandboxed environment

#### Utility Tools (`utilities.py`)
- `create_backup` - Create timestamped backup copies
- `compare_excel_files` - Compare before/after file states

#### Code Validation (`code_validator.py`)
- `compile_check` - Syntax validation
- `ast_check_undefined` - Find undefined names via AST
- `pyflakes_check` - Full static analysis
- `validate_generated_code` - Combined validation pipeline

### Helper Functions (`helpers.py`)

Pre-loaded in the code execution environment:

| Category | Functions |
|----------|-----------|
| **Text Cleaning** | `_clean_text_cell`, `_standardize_text`, `_normalize_phone`, `_normalize_email`, `_trim_all_columns` |
| **Date Handling** | `_standardize_date`, `_convert_to_datetime` |
| **DataFrame Ops** | `_remove_duplicates`, `_fill_missing_values`, `_replace_value`, `_drop_empty_rows`, `_convert_to_numeric` |
| **Utilities** | `_ensure_parent_dir`, `_now_ts`, `_rename_columns`, `_reorder_columns`, `_filter_rows` |

### State Management (`state.py`)

The workflow state (`ExcelProcessorState`) extends LangChain's `AgentState` with:

- File paths (input, output, working)
- Detected issues and summaries
- Fix plan and approval status
- Generated code and validation errors
- Backup path (ensures single backup per workflow run)
- Execution results
- Retry counters and iteration tracking

### Schemas (`schemas.py`)

Pydantic models for structured agent outputs:

- `AnalysisResult` - Issues found with severity and location
- `CleaningPlan` - Ordered steps with risk levels
- `GeneratedCode` - Main code, helpers, imports
- `ExecutionReport` - Status, statistics, errors
- `ValidationResult` - Pass/fail with quality scores

## Installation

```bash
# Clone the repository
cd agentic-data

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### Requirements

- Python 3.11+
- LangChain 1.2+
- LangGraph 1.0+
- MLflow 3.8+ (for tracing and observability)
- Databricks SDK (for notebook execution)
- OpenAI or Azure OpenAI API access

### Environment Variables

Create a `.env` file:

```env
# OpenAI
OPENAI_API_KEY=sk-...

# Or Azure OpenAI
AZURE_OPENAI_API_KEY=...
AZURE_OPENAI_ENDPOINT=https://...
AZURE_OPENAI_DEPLOYMENT_NAME=gpt-4

# Optional: Databricks
DATABRICKS_HOST=https://...
DATABRICKS_TOKEN=...

# Optional: LLM Retry Settings (for rate limit handling)
LLM_MAX_RETRIES=5          # Max retry attempts (default: 5)
LLM_INITIAL_DELAY=1.0      # Initial delay in seconds (default: 1.0)
LLM_BACKOFF_FACTOR=2.0     # Exponential backoff multiplier (default: 2.0)
```

## Usage

### Command Line

```bash
cd src

# Basic usage
python main.py ../samples/test_data_invalid.xlsx -o ../samples/output_clean.xlsx

# With options
python main.py input.xlsx \
    --output output_clean.xlsx \
    --working-dir ./working \
    --max-iterations 5 \
    --verbose
```

#### CLI Options

| Option | Description | Default |
|--------|-------------|---------|
| `input_file` | Input Excel file path | Required |
| `-o, --output` | Output file path | `{input}_cleaned.xlsx` |
| `-w, --working-dir` | Working directory | `./working` |
| `-m, --max-iterations` | Max cleanup iterations | 3 |
| `-v, --verbose` | Enable verbose logging | False |

### Databricks Notebook

```python
# notebooks/excel_processor.py

# Set file paths
input_file = "/dbfs/mnt/data/raw/data.xlsx"
output_file = "/dbfs/mnt/data/processed/data_clean.xlsx"

# Run the workflow
from main import run_workflow
from pathlib import Path

result = await run_workflow(
    input_file=Path(input_file),
    output_file=Path(output_file),
    working_dir=Path("/dbfs/mnt/data/working"),
    max_iterations=3,
)

# Check results
if result["validation_passed"]:
    print("✓ Data cleaning successful!")
else:
    print(f"Issues remaining: {len(result['remaining_issues'])}")
```

## How It Works

### 1. Analysis Phase

The Analyzer agent examines the Excel file using tools to:
- Read file structure (sheets, columns, data types)
- Calculate statistics for each column
- Detect outliers using IQR or z-score methods
- Find pattern inconsistencies (date formats, case, whitespace)
- Check for similar values that may be typos

Output: List of issues with severity, location, and examples.

### 2. Planning Phase

The Planner agent creates a prioritized cleaning strategy:
- Orders steps by dependency and risk level
- Estimates impact on row counts
- Recommends backup strategy
- Groups related operations

Output: Ordered list of cleaning steps.

### 3. Code Generation Phase

The Code Generator produces executable Python code:
- Converts plan steps to pandas/openpyxl operations
- Uses pre-defined helper functions
- Includes error handling and progress logging
- Never overwrites original files

Output: Complete Python script.

### 4. Execution Phase

The Executor agent runs the generated code:

1. **Backup**: Creates timestamped backup of input file (once per workflow, skipped on retries)
2. **Validate Code**: Three-stage validation (compile → AST → pyflakes)
3. **Execute**: Runs code in sandboxed environment
4. **Compare**: Shows before/after statistics

If validation fails, the workflow loops back to Code Generation with error context. The backup path is preserved in state so retries don't create duplicate backups.

### 5. Validation Phase

The Validator agent verifies results:
- Reads the output file
- Calculates quality score (0-1)
- Checks if original issues are resolved
- Detects any new issues introduced

If issues remain and iterations are available, loops back to Analysis.

## Code Validation Pipeline

Generated code passes through three validation stages before execution:

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│  compile()  │────▶│  AST Check  │────▶│  pyflakes   │
│   Syntax    │     │  Undefined  │     │   Static    │
│   Errors    │     │    Names    │     │  Analysis   │
└─────────────┘     └─────────────┘     └─────────────┘
      │                   │                   │
      ▼                   ▼                   ▼
   Catches:           Catches:           Catches:
   - Missing :        - _my_func         - Unused imports
   - Bad indent       - undefined var    - Redefinitions
   - Unmatched ()     - typos            - Style issues
```

The AST checker properly handles:
- Function/class definitions and their scopes
- Lambda expressions (e.g., `lambda x: x.strip()`)
- Comprehensions, exception handlers, with statements
- Pre-injected names from the execution environment

## Project Structure

```
agentic-data/
├── README.md
├── requirements.txt
├── notebooks/
│   └── excel_processor.py      # Databricks notebook
├── samples/
│   └── test_data_invalid.xlsx  # Sample test file
└── src/
    ├── main.py                 # CLI entry point
    ├── graph.py                # LangGraph workflow definition
    ├── nodes.py                # Node functions (thin wrappers)
    ├── state.py                # Workflow state definition
    ├── schemas.py              # Pydantic output schemas
    ├── agents/
    │   ├── __init__.py
    │   ├── base.py             # LLM configuration
    │   ├── analyzer.py         # Analysis agent
    │   ├── planner.py          # Planning agent
    │   ├── code_generator.py   # Code generation agent
    │   ├── executor.py         # Execution agent
    │   └── validator.py        # Validation agent
    └── tools/
        ├── __init__.py         # Tool exports
        ├── helpers.py          # Dataclasses & helper functions
        ├── readers.py          # Excel reading tools
        ├── writers.py          # Excel writing tools
        ├── analysis.py         # Statistical analysis tools
        ├── validation.py       # Data validation tools
        ├── execution.py        # Code execution tool
        ├── utilities.py        # Backup & compare tools
        └── code_validator.py   # Code validation (AST, pyflakes)
```

## Configuration

### Agent Configuration (`agents/base.py`)

```python
def get_llm():
    """Get configured LLM instance."""
    return ChatOpenAI(
        model="gpt-4-turbo",
        temperature=0.1,  # Low temperature for consistent output
    )
```

### Agent Middleware

Each agent uses two middleware components:

1. **User Message Middleware**: Injects initial context for models requiring at least one message (e.g., Databricks/Claude)
2. **Model Retry Middleware**: Handles rate limits with exponential backoff (configurable via environment variables)

### Retry Limits

| Setting | Default | Description |
|---------|---------|-------------|
| `max_iterations` | 3 | Main workflow retry loops |
| `max_code_generation_retries` | 3 | Code validation retries |
| `LLM_MAX_RETRIES` | 5 | LLM API rate limit retries |

## Observability

### Logging

The application uses `loguru` for structured logging:

```
2024-01-14 11:46:44 | INFO | nodes:analyzer_node:176 - 
============================================================
  ANALYZER NODE
============================================================
2024-01-14 11:46:44 | INFO | nodes:analyzer_node:177 - Input file: /path/to/file.xlsx
2024-01-14 11:46:48 | INFO | nodes:_log_issues:41 - Detected Issues (3 total):
2024-01-14 11:46:48 | INFO | nodes:_log_issues:47 -   1. [HIGH] missing_values
2024-01-14 11:46:48 | INFO | nodes:_log_issues:49 -       Location: Column 'email', rows 5-10
```

Code validation logs function names being validated:

```
2024-01-14 13:46:03 | INFO | code_validator:validate_generated_code - Validating code: functions=['clean_excel_data'], lines=245
2024-01-14 13:46:03 | INFO | code_validator:validate_generated_code - [Stage 1/3] Compile check PASSED
2024-01-14 13:46:03 | INFO | code_validator:validate_generated_code - [Stage 2/3] AST check PASSED
2024-01-14 13:46:03 | INFO | code_validator:validate_generated_code - [Stage 3/3] Pyflakes check PASSED
2024-01-14 13:46:03 | INFO | code_validator:validate_generated_code - ✓ Code validation PASSED all stages
```

Enable verbose mode with `-v` flag for debug-level output.

### MLflow Tracing

The application integrates with MLflow for observability:

```python
# Automatic LangChain tracing
mlflow.langchain.autolog()

# Manual traces on tools and workflow
@mlflow.trace(name="excel_processor_workflow", span_type="workflow")
async def run_workflow(...):
    ...
```

All tools and agent nodes are decorated with `@mlflow.trace` for end-to-end visibility into:
- Agent invocations and responses
- Tool calls with inputs/outputs
- Workflow execution time and state transitions

## Error Handling

- **Code Validation Errors**: Automatic retry with error context in prompt
- **Execution Errors**: Captured and reported, workflow continues if possible
- **Max Retries Exceeded**: Workflow ends with partial results
- **File Not Found**: Graceful error with clear message

## License

MIT License
