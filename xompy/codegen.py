"""
codegen.py — LLVM IR Code Generator
=====================================

TEACHING NOTE: What is LLVM IR?
  LLVM IR (Intermediate Representation) is a low-level assembly-like language
  that sits BETWEEN your source code and native machine code.

  It looks like this:
    define i32 @add(i32 %a, i32 %b) {
    entry:
      %result = add i32 %a, %b
      ret i32 %result
    }

  Benefits of targeting LLVM IR:
  - LLVM does all the platform-specific work (x86, ARM, etc.)
  - LLVM performs powerful optimizations automatically
  - You write the IR once, compile to any CPU architecture

TEACHING NOTE: llvmlite
  We use `llvmlite` — Python bindings for LLVM.
  Key objects:
    ir.Module     → the whole compiled file (like a .o object file)
    ir.Function   → one function in the module
    ir.IRBuilder  → builds instructions inside a basic block
    ir.BasicBlock → a sequence of instructions with one entry, one exit

TEACHING NOTE: Basic Blocks
  LLVM code is organized in "basic blocks" — a list of instructions
  that always execute together (no branches in the middle).
  Control flow (if/else, loops) is done by jumping between blocks.
"""

from __future__ import annotations
from typing import Optional
import llvmlite.ir as ir
import llvmlite.binding as llvm

from xompy.ast_nodes import *


# ─────────────────────────────────────────────────────────────
# LLVM type mapping
# ─────────────────────────────────────────────────────────────

INT_TYPE   = ir.IntType(32)       # 32-bit integer (like C int)
FLOAT_TYPE = ir.DoubleType()      # 64-bit float (like C double)
BOOL_TYPE  = ir.IntType(1)        # 1-bit integer (LLVM represents bool as i1)
VOID_TYPE  = ir.VoidType()
CHAR_PTR   = ir.IntType(8).as_pointer()   # char* — used for strings


def xompy_type_to_llvm(t: Node) -> ir.Type:
    """
    Convert an Xompy AST type node to the corresponding LLVM IR type.

    TEACHING NOTE: Why i32 for int?
      LLVM has integer types of any width: i1, i8, i16, i32, i64.
      We use i32 (32-bit signed int) matching most C int conventions.
    """
    if isinstance(t, TypeInt):   return INT_TYPE
    if isinstance(t, TypeFloat): return FLOAT_TYPE
    if isinstance(t, TypeBool):  return BOOL_TYPE
    if isinstance(t, TypeVoid):  return VOID_TYPE
    if isinstance(t, TypeStr):   return CHAR_PTR
    if isinstance(t, TypeOptional): return xompy_type_to_llvm(t.inner)
    raise NotImplementedError(f"No LLVM type for {type(t)}")


# ─────────────────────────────────────────────────────────────
# Code Generator
# ─────────────────────────────────────────────────────────────

class CodeGen:
    """
    Walks the typed AST and emits LLVM IR instructions.

    TEACHING NOTE: State this class tracks:
      - module      : the LLVM module (whole program)
      - builder     : current instruction builder (inside a function)
      - fn          : current function being compiled
      - locals      : dict of variable name → LLVM alloca pointer
                      (alloca = memory slot on the stack)
      - fn_table    : dict of function name → LLVM Function object
    """

    def __init__(self, module_name: str = "xompy_module"):
        # Initialize LLVM (must be done once)
        llvm.initialize()
        llvm.initialize_native_target()
        llvm.initialize_native_asmprinter()

        self.module   = ir.Module(name=module_name)
        self.module.triple = llvm.get_default_triple()

        self.builder: Optional[ir.IRBuilder] = None
        self.fn: Optional[ir.Function] = None
        self.locals:   dict[str, ir.AllocaInstr] = {}
        self.fn_table: dict[str, ir.Function]    = {}

        # Declare external C functions we need
        self._declare_builtins()

    # ── Built-in extern function declarations ─────────────────

    def _declare_builtins(self):
        """
        Declare external C functions (they live in libc).

        TEACHING NOTE: 'declare' in LLVM IR means "this function exists
          in another compiled file (like libc), link it in at link time."
          We declare printf so we can implement print().
        """
        # int printf(char* fmt, ...)
        printf_type = ir.FunctionType(
            INT_TYPE,
            [CHAR_PTR],
            var_arg=True    # '...' variadic arguments
        )
        self.printf = ir.Function(self.module, printf_type, name="printf")
        self.fn_table["printf"] = self.printf

    # ── Entry point ───────────────────────────────────────────

    def generate(self, program: Program) -> str:
        """
        Generate LLVM IR for an entire program.
        Returns the IR as a string (contents of a .ll file).
        """
        for stmt in program.stmts:
            self._gen_top_level(stmt)
        return str(self.module)

    # ── Top-level code (functions and global constants) ───────

    def _gen_top_level(self, node: Node):
        if isinstance(node, FnDef):
            self._gen_fn_def(node)
        elif isinstance(node, LetStmt) or isinstance(node, ConstStmt):
            # Top-level lets become global constants in LLVM
            self._gen_global(node)
        elif isinstance(node, ExprStmt):
            # Top-level expression — wrap in a synthetic main if needed
            pass  # handled via main() generation below
        else:
            raise NotImplementedError(f"Top-level: {type(node)}")

    # ── Global variable ───────────────────────────────────────

    def _gen_global(self, node):
        """
        TEACHING NOTE: Global variables in LLVM
          ir.GlobalVariable creates a named global in the module.
          We must provide an initializer (the constant value).
        """
        name = node.name
        val  = self._eval_const(node.value)
        llvm_type = val.type
        glob = ir.GlobalVariable(self.module, llvm_type, name=name)
        glob.initializer = val
        glob.global_constant = isinstance(node, ConstStmt)
        self.fn_table[name] = glob   # store for lookup

    # ── Function definition ───────────────────────────────────

    def _gen_fn_def(self, node: FnDef):
        """
        TEACHING NOTE: Compiling a function
          1. Build the LLVM FunctionType (return type + param types)
          2. Create ir.Function in the module
          3. Create an 'entry' BasicBlock
          4. Set up IRBuilder pointing at entry block
          5. Allocate stack slots (alloca) for each parameter
          6. Generate IR for each statement in the body
        """
        # 1. Build function type signature
        ret_llvm  = xompy_type_to_llvm(node.return_type or TypeVoid())
        param_llvm = [xompy_type_to_llvm(t) for _, t in node.params]
        fn_type = ir.FunctionType(ret_llvm, param_llvm)

        # 2. Create function in module
        fn = ir.Function(self.module, fn_type, name=node.name)
        self.fn_table[node.name] = fn

        # Name the parameters for readable IR
        for i, (pname, _) in enumerate(node.params):
            fn.args[i].name = pname

        # 3. Create entry basic block
        entry_block = fn.append_basic_block(name="entry")

        # 4. Set up builder
        old_builder = self.builder
        old_fn      = self.fn
        old_locals  = self.locals

        self.builder = ir.IRBuilder(entry_block)
        self.fn      = fn
        self.locals  = {}

        # 5. Allocate stack memory for parameters
        #    TEACHING NOTE: 'alloca' reserves memory on the stack.
        #      `store` writes a value to that memory.
        #      `load`  reads it back.
        #      This pattern (alloca → store → load) lets LLVM optimize
        #      register allocation automatically via mem2reg pass.
        for i, (pname, _) in enumerate(node.params):
            ptr = self.builder.alloca(fn.args[i].type, name=pname)
            self.builder.store(fn.args[i], ptr)
            self.locals[pname] = ptr

        # 6. Generate statements
        for stmt in node.body:
            self._gen_stmt(stmt)

        # If function didn't end with a return, add implicit void return
        if not self.builder.block.is_terminated:
            if isinstance(ret_llvm, ir.VoidType):
                self.builder.ret_void()
            else:
                self.builder.ret(ir.Constant(ret_llvm, 0))

        # Restore saved state
        self.builder = old_builder
        self.fn      = old_fn
        self.locals  = old_locals

    # ── Statement code generation ─────────────────────────────

    def _gen_stmt(self, node: Node):
        if isinstance(node, LetStmt) or isinstance(node, ConstStmt):
            self._gen_let(node)
        elif isinstance(node, ReturnStmt):
            self._gen_return(node)
        elif isinstance(node, IfStmt):
            self._gen_if(node)
        elif isinstance(node, ForStmt):
            self._gen_for(node)
        elif isinstance(node, WhileStmt):
            self._gen_while(node)
        elif isinstance(node, ExprStmt):
            self._gen_expr(node.expr)
        else:
            raise NotImplementedError(f"Statement: {type(node)}")

    def _gen_let(self, node):
        """Allocate a local variable and store initial value."""
        val  = self._gen_expr(node.value)
        ptr  = self.builder.alloca(val.type, name=node.name)
        self.builder.store(val, ptr)
        self.locals[node.name] = ptr

    def _gen_return(self, node: ReturnStmt):
        if node.value is None:
            self.builder.ret_void()
        else:
            val = self._gen_expr(node.value)
            self.builder.ret(val)

    def _gen_if(self, node: IfStmt):
        """
        TEACHING NOTE: If/else in LLVM IR
          LLVM IR has no 'if' keyword — everything uses basic blocks and jumps.

          Structure:
            entry block  → evaluates condition
                         → conditional branch to 'then' or 'else'
            then block   → then-body instructions → jump to 'merge'
            else block   → else-body instructions → jump to 'merge'
            merge block  → execution continues here

          This is a Control Flow Graph (CFG).
        """
        cond_val = self._gen_expr(node.condition)
        # Ensure condition is a boolean (i1)
        if cond_val.type != BOOL_TYPE:
            cond_val = self.builder.icmp_unsigned("!=",
                cond_val, ir.Constant(cond_val.type, 0))

        then_block  = self.fn.append_basic_block("then")
        merge_block = self.fn.append_basic_block("merge")

        if node.else_body:
            else_block = self.fn.append_basic_block("else")
            self.builder.cbranch(cond_val, then_block, else_block)
        else:
            self.builder.cbranch(cond_val, then_block, merge_block)

        # Generate 'then' body
        self.builder.position_at_end(then_block)
        for stmt in node.then_body:
            self._gen_stmt(stmt)
        if not self.builder.block.is_terminated:
            self.builder.branch(merge_block)

        # Generate 'else' body
        if node.else_body:
            self.builder.position_at_end(else_block)
            for stmt in node.else_body:
                self._gen_stmt(stmt)
            if not self.builder.block.is_terminated:
                self.builder.branch(merge_block)

        self.builder.position_at_end(merge_block)

    def _gen_for(self, node: ForStmt):
        """
        TEACHING NOTE: For loops in LLVM IR
          A for loop compiles to:
            init block  → initialize counter i = 0
            cond block  → check i < limit → branch to body or exit
            body block  → loop body + i += 1 → jump to cond
            exit block  → after loop

          This is the standard loop CFG pattern.
        """
        # For now: handle `range(n)` only
        if not (isinstance(node.iter_expr, CallExpr) and
                isinstance(node.iter_expr.callee, Var) and
                node.iter_expr.callee.name == "range"):
            raise NotImplementedError("Only range() is supported in for loops")

        limit_val = self._gen_expr(node.iter_expr.args[0])

        # Allocate loop counter
        counter_ptr = self.builder.alloca(INT_TYPE, name=node.var_name)
        self.builder.store(ir.Constant(INT_TYPE, 0), counter_ptr)
        self.locals[node.var_name] = counter_ptr

        cond_block = self.fn.append_basic_block("for_cond")
        body_block = self.fn.append_basic_block("for_body")
        exit_block = self.fn.append_basic_block("for_exit")

        self.builder.branch(cond_block)

        # Condition: i < limit
        self.builder.position_at_end(cond_block)
        counter_val = self.builder.load(counter_ptr)
        cond = self.builder.icmp_signed("<", counter_val, limit_val)
        self.builder.cbranch(cond, body_block, exit_block)

        # Body
        self.builder.position_at_end(body_block)
        for stmt in node.body:
            self._gen_stmt(stmt)
        # Increment counter
        cur = self.builder.load(counter_ptr)
        inc = self.builder.add(cur, ir.Constant(INT_TYPE, 1))
        self.builder.store(inc, counter_ptr)
        if not self.builder.block.is_terminated:
            self.builder.branch(cond_block)

        self.builder.position_at_end(exit_block)

    def _gen_while(self, node: WhileStmt):
        cond_block = self.fn.append_basic_block("while_cond")
        body_block = self.fn.append_basic_block("while_body")
        exit_block = self.fn.append_basic_block("while_exit")

        self.builder.branch(cond_block)

        self.builder.position_at_end(cond_block)
        cond_val = self._gen_expr(node.condition)
        if cond_val.type != BOOL_TYPE:
            cond_val = self.builder.icmp_unsigned("!=",
                cond_val, ir.Constant(cond_val.type, 0))
        self.builder.cbranch(cond_val, body_block, exit_block)

        self.builder.position_at_end(body_block)
        for stmt in node.body:
            self._gen_stmt(stmt)
        if not self.builder.block.is_terminated:
            self.builder.branch(cond_block)

        self.builder.position_at_end(exit_block)

    # ── Expression code generation ─────────────────────────────

    def _gen_expr(self, node: Node) -> ir.Value:
        """
        Generate LLVM IR for an expression and return the LLVM value.

        TEACHING NOTE: ir.Value
          Every LLVM instruction produces a Value — the result of that instruction.
          e.g.  %result = add i32 %a, %b  → %result is the Value.
          These values are used as inputs to further instructions (SSA form).

        TEACHING NOTE: SSA (Static Single Assignment)
          In LLVM IR, each variable is assigned exactly ONCE.
          Instead of reassigning x, you create a new %x_2 each time.
          This makes optimizations dramatically easier for LLVM.
          We handle this by using alloca/store/load, letting LLVM's
          mem2reg optimization convert to true SSA automatically.
        """
        if isinstance(node, IntLit):
            return ir.Constant(INT_TYPE, node.value)

        if isinstance(node, FloatLit):
            return ir.Constant(FLOAT_TYPE, node.value)

        if isinstance(node, BoolLit):
            return ir.Constant(BOOL_TYPE, int(node.value))

        if isinstance(node, StrLit):
            return self._make_str_constant(node.value)

        if isinstance(node, NoneLit):
            return ir.Constant(INT_TYPE, 0)

        if isinstance(node, Var):
            if node.name in self.locals:
                return self.builder.load(self.locals[node.name], name=node.name)
            raise NameError(f"Undefined variable in codegen: {node.name}")

        if isinstance(node, BinOp):
            return self._gen_binop(node)

        if isinstance(node, UnaryNeg):
            val = self._gen_expr(node.operand)
            if val.type == FLOAT_TYPE:
                return self.builder.fmul(ir.Constant(FLOAT_TYPE, -1.0), val)
            return self.builder.neg(val)

        if isinstance(node, NotOp):
            val = self._gen_expr(node.operand)
            return self.builder.not_(val)

        if isinstance(node, CallExpr):
            return self._gen_call(node)

        raise NotImplementedError(f"Expression codegen: {type(node)}")

    def _gen_binop(self, node: BinOp) -> ir.Value:
        """
        TEACHING NOTE: LLVM arithmetic instructions
          Integer:  add, sub, mul, sdiv (signed div), srem (remainder)
          Float:    fadd, fsub, fmul, fdiv
          Compare:  icmp (integer), fcmp (float) → returns i1 (bool)
        """
        left  = self._gen_expr(node.left)
        right = self._gen_expr(node.right)
        op    = node.op
        is_float = (left.type == FLOAT_TYPE or right.type == FLOAT_TYPE)

        # Promote int to float if needed
        if is_float:
            if left.type  == INT_TYPE: left  = self.builder.sitofp(left,  FLOAT_TYPE)
            if right.type == INT_TYPE: right = self.builder.sitofp(right, FLOAT_TYPE)

        if op == "+":
            return self.builder.fadd(left, right) if is_float else self.builder.add(left, right)
        if op == "-":
            return self.builder.fsub(left, right) if is_float else self.builder.sub(left, right)
        if op == "*":
            return self.builder.fmul(left, right) if is_float else self.builder.mul(left, right)
        if op == "/":
            return self.builder.fdiv(left, right) if is_float else self.builder.sdiv(left, right)
        if op == "%":
            return self.builder.srem(left, right)

        # Comparison
        cmp_map = {"==": "==", "!=": "!=", "<": "<", "<=": "<=", ">": ">", ">=": ">="}
        if op in cmp_map:
            if is_float:
                return self.builder.fcmp_ordered(cmp_map[op], left, right)
            return self.builder.icmp_signed(cmp_map[op], left, right)

        if op == "and":
            return self.builder.and_(left, right)
        if op == "or":
            return self.builder.or_(left, right)

        raise NotImplementedError(f"Binary op: {op}")

    def _gen_call(self, node: CallExpr) -> ir.Value:
        """
        TEACHING NOTE: Function calls in LLVM
          builder.call(fn, args) emits a 'call' instruction.
          For print(), we route to our _gen_print helper which uses printf.
        """
        if isinstance(node.callee, Var):
            name = node.callee.name
            if name == "print":
                return self._gen_print(node.args)

            fn = self.fn_table.get(name)
            if fn is None:
                raise NameError(f"Unknown function: {name}")
            args = [self._gen_expr(a) for a in node.args]
            return self.builder.call(fn, args)

        raise NotImplementedError("Non-name callees not yet supported")

    def _gen_print(self, args: list) -> ir.Value:
        """
        Implement print() using C's printf.

        TEACHING NOTE: printf format strings
          printf takes a format string like "%d\\n" for integers.
          We choose the format string based on the type of the argument.
        """
        if not args:
            fmt = self._make_str_constant("\\n")
            return self.builder.call(self.printf, [fmt])

        val = self._gen_expr(args[0])

        if val.type == INT_TYPE:
            fmt_str = "%d\n"
        elif val.type == FLOAT_TYPE:
            fmt_str = "%f\n"
        elif val.type == BOOL_TYPE:
            fmt_str = "%d\n"
        elif val.type == CHAR_PTR:
            fmt_str = "%s\n"
        else:
            fmt_str = "%d\n"

        fmt = self._make_str_constant(fmt_str)
        return self.builder.call(self.printf, [fmt, val])

    def _make_str_constant(self, s: str) -> ir.Value:
        """
        Create a null-terminated string constant in LLVM IR (like C strings).

        TEACHING NOTE: C strings
          C strings are arrays of bytes (i8) terminated with a null byte (\\0).
          LLVM represents them as constant arrays.
          We use gep (GetElementPointer) to get a char* pointer to the array.
        """
        # Process escape sequences
        s = s.replace("\\n", "\n").replace("\\t", "\t")
        encoded = (s + "\0").encode("utf-8")
        arr_type = ir.ArrayType(ir.IntType(8), len(encoded))
        const    = ir.Constant(arr_type, bytearray(encoded))

        # Store as a global (string literals live in read-only memory)
        glob = ir.GlobalVariable(self.module, arr_type,
                                  name=f".str_{id(s)}")
        glob.initializer    = const
        glob.global_constant = True
        glob.linkage        = "private"

        # Get pointer to first element
        zero = ir.Constant(ir.IntType(32), 0)
        return self.builder.gep(glob, [zero, zero], inbounds=True)

    # ── Constant evaluator (for global variables) ─────────────

    def _eval_const(self, node: Node) -> ir.Constant:
        """Evaluate a literal to an LLVM constant (for global init)."""
        if isinstance(node, IntLit):   return ir.Constant(INT_TYPE,   node.value)
        if isinstance(node, FloatLit): return ir.Constant(FLOAT_TYPE, node.value)
        if isinstance(node, BoolLit):  return ir.Constant(BOOL_TYPE,  int(node.value))
        raise NotImplementedError(f"Cannot use {type(node)} as global initializer")
