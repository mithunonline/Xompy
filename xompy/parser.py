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

    TEACHING NOTE: IndentedCode plugin
      Lark has a built-in plugin that handles Python-style INDENT/DEDENT tokens.
      It scans for changes in indentation and inserts virtual INDENT/DEDENT tokens,
      just like Python's own tokenizer does. This is how we support indented blocks.
    """
    from lark.indenter import PythonIndenter
    grammar_text = GRAMMAR_PATH.read_text()
    return Lark(
        grammar_text,
        parser="lalr",
        propagate_positions=True,
        postlex=PythonIndenter(),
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
          In our updated grammar, comp_op/add_op/mul_op are inline regex
          terminals, so 'op' arrives as a lark Tree whose first child is a Token.
          We extract the operator string from that Token.
        """
        # op is a Tree node (add_op / mul_op) — get its first child token
        from lark import Tree
        if isinstance(op, Tree):
            op_str = str(op.children[0])
        else:
            op_str = str(op)
        return BinOp(op_str, left, right)

    def compare(self, left, op, right):
        from lark import Tree
        if isinstance(op, Tree):
            op_str = str(op.children[0])
        else:
            op_str = str(op)
        return BinOp(op_str, left, right)

    def or_op(self, left, right):  return BinOp("or",  left, right)
    def and_op(self, left, right): return BinOp("and", left, right)
    def not_op(self, operand):     return NotOp(operand)
    def neg(self, operand):        return UnaryNeg(operand)

    # ── Function call ─────────────────────────────────────────
    @v_args(inline=False)   # we want all args as a list here
    def arglist(self, items):
        """arglist : expr ("," expr)*  → returns a Python list of expressions."""
        return items   # items is already a list from lark

    def call_expr(self, callee, *maybe_args):
        """
        call_expr : primary LPAR arglist? RPAR
        With @v_args(inline=True) and named LPAR/RPAR terminals,
        maybe_args may contain Token('LPAR'), the arglist (a list), and Token('RPAR').
        We filter out Tokens to find only the args list.
        """
        from lark import Token as LarkToken
        # Filter out Token objects (LPAR, RPAR) — keep only actual arg lists
        semantic = [a for a in maybe_args if not isinstance(a, LarkToken)]
        if semantic:
            args_list = semantic[0]
            if not isinstance(args_list, list):
                args_list = [args_list]
        else:
            args_list = []
        return CallExpr(callee, args_list)

    # suite: body of fn/if/for/while — returns a LIST of statement nodes
    def suite(self, *items):
        return [item for item in items if isinstance(item, Node)]

    # simple_stmt wraps a small_stmt — just pass the child through
    def simple_stmt(self, stmt):
        return stmt

    # ── Statements ────────────────────────────────────────────
    def let_stmt(self, name_tok, *rest):
        """
        let_stmt: "let" NAME (":" type)? "=" expr _NEWLINE
        The grammar uses _NEWLINE (underscore prefix = automatically discarded
        by lark), so 'rest' only contains actual semantic items:
          [type, expr] if type annotation given, or [expr] if not.
        """
        name = str(name_tok)
        # rest items are only Node objects (NEWLINE already stripped by grammar)
        parts = [r for r in rest if isinstance(r, Node)]
        if len(parts) == 2:
            type_annotation, value = parts
        else:
            type_annotation, value = None, parts[0]
        return LetStmt(name, type_annotation, value)

    def const_stmt(self, name_tok, *rest):
        name = str(name_tok)
        parts = [r for r in rest if isinstance(r, Node)]
        if len(parts) == 2:
            type_annotation, value = parts
        else:
            type_annotation, value = None, parts[0]
        return ConstStmt(name, type_annotation, value)

    def return_stmt(self, *rest):
        # rest is either [expr] or empty
        parts = [r for r in rest if isinstance(r, Node)]
        value = parts[0] if parts else None
        return ReturnStmt(value)

    def expr_stmt(self, expr, *_):
        return ExprStmt(expr)

    def if_stmt(self, condition, then_suite, *maybe_else):
        then_body = then_suite if isinstance(then_suite, list) else [then_suite]
        else_body = (maybe_else[0] if isinstance(maybe_else[0], list) else [maybe_else[0]]) if maybe_else else None
        return IfStmt(condition, then_body, else_body)

    def for_stmt(self, var_tok, iter_expr, body_suite):
        body = body_suite if isinstance(body_suite, list) else [body_suite]
        return ForStmt(str(var_tok), iter_expr, body)

    def while_stmt(self, condition, body_suite):
        body = body_suite if isinstance(body_suite, list) else [body_suite]
        return WhileStmt(condition, body)

    def fn_def(self, name_tok, *rest):
        """
        fn_def: "fn" NAME "(" params? ")" ("->" type)? ":" suite
        rest can contain: params (Tree), return_type (Node), suite (list), in any order.
        """
        name = str(name_tok)
        from lark import Tree as LarkTree
        body        = []
        return_type = None
        params      = []

        for item in rest:
            if isinstance(item, list):           # suite returns a list
                body = item
            elif isinstance(item, LarkTree):
                if item.data == "params":
                    params = _extract_params(item)
                else:
                    return_type = item           # e.g. TypeInt() etc.
            elif isinstance(item, Node):
                return_type = item

        return FnDef(name, params, return_type, body)

    # ── Program root ──────────────────────────────────────────
    # The grammar uses '?start' so lark calls this 'start'
    def start(self, *stmts):
        # Filter to only real AST Node objects (discard any stray tokens)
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
