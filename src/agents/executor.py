"""Executor agent for running generated cleaning code."""

from langchain.agents import create_agent
from langchain.agents.middleware import ModelRequest, dynamic_prompt
from langchain.agents.structured_output import ToolStrategy
from langgraph.graph.state import CompiledStateGraph

from agents.base import (
    get_llm,
    get_model_retry_middleware,
)
from schemas import ExecutionReport
from state import ExcelProcessorState

# User message template for the executor agent
EXECUTOR_USER_MESSAGE = (
    "Execute the generated cleaning code. "
    "Input file: '{input_file_path}', Output file: '{output_file_path}'."
)
from tools import (
    compare_excel_files,
    execute_python_code,
    write_excel_file,
)


@dynamic_prompt
def executor_prompt(request: ModelRequest) -> str:
    """Generate dynamic system prompt for the executor agent.

    Incorporates generated code and file paths into the prompt.
    """
    state = request.state
    input_file = state.get("input_file_path", "input.xlsx")
    output_file = state.get("output_file_path", "output.xlsx")
    generated_code = state.get("generated_code", {})
    iteration = state.get("iteration_count", 0)

    # Get the code to execute
    code_text = _format_generated_code(generated_code)

    return f"""You are an Excel Data Cleaning Executor responsible for running validated code and monitoring execution.

File Paths:
- Input file: {input_file}
- Output file: {output_file}
Execution iteration: {iteration + 1}

Generated Code to Execute:
{code_text}

Available Tools:
- execute_python_code: Run Python code for data cleaning
- write_excel_file: Write data to Excel if needed
- compare_excel_files: Compare original and cleaned files

Your responsibilities:
1. Execute the generated cleaning code using execute_python_code
2. Pass the correct input_file_path and output_file_path to the tool
3. Monitor execution and capture all outputs
4. If execution fails, analyze the error and report it
5. After successful execution, compare files using compare_excel_files
6. Generate a comprehensive execution report

Execution Steps:
1. Call execute_python_code with:
   - code: The main cleaning code
   - input_file_path: {input_file}
   - output_file_path: {output_file}
2. Check if execution was successful
3. If successful, call compare_excel_files to compare before/after states
4. Report the results

IMPORTANT: 
- You must actually execute the code using the tools available.
- Do not just describe what should happen - USE THE TOOLS to run the code.
"""


def _format_generated_code(generated_code: dict) -> str:
    """Format generated code for the executor."""
    if not generated_code:
        return "No code has been generated yet."

    # Handle structured GeneratedCode format
    code = ""
    if isinstance(generated_code, dict):
        code = generated_code.get("main_code", "")
        if not code:
            # Try legacy format
            code = generated_code.get("code", "")
    
    if not code:
        return str(generated_code)[:2000]
    
    # Unescape common escape sequences from JSON serialization
    code = code.replace("\\n", "\n")
    code = code.replace("\\t", "\t")
    code = code.replace('\\"', '"')
    code = code.replace("\\'", "'")
    
    return code


def create_executor_agent() -> CompiledStateGraph:
    """Create the executor agent with code execution tools and structured output.

    Returns:
        Compiled agent graph for executing cleaning code.
    """
    tools = [
        execute_python_code,
        write_excel_file,
        compare_excel_files,
    ]

    agent: CompiledStateGraph = create_agent(
        model=get_llm(),
        tools=tools,
        middleware=[
            get_model_retry_middleware(),
            executor_prompt,
        ],
        state_schema=ExcelProcessorState,
        response_format=ToolStrategy(ExecutionReport),
    )

    return agent
