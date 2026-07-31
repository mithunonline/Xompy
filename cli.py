"""
cli.py — Command-Line Interface for the Xompy Compiler
=======================================================

TEACHING NOTE: The CLI
  This is the entry point users interact with:

    python cli.py compile hello.xo          → compile to ./hello binary
    python cli.py compile hello.xo -o out   → compile to ./out
    python cli.py compile hello.xo --ir     → emit LLVM IR (.ll file)
    python cli.py run hello.xo              → compile + run immediately

  We use Python's built-in `argparse` module for clean argument parsing.
  This is the same pattern used by tools like pip, git, and pytest.
"""

import argparse
import sys
from xompy.compiler import compile_file, run_file, XompyCompileError


def main():
    parser = argparse.ArgumentParser(
        prog="xompy",
        description="The Xompy compiler — Python-like, LLVM-compiled",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python cli.py compile hello.xo
  python cli.py compile hello.xo -o my_program
  python cli.py compile hello.xo --ir
  python cli.py run hello.xo
        """
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # ── 'compile' subcommand ──────────────────────────────────
    compile_cmd = subparsers.add_parser("compile", help="Compile a .xo file")
    compile_cmd.add_argument("source", help="Path to .xo source file")
    compile_cmd.add_argument("-o", "--output", default=None,
                              help="Output binary path (default: source name without extension)")
    compile_cmd.add_argument("--ir", action="store_true",
                              help="Emit LLVM IR (.ll) instead of a binary")
    compile_cmd.add_argument("-v", "--verbose", action="store_true",
                              help="Show each compilation stage")

    # ── 'run' subcommand ──────────────────────────────────────
    run_cmd = subparsers.add_parser("run", help="Compile and run a .xo file")
    run_cmd.add_argument("source", help="Path to .xo source file")
    run_cmd.add_argument("-v", "--verbose", action="store_true",
                          help="Show compilation stages")

    args = parser.parse_args()

    try:
        if args.command == "compile":
            out = compile_file(
                args.source,
                output_path=args.output,
                emit_ir=args.ir,
                verbose=args.verbose,
            )
            print(f"✓ {out}")

        elif args.command == "run":
            sys.exit(run_file(args.source, verbose=args.verbose))

    except XompyCompileError as e:
        print(f"\n❌ Compile error:\n{e}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()
