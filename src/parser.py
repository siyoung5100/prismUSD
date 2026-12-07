# CFG에 따라 파싱한 뒤 Lark Transformer로 Layer AST를 만든다.
import json
from lark import Transformer, v_args, UnexpectedInput
from lexer import GRAMMAR, tokenize
from ast_nodes import Layer, Prim, Property, Metadata, Variant, VariantSet
from errors import CompileError, Location, ParseErrors


@v_args(meta=True)
class ASTBuilder(Transformer):
    def __init__(self, file):
        super().__init__()
        self.file = file

    def loc(self, meta):
        return Location(self.file, meta.line, meta.column)

    def start(self, meta, children):
        items = children[1:]  # HEADER는 문법에서 이미 확인했다.
        layer_metadata = items.pop(0) if items and isinstance(items[0], list) else []
        sublayers = next((m.value for m in layer_metadata if m.kind == "subLayers"), [])
        return Layer(self.file, sublayers, items, layer_metadata)

    def layer_meta(self, meta, children):
        return children

    def sublayers_entry(self, meta, children):
        return Metadata("subLayers", children[0], self.loc(meta))

    def layer_kv_entry(self, meta, children):
        return Metadata(str(children[0]), children[1], self.loc(meta))

    def asset_list(self, meta, children):
        return [(str(t)[1:-1], Location(self.file, t.line, t.column)) for t in children]

    def prim_meta(self, meta, children):
        return children

    def definition(self, meta, children):
        if getattr(children[0], "type", None) == "NAME":
            type_name = str(children[0])
            name, *items = children[1:]
        else:
            type_name = None
            name, *items = children
        metadata = items.pop(0) if items and isinstance(items[0], list) else []
        return Prim("def", type_name, json.loads(name), self.loc(meta), metadata, items)

    def override(self, meta, children):
        name, *items = children
        metadata = items.pop(0) if items and isinstance(items[0], list) else []
        return Prim("over", None, json.loads(name), self.loc(meta), metadata, items)

    def array_suffix(self, meta, children):
        return "[]"

    def attr_type(self, meta, children):
        return "".join(map(str, children))

    def attribute(self, meta, children):
        type_name, name, value = children
        return Property(type_name, str(name), value, self.loc(meta))

    def relationship(self, meta, children):
        name, path = children
        return Property("rel", str(name), str(path)[1:-1], self.loc(meta))

    def ref_target(self, meta, children):
        asset = children[0]
        path = str(children[1])[1:-1] if len(children) == 2 else None
        return (str(asset)[1:-1], path, Location(self.file, asset.line, asset.column))

    def ref_list(self, meta, children):
        return list(children)

    def reference(self, meta, children):
        targets = children[0] if isinstance(children[0], list) else [children[0]]
        return Metadata("reference", targets, self.loc(meta))

    def string_list(self, meta, children):
        return [json.loads(s) for s in children]

    def variant_names(self, meta, children):
        names = children[0]
        return Metadata("variantSets", names if isinstance(names, list) else [json.loads(names)], self.loc(meta))

    def selection(self, meta, children):
        type_name, name, choice = children
        return (str(type_name), str(name), json.loads(choice), self.loc(meta))

    def selections(self, meta, children):
        return Metadata("variants", children, self.loc(meta))

    def variant_set(self, meta, children):
        return VariantSet(json.loads(children[0]), children[1:], self.loc(meta))

    def variant(self, meta, children):
        return Variant(json.loads(children[0]), children[1:], self.loc(meta))

    def number(self, meta, children):
        text = str(children[0])
        # 정수와 실수를 구분하여 의미 분석에서 타입을 검사한다.
        try:
            return float(text) if any(c in text for c in ".eE") else int(text)
        except ValueError:
            raise CompileError("PAR001", self.loc(meta), "invalid numeric literal") from None

    def string(self, meta, children):
        return json.loads(children[0])

    def boolean(self, meta, children):
        return str(children[0]) == "true"

    def vector(self, meta, children):
        return tuple(children)

    def array(self, meta, children):
        return children


def declaration_start(tokens, index):
    """NAME 하나가 아니라 타입 + 이름 형태인 경우에만 속성 시작으로 본다."""
    kinds = [t.type for t in tokens[index:index + 4]]
    return kinds[:2] == ["NAME", "NAME"] or kinds == ["NAME", "_LBRACK", "_RBRACK", "NAME"]


def recover(parser, tokens, index):
    """Panic mode: 다음 선언/닫는 중괄호까지 버리고 LR 스택을 복구한다."""
    depth = 0
    while index < len(tokens):
        token = tokens[index]
        kind = token.type
        # 버리는 선언에 포함된 중괄호 블록 내부는 동기화 대상으로 삼지 않는다.
        if depth == 0 and (kind in {"_DEF", "_OVER", "_REL", "_VARIANTSET", "_RBRACE"}
                           or declaration_start(tokens, index)):
            cursor = parser.copy(deepcopy_values=False)
            state = cursor.parser_state
            # 입력 토큰을 받을 수 있는 상태까지 LR state/value stack을 함께 pop한다.
            while True:
                accepted = cursor.accepts()
                if kind in accepted and (kind != "NAME" or "_REL" in accepted):
                    cursor.feed_token(token)
                    return cursor, index + 1
                if len(state.state_stack) == 1:
                    break
                state.state_stack.pop()
                state.value_stack.pop()
        if kind == "_LBRACE":
            depth += 1
        elif kind == "_RBRACE" and depth:
            depth -= 1
        index += 1
    return None, index


def parse(text, file):
    """같은 토큰열로 LALR 파싱하고, 오류가 있으면 복구 후 진단만 반환한다."""
    from lark.exceptions import VisitError
    tokens = tokenize(text, file)
    parser = GRAMMAR.parse_interactive()
    errors = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        try:
            parser.feed_token(token)
            index += 1
        except UnexpectedInput:
            errors.append(CompileError("PAR001", Location(file, token.line, token.column),
                                       f"unexpected token {str(token)!r}"))
            parser, index = recover(parser, tokens, index)
            if parser is None:
                break  # 더 이상 동기화할 토큰이 없다.
    if parser is not None:
        try:
            tree = parser.feed_eof()
        except UnexpectedInput:
            loc = Location(file, text.count("\n") + 1, len(text.rsplit("\n", 1)[-1]) + 1)
            errors.append(CompileError("PAR001", loc, "unexpected end of input"))
    if errors:
        raise ParseErrors(errors)
    # 복구된 파스 트리는 AST/IR로 전달하지 않는다.
    try:
        return ASTBuilder(file).transform(tree)
    except VisitError as exc:
        if isinstance(exc.orig_exc, CompileError):
            raise exc.orig_exc from None
        raise


def format_ast(layer):
    """원본 파일의 선언과 중첩 구조를 표시하며 Composition은 수행하지 않는다."""
    lines = [f"Layer({layer.file.name})"]
    for asset, _ in layer.sublayers:
        lines.append(f"  SubLayer({asset})")
    for meta in layer.metadata:
        if meta.kind != "subLayers":
            lines.append(f"  LayerMeta({meta.kind}, {meta.value!r})")

    def visit(items, depth):
        prefix = "  " * depth
        for item in items:
            if isinstance(item, Prim):
                lines.append(f"{prefix}PrimSpec({item.specifier}, {item.type_name or '-'}, {item.name})")
                for meta in item.metadata:
                    if meta.kind == "variants":
                        value = [(t, n, v) for t, n, v, _ in meta.value]
                    elif meta.kind == "reference":
                        value = [(a, p) for a, p, _ in meta.value]
                    else:
                        value = meta.value
                    lines.append(f"{prefix}  {meta.kind}: {value}")
                visit(item.items, depth + 1)
            elif isinstance(item, VariantSet):
                lines.append(f"{prefix}VariantSet({item.name})")
                for choice in item.choices:
                    lines.append(f"{prefix}  Variant({choice.name})")
                    visit(choice.items, depth + 2)
            else:
                lines.append(f"{prefix}Property({item.type_name}, {item.name}, {item.value!r})")
    visit(layer.prims, 1)
    # 단독 surrogate는 UTF-8로 출력할 수 없으므로 이스케이프한다.
    return "\n".join(lines).encode("utf-8", errors="backslashreplace").decode("utf-8")
