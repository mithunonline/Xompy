"""
test_typechecker.py — Tests for the Xompy type checker

TEACHING NOTE: Testing the type checker
  We test both that valid programs pass without error,
  and that invalid programs raise XompyTypeError with a clear message.

  The pattern:
    with pytest.raises(XompyTypeError):
        TypeChecker().check(parse("..."))

  This ensures errors are caught at COMPILE TIME (not runtime).
"""

import pytest
from xompy.parser import parse
from xompy.type_checker import TypeChecker, XompyTypeError


def check(src: str):
    """Helper: parse and type-check a source string."""
    return TypeChecker().check(parse(src))


class TestValidPrograms:
    """These should pass type checking without errors."""

    def test_simple_let(self):
        check("let x: int = 42\n")

    def test_type_inference(self):
        check("let x = 3.14\n")

    def test_float_arithmetic(self):
        check("let x: float = 1.0 + 2.5\n")

    def test_function_definition(self):
        check("fn add(a: int, b: int) -> int:\n    return a + b\n")

    def test_function_call(self):
        check("print(42)\n")


class TestTypeErrors:
    """These should raise XompyTypeError at compile time."""

    def test_type_mismatch_let(self):
        # Assigning string to int variable
        with pytest.raises(XompyTypeError, match="mismatch"):
            check('let x: int = "hello"\n')

    def test_undefined_variable(self):
        # Using a variable that was never declared
        with pytest.raises(XompyTypeError, match="Undefined variable"):
            check("let y: int = z + 1\n")

    def test_undefined_function(self):
        with pytest.raises(XompyTypeError, match="undefined function"):
            check("unknown_fn()\n")

    def test_return_type_mismatch(self):
        src = "fn get_int() -> int:\n    return 3.14\n"
        with pytest.raises(XompyTypeError, match="mismatch"):
            check(src)
