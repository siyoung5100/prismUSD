# PrismUSD language specification

## Scope

The normative grammar is `src/grammar.lark` (Lark EBNF, LALR parser, basic lexer). It is an explicit context-free grammar. PrismUSD reads UTF-8 text, ignores whitespace and `#` comments, and requires the `#usda 1.0` header before the layer body. A header-only layer is valid. Empty/comment-only inputs are not valid. Identifiers use ASCII letters, digits, underscores and optional colon-separated namespaces; prim names must be simple identifiers. Strings are double-quoted with JSON-style escaping. Keywords are reserved. Numbers support signs, fractions and exponents. Asset paths use `@file@`, and absolute prim paths use `</World/Ball>`.

## Grammar overview

```text
Layer       -> HEADER LayerMetadata? Prim*
Prim        -> def NAME? STRING PrimMetadata? { Item* }
             | over STRING PrimMetadata? { Item* }
Item        -> Prim | Attribute | Relationship | VariantSet
Attribute   -> NAME [ [] ] NAME = Value
Relationship-> rel NAME = PRIM_PATH
LayerMetadata -> ( (subLayers = [ ASSET_PATH, ... ] | NAME = Value)* )
PrimMetadata  -> ( Reference? / VariantNames? / Selections? )
Reference     -> prepend? references = RefTarget | [ RefTarget, ... ]
RefTarget     -> ASSET_PATH PRIM_PATH?
VariantNames  -> prepend? variantSets = STRING | list of STRING
Selections    -> variants = { string NAME = STRING ... }
VariantSet    -> variantSet STRING = { Variant+ }
Variant       -> STRING { (Attribute | Relationship | Prim)* }
Value         -> scalar | vector | array
```

The prim metadata fields may occur in any order, each at most once. See the actual grammar for the exact productions and lexical patterns.

## Supported attributes

| Type | Value |
|---|---|
| bool | `true`, `false` |
| int | signed 32-bit integer |
| float | numeric literal in the finite binary32 range (absolute value at most 3.4028234663852886e38); integer literals are accepted |
| double | numeric literal in the finite binary64 range (absolute value at most 1.7976931348623157e308); integer literals are accepted |
| string, token | quoted string |
| float2, float3, color3f, float4 | tuple of the specified number of elements in the float range |
| double3 | tuple of three elements in the double range |
| any above followed by `[]` | homogeneous list of that base type, including an empty list |

Boolean is not an integer. A tuple and an array are distinct in the AST. The type system checks shape, literal category, and finite numeric magnitude after parsing. Out-of-range values are SEM002, including array elements. Floating-point rounding, underflow, exact decimal boundary checking before conversion to Python float, and full OpenUSD numeric conversion rules are not implemented. Values are not quantized to binary32. Both `color3f displayColor = (1, 0, 0)` (submitted example) and `color3f[] primvars:displayColor = [(1, 0, 0)]` (standard display-color spelling) are supported. The former is just an attribute and need not affect an OpenUSD viewer. Prim type names are not checked against a schema. No matrix, quaternion, timesample, asset-valued attribute, list-edit operation (other than accepted `prepend` spelling for the metadata above), internal reference, property-path relationship target, or multiple target relationship is supported.

## Composition

The following simplified ordering is intentional and follows our submitted proposal:

**Local direct opinions > selected VariantSets > References > SubLayers.**

For each layer, recursively compose dependencies. Merge sublayers from last to first (first is stronger); collect reference, selected variant and direct local opinions into separate path maps; merge the maps in weak-to-strong order. An opinion overwrites a property with the same name but retains properties that were not mentioned. Property types and kinds (`Attribute` vs `rel`) must remain consistent across opinions; conflicting property types or attribute-vs-relationship collisions are rejected with `SEM002`. A typed `def` supplies the prim type; an untyped `def` still defines the prim without assigning a type; an `over` does not erase an existing type. If multiple typed definitions specify different prim types, the stronger opinion wins. Duplicate declarations within one authored scope are errors. For overlapping references at different authored paths or within a reference list, earlier list entries and later depth-first contributions win as specified; local direct opinions always win over any reference. Variant selections propagate downward across sublayers and references (remapping paths across reference boundaries), and stronger layer or parent opinions override weaker selections so the weaker choice is not expanded. Within the same prim, `variantSets` metadata ordering (earlier is stronger) takes precedence over `variantSet` body declaration order. Variant selections and `variantSets` names are validated against the composed set of definitions at that prim path. Multiple sets may be selected; exactly one choice per selected set. Direct nested variant-set declarations inside a variant body are not supported (a child prim can define its own independent set).

A reference copies the composed, defined source subtree into the destination path. A reference target may omit the prim path when the referenced layer defines a valid `defaultPrim` layer metadata entry, and multiple references may be provided in a list (earlier is stronger). Internal relationship paths in that subtree are rewritten with the destination prefix; other absolute paths are left unchanged and checked against the final stage. No external asset resolution beyond local files is implemented. All referenced and sublayer files are validated, including dependencies declared in unselected variants. Sublayer dependencies reject file-level cycles, while references perform cycle detection at `(file, prim_path)` overlap granularity so disjoint prims across mutually referencing files are allowed.

After composition, retain only defined prims with defined ancestors. A dangling `over` is not an error; it is removed, along with descendants under an undefined ancestor. Preserve unresolved opinions until the root stage is formed, so an upper layer can supply the missing definition. The reference source subtree is pruned before import. Final relationships must point to existing prims in the final stage. This project does not implement the full OpenUSD composition engine: in real OpenUSD, sublayer opinions form part of the local layer stack, and unresolved overs are not necessarily pruned. USD schema validity, list-edit semantics, external resources and the full USD grammar are outside scope.

## Syntax error recovery

The parser uses panic-mode recovery without changing the accepted grammar. After recording an unexpected token, it scans forward for a synchronization token: `def`, `over`, `rel`, `variantSet`, a typed attribute start (`NAME NAME` or `NAME [] NAME`), or a closing `}`. Braced blocks encountered while discarding an invalid declaration are skipped as a unit. For each candidate, it pops matching LR state/value stack entries until the token is accepted in a suitable state, then consumes the token and resumes. An attribute start is used only in a body state that also accepts a relationship declaration. If no synchronization point is available, recovery stops at the end of the token stream. Unexpected EOF is diagnosed if parsing is still active. This is best-effort recovery: errors inside discarded regions may not be reported, and unmatched delimiters can make the inferred boundary inaccurate. It does not insert replacement tokens or change the source.

Each detected syntax error is reported on its own line with `PAR001`. Even when recovery reaches the end, any recorded error prevents AST construction, semantic analysis, and target output. Exit code is 2. Lexical and semantic checks remain fail-fast; this is not a general error-correction system.

## Phase contracts

- Lex: one source file to tokens with locations. Does not require a syntactically complete program (except rejecting empty input).
- Parse: one source file to a nested Layer AST; does not load dependencies or validate types. AST display escapes isolated Unicode surrogates that cannot be encoded in UTF-8; this does not change AST data or semantic validation.
- Sema: validate all reachable Layer ASTs and dependency graph, then check reference targets and final relationship paths using the composed namespace. This shares the IR composition logic rather than duplicating it.
- IR: the same validated composition result serialized to JSON: absolute prim paths map to `type` (`null` for untyped `def` prims), `attributes` (type/value), and `relationships`. Paths, conflicts and dependency arcs are resolved; tuple values appear as JSON arrays, but the declared types are preserved.
- Codegen: emit `#usda 1.0`, non-composition root layer metadata (such as `defaultPrim` and `upAxis`), and nested `def` blocks from the stage. No external composition arcs remain. Outputs are deterministic (sorted names and paths). The target is a flattened scene for this subset, not a guarantee of all OpenUSD schemas or external resource behavior.
