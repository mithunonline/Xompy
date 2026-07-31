"""
test_parser.py — Tests for the Xompy parser

TEACHING NOTE: What are unit tests?
  Unit tests verify that a small, isolated piece of code works correctly.
  pytest is Python's most popular testing framework.
  Run tests with:  pytest tests/ -v

  Good tests check both:
    - Happy path: valid input produces expected output
    - Error path: invalid input raises the right error
"""

import pytest
from xompy.parser import parse
from xompy.ast_nodes import *


class TestLiterals:
    """Test that literal values parse into correct AST nodes."""

    def test_int_literal(self):
        # TEACHING: parse() gives us a Program; its first stmt
        # is an ExprStmt wrapping the expression.
        prog = parse("42\n")
        assert isinstance(prog.stmts[0], ExprStmt)
        assert isinstance(prog.stmts[0].expr, IntLit)
        assert prog.stmts[0].expr.value == 42

    def test_float_literal(self):
        prog = parse("3.14\n")
        lit = prog.stmts[0].expr
        assert isinstance(lit, FloatLit)
        assert abs(lit.value - 3.14) < 1e-9

    def test_string_literal(self):
        prog = parse('"hello"\n')
        lit = prog.stmts[0].expr
        assert isinstance(lit, StrLit)
        assert lit.value == "hello"

    def test_bool_true(self):
        prog = parse("true\n")
        assert isinstance(prog.stmts[0].expr, BoolLit)
        assert prog.stmts[0].expr.value is True

    def test_bool_false(self):
        prog = parse("false\n")
        assert prog.stmts[0].expr.value is False


class TestLetStatements:
    """Test variable declaration parsing."""

    def test_let_with_type(self):
        prog = parse("let x: int = 5\n")
        stmt = prog.stmts[0]
        assert isinstance(stmt, LetStmt)
        assert stmt.name == "x"
        assert isinstance(stmt.type_annotation, TypeInt)
        assert isinstance(stmt.value, IntLit)
        assert stmt.value.value == 5

    def test_let_without_type(self):
        # Type inference — no annotation
        prog = parse("let y = 3.14\n")
        stmt = prog.stmts[0]
        assert isinstance(stmt, LetStmt)
        assert stmt.type_annotation is None
        assert isinstance(stmt.value, FloatLit)

    def test_const(self):
        prog = parse("const PI: float = 3.14\n")
        stmt = prog.stmts[0]
        assert isinstance(stmt, ConstStmt)
        assert stmt.name == "PI"


class TestExpressions:
    """Test expression parsing and operator precedence."""

    def test_addition(self):
        prog = parse("1 + 2\n")
        expr = prog.stmts[0].expr
        assert isinstance(expr, BinOp)
        assert expr.op == "+"

    def test_operator_precedence(self):
        # 2 + 3 * 4 should parse as 2 + (3 * 4), not (2 + 3) * 4
        prog = parse("2 + 3 * 4\n")
        expr = prog.stmts[0].expr
        # Top-level should be + (lower precedence)
        assert isinstance(expr, BinOp)
        assert expr.op == "+"
        # Right side should be the * (higher precedence)
        assert isinstance(expr.right, BinOp)
        assert expr.right.op == "*"

    def test_comparison(self):
        prog = parse("x >= 10\n")
        expr = prog.stmts[0].expr
        assert isinstance(expr, BinOp)
        assert expr.op == ">="


class TestFunctions:
    """Test function definition parsing."""

    def test_simple_fn(self):
        src = "fn greet() -> void:\n    print(\"hi\")\n"
        prog = parse(src)
        fn = prog.stmts[0]
        assert isinstance(fn, FnDef)
        assert fn.name == "greet"
        assert isinstance(fn.return_type, TypeVoid)
        assert len(fn.params) == 0

    def test_fn_with_params(self):
        src = "fn add(a: int, b: int) -> int:\n    return a + b\n"
        prog = parse(src)
        fn = prog.stmts[0]
        assert fn.name == "add"
        assert len(fn.params) == 2
        assert fn.params[0][0] == "a"
        assert isinstance(fn.params[0][1], TypeInt)


class TestControlFlow:
    """Test if/for/while statement parsing."""

    def test_if_statement(self):
        src = "if x > 0:\n    print(x)\n"
        prog = parse(src)
        stmt = prog.stmts[0]
        assert isinstance(stmt, IfStmt)
        assert isinstance(stmt.condition, BinOp)

    def test_if_else(self):
        src = "if x > 0:\n    print(x)\nelse:\n    print(0)\n"
        prog = parse(src)
        stmt = prog.stmts[0]
        assert stmt.else_body is not None

    def test_for_loop(self):
        src = "for i in range(10):\n    print(i)\n"
        prog = parse(src)
        stmt = prog.stmts[0]
        assert isinstance(stmt, ForStmt)
        assert stmt.var_name == "i"
