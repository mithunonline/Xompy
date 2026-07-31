"""
type_checker.py — Semantic Analysis & Type Checker
====================================================

TEACHING NOTE: What is Semantic Analysis?
  After parsing, the code is structurally valid — but might still be
  logically wrong. The type checker catches these errors:

    let x: int = "hello"    ← ERROR: assigning string to int
    let y: int = z + 1      ← ERROR: 'z' not defined
    fn add(a: int) -> int:
        return 3.14         ← ERROR: returning float from int function

  The type checker WALKS the AST tree, visiting each node and:
    1. Building a 'symbol table' (a dict of name → type)
    2. Checking that every operation makes sense type-wise
    3. Annotating each node with its resolved type
    4. Reporting clean error messages for any violations

TEACHING NOTE: Symbol Table
  A symbol table is just a dictionary: { "x": TypeInt(), "score": TypeFloat() }
  We have a STACK of symbol tables (one per scope) — when you enter a function,
  a new scope is pushed, and when you leave, it's popped.
"""

from __future__ import annotations
from typing import Optional
from xompy.ast_nodes import *


# ─────────────────────────────────────────────────────────────
# Custom error type for Xompy compile-time errors
# ─────────────────────────────────────────────────────────────

class XompyTypeError(Exception):
    """Raised when a type error is found at compile time."""
    pass


# ─────────────────────────────────────────────────────────────
# Scope / Symbol Table
# ─────────────────────────────────────────────────────────────

class Scope:
    """
    A single scope level (function body, top-level, etc.).

    TEACHING NOTE: Scoping rules
      Variables declared inside a function are NOT visible outside it.
      This maps to nested Scope objects:
        global scope → { "print": ..., "range": ... }
          └─ function scope → { "x": TypeInt(), "result": TypeFloat() }
    """
    def __init__(self, parent: Optional[Scope] = None):
        self.symbols: dict[str, Node] = {}
        self.parent = parent

    def define(self, name: str, typ: Node):
        """Declare a new variable in the current scope."""
        self.symbols[name] = typ

    def lookup(self, name: str) -> Optional[Node]:
        """
        Look up a variable type by name.
        Searches current scope, then walks up parent scopes.
        """
        if name in self.symbols:
            return self.symbols[name]
        if self.parent:
            return self.parent.lookup(name)
        return None


# ─────────────────────────────────────────────────────────────
# Built-in types registry
# ─────────────────────────────────────────────────────────────

BUILTINS: dict[str, Node] = {
    # print(x) accepts anything, returns void
    "print": TypeVoid(),
    # range(n) is handled specially in for-loop codegen
    "range": TypeInt(),
}


# ─────────────────────────────────────────────────────────────
# Type Checker (AST Visitor)
# ─────────────────────────────────────────────────────────────

class TypeChecker:
    """
    Walks the AST, checks types, annotates nodes, and reports errors.

    TEACHING NOTE: Visitor Pattern in action
      Each 'check_*' method handles one kind of AST node.
      'check_expr' dispatches to the right method based on node type.
      This is the Visitor pattern — logic lives here, not in the nodes.
    """

    def __init__(self):
        # Start with a global scope pre-loaded with builtins
        self.scope = Scope()
        for name, typ in BUILTINS.items():
            self.scope.define(name, typ)
        # Track current function's return type (for validating return stmts)
        self._current_fn_return_type: Optional[Node] = None

    # ── Entry point ───────────────────────────────────────────
    def check(self, program: Program) -> Program:
        """Check an entire program. Returns the (annotated) program."""
        for stmt in program.stmts:
            self.check_stmt(stmt)
        return program

    # ── Statement dispatcher ──────────────────────────────────
    def check_stmt(self, node: Node):
        if isinstance(node, LetStmt):        self._check_let(node)
        elif isinstance(node, ConstStmt):    self._check_const(node)
        elif isinstance(node, FnDef):        self._check_fn_def(node)
        elif isinstance(node, ReturnStmt):   self._check_return(node)
        elif isinstance(node, IfStmt):       self._check_if(node)
        elif isinstance(node, ForStmt):      self._check_for(node)
        elif isinstance(node, WhileStmt):    self._check_while(node)
        elif isinstance(node, ExprStmt):     self.check_expr(node.expr)
        else:
            raise XompyTypeError(f"Unknown statement node: {type(node)}")

    # ── Expression type-resolver ──────────────────────────────
    def check_expr(self, node: Node) -> Node:
        """
        Resolve and return the TYPE of an expression node.
        Also annotates Var nodes with their resolved type.

        TEACHING NOTE: Every expression has a type.
          42         → TypeInt()
          3.14       → TypeFloat()
          "hello"    → TypeStr()
          x + y      → depends on types of x and y
          add(1, 2)  → return type of fn 'add'
        """
        if isinstance(node, IntLit):   return TypeInt()
        if isinstance(node, FloatLit): return TypeFloat()
        if isinstance(node, StrLit):   return TypeStr()
        if isinstance(node, BoolLit):  return TypeBool()
        if isinstance(node, NoneLit):  return TypeOptional(TypeVoid())

        if isinstance(node, Var):
            typ = self.scope.lookup(node.name)
            if typ is None:
                raise XompyTypeError(f"Undefined variable: '{node.name}'")
            node.inferred_type = typ
            return typ

        if isinstance(node, BinOp):
            return self._check_binop(node)

        if isinstance(node, UnaryNeg):
            t = self.check_expr(node.operand)
            if not isinstance(t, (TypeInt, TypeFloat)):
                raise XompyTypeError("Unary '-' requires int or float operand")
            return t

        if isinstance(node, NotOp):
            self.check_expr(node.operand)
            return TypeBool()

        if isinstance(node, CallExpr):
            return self._check_call(node)

        raise XompyTypeError(f"Unknown expression node: {type(node)}")

    # ── Individual statement checkers ─────────────────────────

    def _check_let(self, node: LetStmt):
        value_type = self.check_expr(node.value)
        if node.type_annotation is not None:
            _assert_types_match(node.type_annotation, value_type,
                                 f"let '{node.name}'")
            declared = node.type_annotation
        else:
            # TYPE INFERENCE: no annotation → infer from value
            declared = value_type
        self.scope.define(node.name, declared)

    def _check_const(self, node: ConstStmt):
        value_type = self.check_expr(node.value)
        if node.type_annotation is not None:
            _assert_types_match(node.type_annotation, value_type,
                                 f"const '{node.name}'")
            declared = node.type_annotation
        else:
            declared = value_type
        self.scope.define(node.name, declared)

    def _check_fn_def(self, node: FnDef):
        # Register the function in current scope (so it can be called recursively)
        self.scope.define(node.name, node.return_type or TypeVoid())

        # Push a new scope for the function body
        outer_scope = self.scope
        self.scope = Scope(parent=outer_scope)
        outer_fn_return = self._current_fn_return_type

        # Register parameters as local variables
        for param_name, param_type in node.params:
            self.scope.define(param_name, param_type)

        self._current_fn_return_type = node.return_type or TypeVoid()

        for stmt in node.body:
            self.check_stmt(stmt)

        # Pop scope
        self.scope = outer_scope
        self._current_fn_return_type = outer_fn_return

    def _check_return(self, node: ReturnStmt):
        if node.value is not None:
            ret_type = self.check_expr(node.value)
            if self._current_fn_return_type:
                _assert_types_match(self._current_fn_return_type, ret_type, "return")
        # bare 'return' is valid in void functions

    def _check_if(self, node: IfStmt):
        self.check_expr(node.condition)  # condition can be any truthy type
        for stmt in node.then_body:
            self.check_stmt(stmt)
        if node.else_body:
            for stmt in node.else_body:
                self.check_stmt(stmt)

    def _check_for(self, node: ForStmt):
        self.check_expr(node.iter_expr)
        outer = self.scope
        self.scope = Scope(parent=outer)
        self.scope.define(node.var_name, TypeInt())  # range() yields ints
        for stmt in node.body:
            self.check_stmt(stmt)
        self.scope = outer

    def _check_while(self, node: WhileStmt):
        self.check_expr(node.condition)
        outer = self.scope
        self.scope = Scope(parent=outer)
        for stmt in node.body:
            self.check_stmt(stmt)
        self.scope = outer

    def _check_binop(self, node: BinOp) -> Node:
        left_t  = self.check_expr(node.left)
        right_t = self.check_expr(node.right)
        op = node.op

        # Comparison operators always return bool
        if op in ("==", "!=", "<", "<=", ">", ">="):
            return TypeBool()

        # Logical operators return bool
        if op in ("and", "or"):
            return TypeBool()

        # Arithmetic operators: int op int → int, float anywhere → float
        if isinstance(left_t, TypeFloat) or isinstance(right_t, TypeFloat):
            return TypeFloat()
        if isinstance(left_t, TypeInt) and isinstance(right_t, TypeInt):
            return TypeInt()

        raise XompyTypeError(
            f"Unsupported operand types for '{op}': "
            f"{_type_name(left_t)} and {_type_name(right_t)}"
        )

    def _check_call(self, node: CallExpr) -> Node:
        if isinstance(node.callee, Var):
            fn_type = self.scope.lookup(node.callee.name)
            if fn_type is None:
                raise XompyTypeError(
                    f"Call to undefined function: '{node.callee.name}'"
                )
            # check all argument expressions
            for arg in node.args:
                self.check_expr(arg)
            return fn_type  # return type is the registered type of the function
        # For advanced callee expressions, just return void for now
        return TypeVoid()


# ─────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────

def _type_name(t: Node) -> str:
    """Human-readable type name for error messages."""
    mapping = {
        TypeInt: "int", TypeFloat: "float", TypeStr: "str",
        TypeBool: "bool", TypeVoid: "void",
    }
    return mapping.get(type(t), str(type(t).__name__))


def _assert_types_match(declared: Node, actual: Node, context: str):
    """
    Raise XompyTypeError if declared and actual types don't match.
    We compare by type class — TypeInt() == TypeInt() as classes.
    """
    if type(declared) != type(actual):
        raise XompyTypeError(
            f"Type mismatch in {context}: "
            f"declared '{_type_name(declared)}' but got '{_type_name(actual)}'"
        )
