# AST의 의미를 검사하고 의존하는 Layer를 읽는다.
import sys
import re
from ast_nodes import Prim, Property, VariantSet
from errors import CompileError, Location
from parser import parse

SCALARS = {"bool", "int", "float", "double", "string", "token"}
VECTORS = {"float2": 2, "float3": 3, "double3": 3, "color3f": 3, "float4": 4}
# IEEE 754 단정도/배정도의 최대 유한값 (정밀도와 underflow는 검사하지 않는다).
FLOAT_MAX = 3.4028234663852886e38
DOUBLE_MAX = sys.float_info.max


def read_source(file, loc=None):
    try:
        return file.read_text(encoding="utf-8")
    except OSError:
        raise CompileError("SEM005", loc or Location(file), f"cannot read file '{file}'") from None
    except UnicodeError:
        raise CompileError("LEX001", Location(file), "input is not valid UTF-8") from None


def asset_path(file, asset):
    # 상대 경로는 실행 위치가 아니라 해당 의견을 작성한 파일 기준이다.
    return (file.parent / asset).resolve()


def numeric(value, limit):
    # 범위 비교는 NaN, infinity 및 너무 큰 정수도 거부한다.
    return type(value) in (int, float) and -limit <= value <= limit


def matches_type(type_name, value):
    if type_name.endswith("[]"):
        return isinstance(value, list) and all(matches_type(type_name[:-2], v) for v in value)
    if type_name in VECTORS:
        limit = DOUBLE_MAX if type_name == "double3" else FLOAT_MAX
        return (isinstance(value, tuple) and len(value) == VECTORS[type_name]
                and all(numeric(v, limit) for v in value))
    if type_name == "bool":
        return type(value) is bool
    if type_name == "int":
        return type(value) is int and -(2**31) <= value < 2**31
    if type_name in ("float", "double"):
        return numeric(value, FLOAT_MAX if type_name == "float" else DOUBLE_MAX)
    return isinstance(value, str)


def check_property(prop):
    if prop.type_name == "rel":
        return
    base = prop.type_name.removesuffix("[]")
    if base not in SCALARS and base not in VECTORS:
        raise CompileError("SEM001", prop.loc, f"unsupported type '{prop.type_name}'")
    if not matches_type(prop.type_name, prop.value):
        raise CompileError("SEM002", prop.loc, f"value does not match type '{prop.type_name}' for '{prop.name}'")


def check_items(items):
    """같은 Prim 본문(또는 하나의 Variant 본문)에서만 중복을 검사한다."""
    names, properties = set(), set()
    for item in items:
        if isinstance(item, Prim):
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", item.name):
                raise CompileError("SEM011", item.loc, f"invalid prim name '{item.name}'")
            if item.name in names:
                raise CompileError("SEM003", item.loc, f"duplicate prim '{item.name}'")
            names.add(item.name)
            check_prim(item)
        elif isinstance(item, Property):
            if item.name in properties:
                raise CompileError("SEM004", item.loc, f"duplicate property '{item.name}'")
            properties.add(item.name)
            check_property(item)


def check_prim(prim):
    check_items(prim.items)
    sets = {}
    for item in prim.items:
        if not isinstance(item, VariantSet):
            continue
        if item.name in sets:
            raise CompileError("SEM012", item.loc, f"duplicate variant set '{item.name}'")
        choices = set()
        for choice in item.choices:
            if choice.name in choices:
                raise CompileError("SEM012", choice.loc, f"duplicate variant '{choice.name}'")
            choices.add(choice.name)
            check_items(choice.items)
        sets[item.name] = choices

    # 선택은 같은 PrimSpec에 선언된 VariantSet을 대상으로 한다.
    metadata = {}
    for entry in prim.metadata:
        if entry.kind in metadata:
            raise CompileError("SEM012", entry.loc, f"duplicate metadata '{entry.kind}'")
        metadata[entry.kind] = entry
    if "variantSets" in metadata:
        entry = metadata["variantSets"]
        if len(set(entry.value)) != len(entry.value):
            raise CompileError("SEM012", entry.loc, "duplicate variant set name")
        for name in entry.value:
            if name not in sets:
                raise CompileError("SEM008", entry.loc, f"unknown variant set '{name}'")
    if "variants" in metadata:
        used = set()
        for type_name, name, choice, loc in metadata["variants"].value:
            if type_name != "string" or name not in sets:
                raise CompileError("SEM008", loc, f"invalid selection for variant set '{name}'")
            if name in used:
                raise CompileError("SEM012", loc, f"duplicate selection for '{name}'")
            used.add(name)
            if choice not in sets[name]:
                raise CompileError("SEM009", loc, f"unknown variant '{choice}' in set '{name}'")


def references(items):
    """선택되지 않은 Variant도 문법과 의존성 검사의 대상이다."""
    for item in items:
        if isinstance(item, Prim):
            for meta in item.metadata:
                if meta.kind == "reference":
                    yield meta
            yield from references(item.items)
        elif isinstance(item, VariantSet):
            for choice in item.choices:
                yield from references(choice.items)


def validate_layers(root):
    """DFS로 의존 파일을 읽고 현재 방문 경로를 이용해 순환을 검출한다."""
    layers, visiting = {}, set()

    def visit(file, loc):
        if file in visiting:
            raise CompileError("SEM007", loc, f"circular dependency involving '{file.name}'")
        if file in layers:
            return
        visiting.add(file)
        layer = parse(read_source(file, loc), file)
        check_items(layer.prims)
        for asset, asset_loc in layer.sublayers:
            visit(asset_path(file, asset), asset_loc)
        for meta in references(layer.prims):
            visit(asset_path(file, meta.value[0]), meta.loc)
        visiting.remove(file)
        layers[file] = layer

    visit(root, Location(root))
    return layers


def check_reference_targets(layers, composer):
    """모든 Reference의 대상 Prim을 확인한다(선택되지 않은 Variant 포함)."""
    for file, layer in layers.items():
        for meta in references(layer.prims):
            composer.reference_source(file, meta)


def check_resolved(stage):
    """Relationship은 병합 및 경로 재설정이 끝난 최종 이름 공간에서 검사한다."""
    for node in stage.values():
        for prop in node.properties.values():
            if prop.type_name == "rel" and prop.value not in stage:
                raise CompileError("SEM010", prop.loc, f"undefined relationship target '{prop.value}'")
