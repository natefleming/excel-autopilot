"""Code validation utilities for generated Python code.

Provides multi-stage validation to catch errors before execution:
1. Syntax check using compile()
2. AST analysis for undefined names
3. pyflakes static analysis
"""

import ast
import re
from dataclasses import dataclass, field
from io import StringIO
from typing import Any

from loguru import logger


@dataclass
class ValidationError:
    """Represents a single validation error."""

    line: int
    column: int
    error_type: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "line": self.line,
            "column": self.column,
            "type": self.error_type,
            "message": self.message,
        }


@dataclass
class ValidationResult:
    """Result of code validation."""

    is_valid: bool
    stage_passed: str  # 'compile', 'ast', 'pyflakes', or 'all'
    errors: list[ValidationError] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "is_valid": self.is_valid,
            "stage_passed": self.stage_passed,
            "errors": [e.to_dict() for e in self.errors],
        }


def compile_check(code: str) -> ValidationResult:
    """Stage 1: Check code syntax using Python's compile().

    This catches syntax errors like missing colons, unmatched brackets,
    invalid syntax, etc.

    Args:
        code: Python source code to validate.

    Returns:
        ValidationResult with any syntax errors found.
    """
    try:
        compile(code, "<generated_code>", "exec")
        logger.debug("Compile check passed")
        return ValidationResult(is_valid=True, stage_passed="compile")
    except SyntaxError as e:
        error = ValidationError(
            line=e.lineno or 0,
            column=e.offset or 0,
            error_type="syntax_error",
            message=e.msg or str(e),
        )
        logger.warning(f"Compile check failed: {e.msg} at line {e.lineno}")
        return ValidationResult(
            is_valid=False,
            stage_passed="none",
            errors=[error],
        )


class UndefinedNameChecker(ast.NodeVisitor):
    """AST visitor that finds undefined names in code."""

    def __init__(self, known_names: set[str]) -> None:
        """Initialize with set of known/available names.

        Args:
            known_names: Set of names available in the execution environment.
        """
        self.known_names = known_names
        self.defined_names: set[str] = set()
        self.used_names: list[tuple[str, int, int]] = []  # (name, line, col)
        self.scope_stack: list[set[str]] = [set()]

    def _current_scope(self) -> set[str]:
        """Get all names defined in current and parent scopes."""
        all_names = set()
        for scope in self.scope_stack:
            all_names.update(scope)
        return all_names

    def _add_to_scope(self, name: str) -> None:
        """Add a name to the current scope."""
        self.scope_stack[-1].add(name)
        self.defined_names.add(name)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        """Track function definitions."""
        self._add_to_scope(node.name)

        # Create new scope for function body
        self.scope_stack.append(set())

        # Add function arguments to scope
        for arg in node.args.args:
            self._add_to_scope(arg.arg)
        for arg in node.args.posonlyargs:
            self._add_to_scope(arg.arg)
        for arg in node.args.kwonlyargs:
            self._add_to_scope(arg.arg)
        if node.args.vararg:
            self._add_to_scope(node.args.vararg.arg)
        if node.args.kwarg:
            self._add_to_scope(node.args.kwarg.arg)

        self.generic_visit(node)
        self.scope_stack.pop()

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        """Track async function definitions."""
        self._add_to_scope(node.name)
        self.scope_stack.append(set())

        for arg in node.args.args:
            self._add_to_scope(arg.arg)

        self.generic_visit(node)
        self.scope_stack.pop()

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        """Track class definitions."""
        self._add_to_scope(node.name)
        self.scope_stack.append(set())
        self.generic_visit(node)
        self.scope_stack.pop()

    def visit_Lambda(self, node: ast.Lambda) -> None:
        """Track lambda expression parameters."""
        # Create new scope for lambda body
        self.scope_stack.append(set())

        # Add lambda arguments to scope
        for arg in node.args.args:
            self._add_to_scope(arg.arg)
        for arg in node.args.posonlyargs:
            self._add_to_scope(arg.arg)
        for arg in node.args.kwonlyargs:
            self._add_to_scope(arg.arg)
        if node.args.vararg:
            self._add_to_scope(node.args.vararg.arg)
        if node.args.kwarg:
            self._add_to_scope(node.args.kwarg.arg)

        self.generic_visit(node)
        self.scope_stack.pop()

    def visit_Import(self, node: ast.Import) -> None:
        """Track imports."""
        for alias in node.names:
            name = alias.asname if alias.asname else alias.name.split(".")[0]
            self._add_to_scope(name)
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        """Track from imports."""
        for alias in node.names:
            name = alias.asname if alias.asname else alias.name
            self._add_to_scope(name)
        self.generic_visit(node)

    def visit_Name(self, node: ast.Name) -> None:
        """Track name usage."""
        if isinstance(node.ctx, ast.Store):
            # Assignment - define the name
            self._add_to_scope(node.id)
        elif isinstance(node.ctx, ast.Load):
            # Usage - record for checking
            self.used_names.append((node.id, node.lineno, node.col_offset))
        self.generic_visit(node)

    def visit_For(self, node: ast.For) -> None:
        """Track for loop variables."""
        # Visit target first to define loop variable
        if isinstance(node.target, ast.Name):
            self._add_to_scope(node.target.id)
        elif isinstance(node.target, ast.Tuple):
            for elt in node.target.elts:
                if isinstance(elt, ast.Name):
                    self._add_to_scope(elt.id)
        self.generic_visit(node)

    def visit_comprehension(self, node: ast.comprehension) -> None:
        """Track comprehension variables."""
        if isinstance(node.target, ast.Name):
            self._add_to_scope(node.target.id)
        self.generic_visit(node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        """Track exception handler variables."""
        if node.name:
            self._add_to_scope(node.name)
        self.generic_visit(node)

    def visit_With(self, node: ast.With) -> None:
        """Track with statement variables."""
        for item in node.items:
            if item.optional_vars:
                if isinstance(item.optional_vars, ast.Name):
                    self._add_to_scope(item.optional_vars.id)
        self.generic_visit(node)

    def get_undefined_names(self) -> list[tuple[str, int, int]]:
        """Get list of undefined names with their locations.

        Returns:
            List of (name, line, column) tuples for undefined names.
        """
        undefined = []
        all_defined = self.defined_names | self.known_names

        for name, line, col in self.used_names:
            if name not in all_defined:
                undefined.append((name, line, col))

        return undefined


def ast_check_undefined(code: str, known_names: set[str]) -> ValidationResult:
    """Stage 2: Check for undefined names using AST analysis.

    Parses the code and walks the AST to find names that are used but not
    defined within the code or in the known execution environment.

    Args:
        code: Python source code to validate.
        known_names: Set of names available in the execution environment.

    Returns:
        ValidationResult with any undefined name errors.
    """
    try:
        tree = ast.parse(code)
    except SyntaxError:
        # Syntax errors should be caught in stage 1
        return ValidationResult(is_valid=True, stage_passed="ast")

    # Add Python builtins to known names
    import builtins

    all_known = known_names | set(dir(builtins))

    checker = UndefinedNameChecker(all_known)
    checker.visit(tree)

    undefined = checker.get_undefined_names()

    if undefined:
        errors = [
            ValidationError(
                line=line,
                column=col,
                error_type="undefined_name",
                message=f"Name '{name}' is not defined",
            )
            for name, line, col in undefined
        ]
        logger.warning(f"AST check found {len(undefined)} undefined name(s)")
        return ValidationResult(
            is_valid=False,
            stage_passed="compile",
            errors=errors,
        )

    logger.debug("AST check passed")
    return ValidationResult(is_valid=True, stage_passed="ast")


def pyflakes_check(code: str, known_names: set[str] | None = None) -> ValidationResult:
    """Stage 3: Run pyflakes static analysis.

    Uses pyflakes to perform thorough static analysis including:
    - Undefined names
    - Unused imports
    - Redefined names
    - Other code quality issues

    Args:
        code: Python source code to validate.
        known_names: Set of names available in execution environment.
                    Used to filter out false positives for pre-injected names.

    Returns:
        ValidationResult with any pyflakes errors.
    """
    try:
        from pyflakes import api as pyflakes_api
        from pyflakes import reporter as pyflakes_reporter
    except ImportError:
        logger.warning("pyflakes not installed, skipping stage 3")
        return ValidationResult(is_valid=True, stage_passed="pyflakes_skipped")

    if known_names is None:
        known_names = set()

    warnings_io = StringIO()
    errors_io = StringIO()

    reporter = pyflakes_reporter.Reporter(warnings_io, errors_io)
    pyflakes_api.check(code, "<generated_code>", reporter)

    errors: list[ValidationError] = []

    # Parse pyflakes output
    for output in [errors_io.getvalue(), warnings_io.getvalue()]:
        for line in output.strip().split("\n"):
            if not line:
                continue

            # Format: "<filename>:<line>:<col>: <message>" or "<filename>:<line>: <message>"
            parts = line.split(":", 3)
            if len(parts) >= 3:
                try:
                    line_num = int(parts[1])
                    # Check if third part is column or message
                    try:
                        col_num = int(parts[2])
                        message = parts[3].strip() if len(parts) > 3 else ""
                    except ValueError:
                        col_num = 0
                        message = ":".join(parts[2:]).strip()

                    # Determine error type from message
                    error_type = "pyflakes_error"
                    if "undefined name" in message.lower():
                        error_type = "undefined_name"

                        # Filter out false positives for pre-injected names
                        # Extract the undefined name from message like "undefined name 'pd'"
                        match = re.search(
                            r"undefined name ['\"]?(\w+)['\"]?", message.lower()
                        )
                        if match:
                            undefined_name = match.group(1)
                            # Check against known names (case-sensitive check)
                            for known in known_names:
                                if (
                                    known.lower() == undefined_name
                                    or known == undefined_name
                                ):
                                    logger.debug(
                                        f"Filtering false positive: {undefined_name} is pre-injected"
                                    )
                                    error_type = "filtered"  # Mark for filtering
                                    break

                    elif "imported but unused" in message.lower():
                        error_type = "unused_import"
                    elif "redefinition" in message.lower():
                        error_type = "redefinition"
                    elif "f-string is missing placeholders" in message.lower():
                        # Common LLM code generation quirk - not a real error
                        logger.debug(f"Filtering f-string warning at line {line_num}")
                        error_type = "filtered"

                    # Only add if not filtered
                    if error_type != "filtered":
                        errors.append(
                            ValidationError(
                                line=line_num,
                                column=col_num,
                                error_type=error_type,
                                message=message,
                            )
                        )
                except (ValueError, IndexError):
                    # Couldn't parse line, add as generic error
                    errors.append(
                        ValidationError(
                            line=0,
                            column=0,
                            error_type="pyflakes_error",
                            message=line,
                        )
                    )

    if errors:
        logger.warning(f"pyflakes check found {len(errors)} issue(s)")
        return ValidationResult(
            is_valid=False,
            stage_passed="ast",
            errors=errors,
        )

    logger.debug("pyflakes check passed")
    return ValidationResult(is_valid=True, stage_passed="pyflakes")


def _extract_function_names(code: str) -> list[str]:
    """Extract function names from code using AST.

    Args:
        code: Python source code.

    Returns:
        List of function names found in the code.
    """
    try:
        tree = ast.parse(code)
        names = []
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                names.append(node.name)
        return names
    except SyntaxError:
        return ["<unparseable>"]


def validate_generated_code(
    code: str,
    known_names: set[str] | None = None,
) -> ValidationResult:
    """Validate generated Python code through all stages.

    Runs three validation stages:
    1. Syntax check with compile()
    2. AST analysis for undefined names
    3. pyflakes static analysis

    Validation stops at the first stage that fails.

    Args:
        code: Python source code to validate.
        known_names: Optional set of names available in execution environment.
                    If None, only checks against Python builtins.

    Returns:
        ValidationResult indicating success or failure with error details.
    """
    if known_names is None:
        known_names = set()

    # Extract and log function names for debugging
    function_names = _extract_function_names(code)
    code_lines = len(code.splitlines())

    if function_names:
        logger.info(f"Validating code: functions={function_names}, lines={code_lines}")
    else:
        logger.info(f"Validating code: <no functions found>, lines={code_lines}")

    logger.debug(f"Code preview (first 200 chars): {code[:200]}...")

    func_desc = f"functions={function_names}" if function_names else "script"

    # Stage 1: Compile check
    logger.info(f"[Stage 1/3] Compile check for {func_desc}...")
    result = compile_check(code)
    if not result.is_valid:
        logger.error(
            f"Validation FAILED at compile stage for {func_desc}: {len(result.errors)} error(s)"
        )
        for err in result.errors[:3]:
            logger.error(f"  Line {err.line}: {err.message}")
        return result
    logger.info(f"[Stage 1/3] Compile check PASSED for {func_desc}")

    # Stage 2: AST check for undefined names
    logger.info(f"[Stage 2/3] AST check for {func_desc}...")
    result = ast_check_undefined(code, known_names)
    if not result.is_valid:
        logger.error(
            f"Validation FAILED at AST stage for {func_desc}: {len(result.errors)} error(s)"
        )
        for err in result.errors[:3]:
            logger.error(f"  Line {err.line}: {err.message}")
        return result
    logger.info(f"[Stage 2/3] AST check PASSED for {func_desc}")

    # Stage 3: pyflakes check (pass known_names to filter false positives)
    logger.info(f"[Stage 3/3] Pyflakes check for {func_desc}...")
    result = pyflakes_check(code, known_names)
    if not result.is_valid:
        logger.error(
            f"Validation FAILED at pyflakes stage for {func_desc}: {len(result.errors)} error(s)"
        )
        for err in result.errors[:3]:
            logger.error(f"  Line {err.line}: {err.message}")
        return result
    logger.info(f"[Stage 3/3] Pyflakes check PASSED for {func_desc}")

    logger.info(f"✓ Code validation PASSED all stages for {func_desc}")
    return ValidationResult(is_valid=True, stage_passed="all")
