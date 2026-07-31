# Xompy 🚀

A Python-like language that compiles to native machine code via LLVM.

**Write code like Python. Run it at native speed.**

## Why Xompy?

| Feature | Python | Xompy |
|---|---|---|
| Speed | Interpreted (slow loops) | Native binary via LLVM |
| Types | Dynamic (runtime crashes) | Optional static types (compile-time errors) |
| Null safety | `None` errors at runtime | Explicit `Optional[T]` |
| Threads | GIL-limited | True multithreading (planned) |

## Quick Start

```bash
# Setup
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Write your first Xompy program
cat > hello.xo << 'EOF'
fn main() -> void:
    print("Hello, Xompy!")
EOF

# Compile and run
python cli.py run hello.xo
```

## Syntax

```python
# Variables with optional types
let x: int = 42
let name = "Xompy"          # type inferred

# Constants
const PI: float = 3.14159

# Functions
fn add(a: int, b: int) -> int:
    return a + b

# Control flow
if x > 10:
    print("big")
else:
    print("small")

# Loops
for i in range(10):
    print(i)

# Null-safe optional types
let value: Optional[int] = None
```

## CLI Commands

```bash
python cli.py compile hello.xo            # → ./hello binary
python cli.py compile hello.xo -o myapp  # → ./myapp
python cli.py compile hello.xo --ir      # → hello.ll (LLVM IR)
python cli.py run hello.xo               # → compile + run
```

## Architecture

```
Source (.xo)
    ↓ Lexer + Parser (lark)
AST (Abstract Syntax Tree)
    ↓ Type Checker
Typed AST (errors caught here)
    ↓ Code Generator (llvmlite)
LLVM IR (.ll)
    ↓ Clang
Native Binary
```

## Running Tests

```bash
source .venv/bin/activate
pytest tests/ -v
```

## Project Structure

```
xompy/
├── ast_nodes.py      # AST node dataclasses
├── parser.py         # Lexer + Parser (lark)
├── type_checker.py   # Semantic analysis
├── codegen.py        # LLVM IR generation
└── compiler.py       # Pipeline orchestrator
grammar/
└── xompy.lark        # Formal grammar (EBNF)
tests/
├── test_parser.py
├── test_typechecker.py
└── samples/          # Example .xo programs
cli.py                # Command-line interface
```

## Roadmap

- [x] Phase 1: Lexer, Parser, Type Checker, LLVM Codegen
- [ ] Phase 2: Standard library (math, strings)
- [ ] Phase 3: Lists and data structures
- [ ] Phase 4: Modules and imports
- [ ] Phase 5: `@parallel` decorator for true multithreading

---
Built with ❤️ using Python + lark + llvmlite
