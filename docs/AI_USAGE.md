# AI Usage

## 1. AI Tools and Phases

- **ChatGPT:** Used for designing the initial Lark EBNF grammar (`src/grammar.lark`), drafting the baseline 5-phase compiler pipeline (`lex`, `parse`, `sema`, `ir`, `codegen`), initial test fixtures, and baseline documentation.
- **Google Antigravity:** Used for refining semantic analysis and composition (`src/semantic.py`, `src/ir.py`) — including cross-opinion property type checks, cross-layer/reference variant propagation, standard USD layer metadata, and prim-path-level reference cycle detection — as well as expanding edge-case tests (`tests/test_edge_cases.py`) and reviewing documentation consistency.

## 2. One Example Where AI Was Helpful

AI helped design the LALR(1) grammar and basic lexer priority rules in `src/grammar.lark` so `#usda 1.0` (`HEADER.10`) and `#` comments (`#(?!usda\b)`) do not collide, and helped structure `Composer.compose_target()` in `src/ir.py` so variant selections propagate cleanly across sublayers and remapped references while tracking `(file, prim_path)` dependencies for cycle checks.

## 3. One Example Where AI Was Wrong (and How We Fixed It)

1. **Isolated Unicode surrogates in AST display (`src/parser.py`):** When an input contained escaped isolated surrogates (e.g. `\ud800`), `format_ast()` failed on UTF-8 output. We fixed it by encoding/decoding with `errors="backslashreplace"` in `format_ast()` and added the regression test `test_ast_unicode_output` in `tests/test_compiler.py`.
2. **Non-finite numbers in layer metadata (`src/semantic.py`):** After adding support for general layer metadata (`defaultPrim`, `metersPerUnit`, etc.), values like `metersPerUnit = 1e400` passed validation and emitted invalid `inf` in `codegen`. We added recursive finite-range validation (`check_metadata_value()`) in `check_layer()` to reject them with `SEM002` and added `test_non_finite_layer_metadata_rejected` in `tests/test_edge_cases.py`.

## 4. How We Tested

- **Fixed tests (designed/reviewed by us, with AI assistance):** 27 `.usda`/`.json` fixture files under `tests/` (`lexer/`, `parser/`, `semantic/`, `ir/`, `integration/`) reproducing all 15 documented error codes (`LEX001`–`SEM012`) and panic-mode recovery, plus 44 fixed `unittest` methods across `tests/test_compiler.py` and `tests/test_edge_cases.py` covering CLI exit codes, crash resistance (empty/binary inputs), PPT Composition Exercise (Example B), and edge cases.
- **Generated tests:** Seeded randomized layer/override composition cases (`random.Random(3204)` in `test_generated_cases`) and `codegen` → `ir` round-trip validation.

## 5. Two Files We Can Explain Line by Line

- `src/lexer.py`
- `src/codegen.py`
