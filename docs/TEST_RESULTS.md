# Test Results

Environment: Linux, Python 3.13.5, Lark 1.3.1.

All **26 unittest test methods passed** in a single full-suite run (63.904 seconds).

| Area                                                      | Result  |
| --------------------------------------------------------- | ------- |
| Lexer tokens, positions, and invalid input                | PASS    |
| Parser nesting, invalid syntax, and error recovery        | PASS    |
| Semantic checks and all 15 documented error codes         | PASS    |
| Diagnostic formatting and Unicode AST output              | PASS    |
| Numeric range checks for scalars, vectors, and arrays     | PASS    |
| IR composition, strength ordering, remapping, and pruning | PASS    |
| Relative dependencies and cycle detection                 | PASS    |
| Expected flattened output and generated round-trip cases  | PASS    |
| CLI output, exit codes, and `run.sh`                      | PASS    |

To reproduce the tests after installing the requirements:

```bash
python tests/run_tests.py
```

Round-trip tests use PrismUSD itself, not an independent OpenUSD parser. See [language limitations](language.md) for the supported subset.
