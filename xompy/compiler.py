"""
compiler.py — The Compilation Pipeline Orchestrator
=====================================================

TEACHING NOTE: The Pipeline
  This file ties everything together. It's the conductor of the orchestra:

    source code
        │
        ▼  parse()          → xompy/parser.py
    AST (Program)
        │
        ▼  TypeChecker()    → xompy/type_checker.py
    Typed AST
        │
        ▼  CodeGen()        → xompy/codegen.py
    LLVM IR string
        │
        ▼  llvmlite         → verify + optimize IR
    Verified IR
        │
        ▼  clang/llc        → system command
    Native binary

  Each stage is kept in its own file so you can understand,
  test, and modify each part without touching the others.
  This separation of concerns is a core software engineering principle.
"""

from __future__ import annotations
import subprocess
import tempfile
from pathlib import Path

from xompy.parser      import parse
from xompy.type_checker import TypeChecker, XompyTypeError
from xompy.codegen     import CodeGen

import llvmlite.binding as llvm


# ─────────────────────────────────────────────────────────────
# Compiler error types
# ─────────────────────────────────────────────────────────────

class XompyCompileError(Exception):
    """Raised when any compilation stage fails."""
    pass


# ─────────────────────────────────────────────────────────────
# Main compile_file() function
# ─────────────────────────────────────────────────────────────

def compile_file(source_path: str, output_path: str = None,
                 emit_ir: bool = False, verbose: bool = False) -> str:
    """
    Compile a .xo source file to a native binary (or LLVM IR).

    Args:
        source_path: Path to the .xo source file
        output_path: Path for the compiled binary (default: same dir, no extension)
        emit_ir:     If True, write .ll IR file instead of binary
        verbose:     If True, print each pipeline stage

    Returns:
        Path to the compiled output file

    TEACHING NOTE: Why use clang for the final step?
      We generate LLVM IR, but converting IR to a machine binary requires:
        - Selecting CPU instructions (instruction selection)
        - Register allocation
        - Linking with libc (for printf etc.)
      LLVM's `clang` command does all this for us from our IR string.
    """
    src = Path(source_path)
    if not src.exists():
        raise XompyCompileError(f"Source file not found: {source_path}")

    source_code = src.read_text()

    # ── Stage 1: Parse ────────────────────────────────────────
    if verbose:
        print(f"[1/4] Parsing {src.name}...")
    try:
        ast = parse(source_code)
    except Exception as e:
        raise XompyCompileError(f"Parse error: {e}") from e

    # ── Stage 2: Type Check ───────────────────────────────────
    if verbose:
        print("[2/4] Type checking...")
    try:
        checker = TypeChecker()
        checker.check(ast)
    except XompyTypeError as e:
        raise XompyCompileError(f"Type error: {e}") from e

    # ── Stage 3: LLVM IR Generation ───────────────────────────
    if verbose:
        print("[3/4] Generating LLVM IR...")
    gen = CodeGen(module_name=src.stem)
    ir_text = gen.generate(ast)

    # Verify the generated IR using LLVM's built-in verifier
    try:
        mod = llvm.parse_assembly(ir_text)
        mod.verify()
    except Exception as e:
        raise XompyCompileError(f"LLVM IR verification failed: {e}\n\nIR:\n{ir_text}") from e

    # ── Determine output path ─────────────────────────────────
    if output_path is None:
        output_path = str(src.with_suffix(""))

    # ── Stage 4a: Emit IR ─────────────────────────────────────
    if emit_ir:
        ir_path = str(Path(output_path).with_suffix(".ll"))
        Path(ir_path).write_text(ir_text)
        if verbose:
            print(f"[4/4] IR written to {ir_path}")
        return ir_path

    # ── Stage 4b: Compile to native binary via clang ──────────
    if verbose:
        print(f"[4/4] Compiling to native binary → {output_path}...")

    try:
        _compile_ir_to_binary(ir_text, output_path, verbose)
    except FileNotFoundError:
        raise XompyCompileError(
            "clang not found. Install it with: sudo apt install clang"
        )

    if verbose:
        print(f"✓ Compiled successfully: {output_path}")
    return output_path


def _compile_ir_to_binary(ir_text: str, output_path: str, verbose: bool = False):
    """
    Write IR to a temp file and run clang to produce a native binary.

    TEACHING NOTE: Why a temp file?
      We write the IR to a temporary .ll file and pass it to clang.
      clang accepts .ll files directly and handles the rest:
        clang input.ll -o output -lm
      The -lm links the math library (needed for some float operations).
    """
    with tempfile.NamedTemporaryFile(suffix=".ll", mode="w",
                                      delete=False) as tmp:
        tmp.write(ir_text)
        tmp_path = tmp.name

    cmd = ["clang", tmp_path, "-o", output_path, "-lm"]
    result = subprocess.run(cmd, capture_output=True, text=True)

    # Clean up temp file
    Path(tmp_path).unlink(missing_ok=True)

    if result.returncode != 0:
        raise XompyCompileError(
            f"clang failed:\n{result.stderr}"
        )


# ─────────────────────────────────────────────────────────────
# run_file() — compile + execute
# ─────────────────────────────────────────────────────────────

def run_file(source_path: str, verbose: bool = False):
    """
    Compile a .xo file and immediately run the resulting binary.
    Used by: python cli.py run hello.xo
    """
    with tempfile.TemporaryDirectory() as tmpdir:
        output = str(Path(tmpdir) / "xompy_out")
        compile_file(source_path, output_path=output, verbose=verbose)
        result = subprocess.run([output], capture_output=False)
        return result.returncode
