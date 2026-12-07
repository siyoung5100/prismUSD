# Input error catalogue

Each diagnostic is printed on one line to stderr; invalid input exits with code 2 and no stdout result. Lexical and semantic errors stop compilation at the first error. For syntax errors, the parser attempts panic-mode recovery and reports additional errors when possible. It never passes the recovered tree to subsequent phases. Non-printable characters in diagnostics are escaped to preserve the one-line format. File, line and column identify the authored location (1-based; file-level errors use 1:1). For dependency errors the location points to the reference/sublayer declaration, or the invalid dependent file for syntax/type errors.

```text
filename:line:column: error[SEM002]: value does not match type 'double' for 'radius'
```

| Code | Meaning | Reproducible test file (under `tests/`) |
|---|---|---|
| LEX001 | Invalid character/token or non-UTF-8 source | `lexer/error.usda` |
| LEX002 | Empty or comment-only source | `lexer/zero_bytes.usda` |
| PAR001 | Token sequence does not match grammar, unexpected EOF or invalid numeric literal | `parser/error.usda`, `parser/recovery.usda` |
| SEM001 | Unsupported attribute type | `semantic/unsupported_type.usda` |
| SEM002 | Attribute value does not match type, exceeds its numeric range, contains non-finite layer metadata, or property types/kinds conflict across opinions | `semantic/wrong_type.usda` |
| SEM003 | Duplicate prim name in one authored scope | `semantic/duplicate_prim.usda` |
| SEM004 | Duplicate property name in one authored scope | `semantic/duplicate_property.usda` |
| SEM005 | Input/dependency file cannot be read | `semantic/missing_file.usda` |
| SEM006 | Referenced prim does not exist as a defined source prim (or target omitted without `defaultPrim`) | `semantic/missing_reference.usda` |
| SEM007 | Circular sublayer dependency or overlapping prim-level reference dependency | `semantic/cycle.usda` |
| SEM008 | Unknown variant set or invalid selection field | `semantic/unknown_set.usda` |
| SEM009 | Selected choice does not exist | `semantic/unknown_variant.usda` |
| SEM010 | Relationship target absent from composed stage | `semantic/bad_relationship.usda` |
| SEM011 | Invalid prim or `defaultPrim` name | `semantic/invalid_name.usda` |
| SEM012 | Duplicate layer/prim metadata, variant set, choice or selection | `semantic/duplicate_variant.usda` |

Run `./run.sh --phase sema tests/semantic/wrong_type.usda` or replace the phase/file as appropriate. The test suite verifies every listed code. Lexical and parser errors also propagate to later phases. Internal implementation failures are distinguished by exit code 1; they are not language diagnostics. Dangling overrides are intentionally pruned rather than reported as errors.
