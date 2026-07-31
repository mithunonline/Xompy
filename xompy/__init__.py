"""
xompy/__init__.py — Package init
"""
from xompy.compiler import compile_file, run_file, XompyCompileError

__version__ = "0.1.0"
__all__ = ["compile_file", "run_file", "XompyCompileError"]
