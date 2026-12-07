# PrismUSD — Declarative Scene Description Compiler

PrismUSD is a small, educational compiler for a subset of OpenUSD ASCII. It combines modular scene descriptions into a resolved scene and emits a flattened USDA file. This is **not** a full OpenUSD implementation: the composition strength rule and pruning behavior intentionally follow the submitted PrismUSD proposal.

## Setup

Python 3.10+ and Bash (Linux, macOS, WSL, or Git Bash). Lark is the only required package.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
chmod +x run.sh
```

On Windows without Bash, use `python src/main.py --phase ir examples/scene.usda` after installing the requirements. The official demonstration interface is `run.sh` under Bash.

## Run each phase

```bash
./run.sh --phase lex   examples/scene.usda
./run.sh --phase parse examples/scene.usda
./run.sh --phase sema  examples/scene.usda
./run.sh --phase ir    examples/scene.usda
./run.sh --phase codegen examples/scene.usda > flattened.usda
```

The lexer prints token kind, original text (JSON-escaped), and 1-based line:column. The parser displays the per-file Layer AST, escaping isolated Unicode surrogates that cannot be printed as UTF-8. Semantic analysis validates the files, attribute types and numeric ranges, and composed namespace. IR prints the composed path-indexed scene as JSON. Codegen serializes that IR to USDA. Successful output goes to stdout; diagnostics go to stderr. Exit 0 means success, 2 means input error, and 1 means internal compiler failure. For syntax errors, the parser uses panic-mode recovery to report multiple diagnostics when possible, one per line, before exiting with code 2. It does not produce an AST, IR, or USDA output from a recovered input. Lexer and semantic checks still stop at their first error. All paths are resolved relative to the authoring file, not the shell working directory.

## Test

```bash
python tests/run_tests.py
```

The suite (`tests/test_compiler.py` and `tests/test_edge_cases.py`) checks exact token information, AST nesting, all documented input error codes, multiple syntax diagnostics, output/exit codes, composition precedence, cross-opinion type consistency, cross-layer/reference variant selection, standard layer metadata, prim-level cycle detection, reference remapping, PPT Example B, generated cases and flattening round trips. It uses only Python's standard library for tests.

## Source map

| File | Responsibility |
|---|---|
| `src/grammar.lark` | Explicit token definitions and context-free grammar |
| `src/lexer.py` | Lexical analysis |
| `src/parser.py`, `src/ast_nodes.py` | LALR parsing, panic-mode recovery and AST construction |
| `src/semantic.py` | Type checks, dependency DFS, name and reference checks |
| `src/ir.py` | Composition, path remapping, pruning and IR |
| `src/codegen.py` | USDA serialization |
| `src/main.py`, `src/errors.py` | Phase dispatch, CLI and diagnostics |

The OpenUSD runtime is not used to parse or compose scenes. For external validation, install OpenUSD separately and open the generated `flattened.usda` with `usdview` or inspect it with `usdcat`. See the limitations in `docs/language.md`. The original submitted example is in `examples/scene.usda`; the combined demo with standard color arrays and transforms is in `examples/composition/scene.usda`.

## Documents

- [Language and composition specification](docs/language.md)
- [Error catalogue](docs/errors.md)
- [AI usage record](docs/AI_USAGE.md)
- [Test results](docs/TEST_RESULTS.md)
