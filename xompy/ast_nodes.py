"""
ast_nodes.py — Abstract Syntax Tree Node Definitions
=====================================================

TEACHING NOTE: What is an AST?
  After the parser reads your code, it builds a TREE structure in memory.
  This tree perfectly represents the structure of your program.

  Example: the expression   2 + 3 * 4
  looks like this as a tree:

        BinOp(+)
        /       \\
    IntLit(2)  BinOp(*)
               /      \\
          IntLit(3)  IntLit(4)

  The tree makes it easy to:
  - Walk through and check types (type checker)
  - Generate LLVM instructions for each node (code generator)

  We use Python @dataclass to define each node type cleanly.
  Each node stores exactly the info it needs.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional, List, Any


# ─────────────────────────────────────────────────────────────
# BASE NODE
# ─────────────────────────────────────────────────────────────

class Node:
    """
    Base class for every AST node.
    All nodes inherit from this so we can write generic visitors.

    TEACHING NOTE — Visitor Pattern:
      Instead of putting logic in each node (messy), we use a
      'Visitor' — a separate object that 'visits' each node type.
      The type checker is a visitor. The code generator is a visitor.
      This keeps the AST clean and logic separate.
    """
    pass


# ─────────────────────────────────────────────────────────────
# TYPE NODES
# ─────────────────────────────────────────────────────────────

@dataclass
class TypeInt(Node):
    """Represents the type 'int'"""
    pass

@dataclass
class TypeFloat(Node):
    """Represents the type 'float'"""
    pass

@dataclass
class TypeStr(Node):
    """Represents the type 'str'"""
    pass

@dataclass
class TypeBool(Node):
    """Represents the type 'bool'"""
    pass

@dataclass
class TypeVoid(Node):
    """Represents the type 'void' (functions that return nothing)"""
    pass

@dataclass
class TypeOptional(Node):
    """
    Represents Optional[T] — a value that might be None.

    TEACHING NOTE: Null safety
      Python lets you call methods on None and crashes at runtime.
      In Xompy, if a value can be None, you MUST declare it Optional[T].
      The type checker then forces you to handle the None case.
    """
    inner: Node  # The wrapped type, e.g. int inside Optional[int]


# ─────────────────────────────────────────────────────────────
# EXPRESSION NODES (produce a value)
# ─────────────────────────────────────────────────────────────

@dataclass
class IntLit(Node):
    """
    An integer literal like 42 or 0.

    TEACHING NOTE: 'Literal' means a raw value written directly in code.
    """
    value: int

@dataclass
class FloatLit(Node):
    """A floating-point literal like 3.14"""
    value: float

@dataclass
class StrLit(Node):
    """A string literal like \"hello\" """
    value: str

@dataclass
class BoolLit(Node):
    """A boolean literal: true or false"""
    value: bool

@dataclass
class NoneLit(Node):
    """The None literal — represents absence of value"""
    pass

@dataclass
class Var(Node):
    """
    A variable reference, e.g. `x` or `score`.

    TEACHING NOTE:
      When the type checker sees a Var node, it looks up the name
      in the symbol table to find its declared type.
    """
    name: str
    # Filled in by the type checker:
    inferred_type: Optional[Node] = field(default=None, repr=False)

@dataclass
class BinOp(Node):
    """
    A binary operation: left OP right
    e.g. x + 5, a * b, score >= 100

    TEACHING NOTE:
      'op' is a string like '+', '-', '*', '/', '==', '<', etc.
      The LLVM codegen will map each op to an LLVM instruction:
        '+' → builder.add(...)
        '-' → builder.sub(...)
        '*' → builder.mul(...)
    """
    op: str
    left: Node
    right: Node

@dataclass
class UnaryNeg(Node):
    """Unary negation: -x"""
    operand: Node

@dataclass
class NotOp(Node):
    """Logical not: not expr"""
    operand: Node

@dataclass
class CallExpr(Node):
    """
    A function call: fn_name(arg1, arg2)

    TEACHING NOTE:
      'callee' is the thing being called — usually a Var node (function name).
      'args' is the list of argument expressions.
    """
    callee: Node
    args: List[Node]


# ─────────────────────────────────────────────────────────────
# STATEMENT NODES (do something, don't return a value)
# ─────────────────────────────────────────────────────────────

@dataclass
class LetStmt(Node):
    """
    Variable declaration: let x: int = 5

    TEACHING NOTE:
      'type_annotation' is optional — if the user writes `let x = 5`,
      the type checker infers `int` from the value `5`.
      This is called TYPE INFERENCE.
    """
    name: str
    type_annotation: Optional[Node]   # declared type (may be None)
    value: Node                        # the expression on the right side

@dataclass
class ConstStmt(Node):
    """
    Constant declaration: const PI: float = 3.14
    Constants cannot be reassigned after declaration.
    """
    name: str
    type_annotation: Optional[Node]
    value: Node

@dataclass
class FnDef(Node):
    """
    Function definition:
      fn add(a: int, b: int) -> int:
          return a + b

    TEACHING NOTE:
      'params' is a list of (name, type) pairs.
      'return_type' is the declared return type.
      'body' is a list of statements forming the function body.
    """
    name: str
    params: List[tuple]               # list of (param_name, type_node)
    return_type: Optional[Node]       # None means void
    body: List[Node]                  # list of statements

@dataclass
class ReturnStmt(Node):
    """Return statement: return expr"""
    value: Optional[Node]             # None for bare 'return'

@dataclass
class IfStmt(Node):
    """
    If/else statement:
      if condition:
          ...
      else:
          ...

    'else_body' is None if there's no else clause.
    """
    condition: Node
    then_body: List[Node]
    else_body: Optional[List[Node]]

@dataclass
class ForStmt(Node):
    """
    For loop: for i in range(10):

    TEACHING NOTE:
      In Phase 1 we support `range(n)` style loops.
      'iter_expr' is the expression after 'in' (e.g. the range call).
    """
    var_name: str
    iter_expr: Node
    body: List[Node]

@dataclass
class WhileStmt(Node):
    """While loop: while condition: ..."""
    condition: Node
    body: List[Node]

@dataclass
class ExprStmt(Node):
    """
    A statement that is just an expression, e.g. print("hello").
    The return value (if any) is discarded.
    """
    expr: Node

@dataclass
class Program(Node):
    """
    The root node of every program — holds all top-level statements.
    This is what the parser returns.
    """
    stmts: List[Node]
