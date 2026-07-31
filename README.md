# Xompy
Xompy is my experimental compiler that takes python alike code and runs it a bit faster. 8/10 it won't work


**Formal Grammar:
**

program     := stmt*
stmt        := let_stmt | fn_def | if_stmt | for_stmt | return_stmt | expr_stmt
let_stmt    := 'let' NAME (':' type)? '=' expr
fn_def      := 'fn' NAME '(' params ')' ('->' type)? ':' block
if_stmt     := 'if' expr ':' block ('else' ':' block)?
for_stmt    := 'for' NAME 'in' expr ':' block
return_stmt := 'return' expr
expr_stmt   := expr
block       := INDENT stmt+ DEDENT
expr        := binary | unary | call | literal | NAME
type        := 'int' | 'float' | 'str' | 'bool' | 'Optional' '[' type ']'


**Directory Structure
**
/home/mit/Desktop/Xompy/
├── xompy/
│   ├── __init__.py
│   ├── lexer.py          # Tokenizer (uses lark)
│   ├── parser.py         # Parser + AST builder
│   ├── ast_nodes.py      # AST node dataclasses
│   ├── type_checker.py   # Semantic analysis + symbol table
│   ├── codegen.py        # LLVM IR generation (llvmlite)
│   └── compiler.py       # Pipeline orchestrator
├── stdlib/
│   └── builtins.xo       # print(), range() etc.
├── tests/
│   ├── test_lexer.py
│   ├── test_parser.py
│   ├── test_typechecker.py
│   ├── test_codegen.py
│   └── samples/
│       ├── hello.xo
│       ├── fibonacci.xo
│       └── parallel_test.xo
├── grammar/
│   └── xompy.lark        # Formal grammar definition
├── cli.py                # Entrypoint: `python cli.py compile file.xo`
├── requirements.txt
└── README.md
