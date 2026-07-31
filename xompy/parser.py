"""
parser.py — Lexer + Parser for Xompy
=====================================

TEACHING NOTE: What is a Lexer?
  A Lexer (also called a Tokenizer) reads raw source code text and breaks
  it into TOKENS — the meaningful "words" of the language.

  Example:
    Source:  let x: int = 42
    Tokens:  [LET] [NAME:"x"] [COLON] [INT_TYPE] [EQUALS] [INT:42]

  We don't write our own lexer from scratch — we use the `lark` library
  which reads our grammar file and builds the lexer + parser automatically.

TEACHING NOTE: What is a Parser?
  The parser takes the stream of tokens and checks if they match the grammar rules.
  If they do, it builds a PARSE TREE (also called a Concrete Syntax Tree).

  'lark' gives us a Transformer class — we use it to convert lark's
  generic tree into our clean, typed AST node objects (from ast_nodes.py).

TEACHING NOTE: Lark's Transformer
  Each method in XompyTransformer corresponds to a grammar rule name.
  When the parser sees that rule match, it calls our method and we
  return the appropriate AST node.

  Example grammar rule:     int_lit : INT
  Transformer method:       def int_lit(self, items): return IntLit(int(items[0]))
"""

from pathlib import Path
from lark import Lark, Transformer, v_args, Token
from xompy.ast_nodes import *


# ─────────────────────────────────────────────────────────────
# 1. Load the grammar file
# ─────────────────────────────────────────────────────────────

GRAMMAR_PATH = Path(__file__).parent.parent / "grammar" / "xompy.lark"


def make_parser() -> Lark:
    """
    Create and return a Lark parser using our grammar file.

    TEACHING NOTE: Lark parser options:
      - parser="lalr"   → Fast, works for most grammars (LR parsing)
      - parser="earley" → Slower but handles ambiguous grammars
      We use LALR for speed. It's what most real compilers use.

      - propagate_positions=True → each AST node knows its line/col in source
        This is important for showing good error messages like:
        "Error on line 5, column 10: undefined variable 'x'"
    """
    grammar_text = GRAMMAR_PATH.read_text()
    return Lark(
        grammar_text,
        parser="lalr",
        propagate_positions=True,
        # python indentation mode handles INDENT/DEDENT tokens like Python does
        maybe_placeholder=False,
    )


# ─────────────────────────────────────────────────────────────
# 2. Transformer — converts lark's parse tree → our AST nodes
# ─────────────────────────────────────────────────────────────

@v_args(inline=True)   # passes children as positional args instead of a list
class XompyTransformer(Transformer):
    """
    Transforms the raw parse tree from lark into our clean AST nodes.

    TEACHING NOTE: @v_args(inline=True)
      Without this, every method receives `items` as a list.
      With it,  lark unpacks the list into positional arguments for us.
      This makes the methods cleaner to write.
    """

    # ── Type nodes ────────────────────────────────────────────
    def type_int(self):       return TypeInt()
    def type_float(self):     return TypeFloat()
    def type_str(self):       return TypeStr()
    def type_bool(self):      return TypeBool()
    def type_void(self):      return TypeVoid()
    def type_optional(self, inner): return TypeOptional(inner)

    # ── Literal expressions ───────────────────────────────────
    def int_lit(self, tok):
        # tok is a lark Token object; str(tok) gives the matched text
        return IntLit(int(str(tok)))

    def float_lit(self, tok):
        return FloatLit(float(str(tok)))

    def str_lit(self, tok):
        # Strip surrounding quotes: "hello" → hello
        raw = str(tok)
        return StrLit(raw[1:-1])

    def bool_true(self):  return BoolLit(True)
    def bool_false(self): return BoolLit(False)
    def none_lit(self):   return NoneLit()

    def var(self, name_tok):
        return Var(str(name_tok))

    # ── Binary operations ─────────────────────────────────────
    def binop(self, left, op, right):
        """
        TEACHING NOTE: binop matches: add_expr (add_op mul_expr)*
          'op' here is itself a tree node (comp_op / add_op / mul_op).
          We extract the operator string from its first child token.
        """
        op_str = str(op.children[0])
        return BinOp(op_str, left, right)

    def compare(self, left, op, right):
        op_str = str(op.children[0])
        return BinOp(op_str, left, right)

    def or_op(self, left, right):  return BinOp("or",  left, right)
    def and_op(self, left, right): return BinOp("and", left, right)
    def not_op(self, operand):     return NotOp(operand)
    def neg(self, operand):        return UnaryNeg(operand)

    # ── Function call ─────────────────────────────────────────
    def call_expr(self, callee, *maybe_args):
        """
        call_expr : primary "(" args? ")"
        'maybe_args' is either empty or an 'args' Tree node.
        """
        args_list = []
        if maybe_args:
            # args node contains the actual argument expressions
            args_list = list(maybe_args[0].children)
        return CallExpr(callee, args_list)

    # ── Statements ────────────────────────────────────────────
    def let_stmt(self, name_tok, *rest):
        """
        let_stmt: "let" NAME (":" type)? "=" expr NEWLINE
        'rest' can be: [type, expr, NEWLINE] or [expr, NEWLINE]
        We detect if a type annotation was given by checking types.
        """
        name = str(name_tok)
        # Filter out NEWLINE tokens
        parts = [r for r in rest if not isinstance(r, Token) or r.type != "NEWLINE"]
        if len(parts) == 2:
            # type annotation + value
            type_annotation, value = parts
        else:
            # no type annotation, just value
            type_annotation, value = None, parts[0]
        return LetStmt(name, type_annotation, value)

    def const_stmt(self, name_tok, *rest):
        name = str(name_tok)
        parts = [r for r in rest if not isinstance(r, Token) or r.type != "NEWLINE"]
        if len(parts) == 2:
            type_annotation, value = parts
        else:
            type_annotation, value = None, parts[0]
        return ConstStmt(name, type_annotation, value)

    def return_stmt(self, *rest):
        parts = [r for r in rest if not isinstance(r, Token) or r.type != "NEWLINE"]
        value = parts[0] if parts else None
        return ReturnStmt(value)

    def expr_stmt(self, expr, *_):
        return ExprStmt(expr)

    def if_stmt(self, condition, then_block, *maybe_else):
        then_body = _block_stmts(then_block)
        else_body = _block_stmts(maybe_else[0]) if maybe_else else None
        return IfStmt(condition, then_body, else_body)

    def for_stmt(self, var_tok, iter_expr, body_block):
        return ForStmt(str(var_tok), iter_expr, _block_stmts(body_block))

    def while_stmt(self, condition, body_block):
        return WhileStmt(condition, _block_stmts(body_block))

    def fn_def(self, name_tok, *rest):
        """
        fn_def: "fn" NAME "(" params? ")" ("->" type)? ":" block
        We parse out params, optional return type, and body block.
        """
        name = str(name_tok)
        # Identify the block (last Tree with data=="block") and collect the rest
        block_node = None
        return_type = None
        params = []

        for item in rest:
            from lark import Tree
            if isinstance(item, Tree):
                if item.data == "block":
                    block_node = item
                elif item.data == "params":
                    params = _extract_params(item)
                else:
                    # it's a type node (return type)
                    return_type = item
            elif isinstance(item, Node):
                return_type = item

        body = _block_stmts(block_node) if block_node else []
        return FnDef(name, params, return_type, body)

    # ── Program root ──────────────────────────────────────────
    def program(self, *stmts):
        # Filter out any stray NEWLINE tokens at top level
        real_stmts = [s for s in stmts if isinstance(s, Node)]
        return Program(real_stmts)


# ─────────────────────────────────────────────────────────────
# 3. Helper functions
# ─────────────────────────────────────────────────────────────

def _block_stmts(block_tree) -> list:
    """Extract statement nodes from a block tree, ignoring INDENT/DEDENT tokens."""
    from lark import Tree
    if block_tree is None:
        return []
    stmts = []
    for child in block_tree.children:
        if isinstance(child, Token):
            continue   # skip INDENT, DEDENT, NEWLINE tokens
        stmts.append(child)
    return stmts


def _extract_params(params_tree) -> list:
    """
    Convert params tree into list of (name, type_node) tuples.
    Grammar: params : param ("," param)*
             param  : NAME ":" type
    """
    params = []
    from lark import Tree
    for child in params_tree.children:
        if isinstance(child, Tree) and child.data == "param":
            name_tok = child.children[0]
            type_node = child.children[1]
            params.append((str(name_tok), type_node))
    return params


# ─────────────────────────────────────────────────────────────
# 4. Public API — the only function the rest of the compiler uses
# ─────────────────────────────────────────────────────────────

_parser = None  # cached parser instance

def parse(source_code: str) -> Program:
    """
    Parse Xompy source code string and return a Program AST node.

    Usage:
        from xompy.parser import parse
        ast = parse('let x: int = 5\\nprint(x)\\n')

    TEACHING NOTE: We cache the parser because building it from grammar
      takes a few milliseconds. Caching makes compiling multiple files faster.
    """
    global _parser
    if _parser is None:
        _parser = make_parser()

    tree = _parser.parse(source_code)
    return XompyTransformer().transform(tree)
