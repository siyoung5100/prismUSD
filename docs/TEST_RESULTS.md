# Test Results

Latest verified environment: Windows, Python 3.14.5, Lark 1.3.1.

Across `tests/test_compiler.py` (31 methods) and `tests/test_edge_cases.py` (14 methods), **45 unittest test methods** ran: **44 passed, 1 skipped** (`test_official_run_sh`, skipped by `unittest` on Windows because `os.name == "nt"`; `run.sh` itself was verified directly under Git Bash for `ir` and `codegen`). Previous baseline on Linux (Python 3.13.5, Lark 1.3.1): all 26 original test methods passed (`63.904 seconds`).

| Area                                                                 | Result |
| -------------------------------------------------------------------- | ------ |
| Lexer tokens, positions, comments, and invalid input                 | PASS   |
| Parser nesting, invalid syntax, and panic-mode error recovery        | PASS   |
| Semantic checks and all 15 documented error codes                    | PASS   |
| Diagnostic formatting and Unicode AST output                         | PASS   |
| Numeric range checks for scalars, vectors, arrays, and layer metadata| PASS   |
| Cross-opinion property type/kind consistency                         | PASS   |
| IR composition, LVRS ordering, `variantSets` order, and pruning      | PASS   |
| Cross-layer/cross-reference variant selection and cache isolation    | PASS   |
| Standard layer metadata (`defaultPrim`, `upAxis`), multi-refs, untyped `def` | PASS |
| Prim-path-overlap reference cycles and sublayer DAG cycles           | PASS   |
| PPT Composition Exercise (Example B), round-trips, and generated cases | PASS |
| CLI output, exit codes, and `run.sh` (`run.sh` skipped on Windows)   | PASS   |

To reproduce the tests after installing the requirements:

```bash
python tests/run_tests.py
```

Round-trip tests use PrismUSD itself, not an independent OpenUSD parser. See [language limitations](language.md) for the supported subset.
