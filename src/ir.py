# 여러 Layer의 의견을 합쳐 절대 Prim Path 기반 Stage IR을 생성한다.
from dataclasses import dataclass, field, replace
from ast_nodes import Prim, Property, VariantSet
from errors import CompileError


@dataclass
class StagePrim:
    type_name: str | None = None  # None은 아직 def가 없는 over를 의미한다.
    properties: dict[str, Property] = field(default_factory=dict)


def merge(target, source):
    """약한 의견 뒤에 강한 의견을 적용한다. over는 기존 타입을 지우지 않는다."""
    for path, opinion in source.items():
        node = target.setdefault(path, StagePrim())
        if opinion.type_name is not None:
            node.type_name = opinion.type_name
        node.properties.update(opinion.properties)


def prune(stage):
    """정의되지 않은 Prim과 그 아래의 경로를 최종 결과에서 제거한다."""
    result = {}
    for path in sorted(stage, key=lambda p: (p.count("/"), p)):
        parent = path.rsplit("/", 1)[0]
        if stage[path].type_name is not None and (not parent or parent in result):
            result[path] = stage[path]
    return result


def remap(path, old, new):
    if path == old or path.startswith(old + "/"):
        return new + path[len(old):]
    return path


class Composer:
    def __init__(self, layers):
        self.layers = layers
        self.cache = {}

    def reference_source(self, file, meta):
        asset, source = meta.value
        source_file = (file.parent / asset).resolve()
        source_stage = prune(self.compose(source_file))
        if source not in source_stage:
            raise CompileError("SEM006", meta.loc, f"undefined reference target '{source}' in '{asset}'")
        return source, source_stage

    def import_reference(self, file, meta, destination):
        source, source_stage = self.reference_source(file, meta)
        result = {}
        for path, node in source_stage.items():
            if path != source and not path.startswith(source + "/"):
                continue
            # 하위 트리 내부의 Relationship도 새 이름 공간으로 이동한다.
            props = {name: replace(prop, value=remap(prop.value, source, destination))
                     if prop.type_name == "rel" else prop
                     for name, prop in node.properties.items()}
            result[remap(path, source, destination)] = StagePrim(node.type_name, props)
        return result

    def collect(self, prims, parent, file, refs, variants, local):
        """한 Layer의 의견을 Reference, Variant, Local 세 종류로 수집한다."""
        for prim in prims:
            path = parent + "/" + prim.name
            metadata = {m.kind: m for m in prim.metadata}
            if "reference" in metadata:
                merge(refs, self.import_reference(file, metadata["reference"], path))

            # 선택된 Variant만 적용한다. 앞에 선언된 Set이 더 강하다.
            selections = {name: choice for _, name, choice, _ in metadata["variants"].value} if "variants" in metadata else {}
            sets = [item for item in prim.items if isinstance(item, VariantSet)]
            for variant_set in reversed(sets):
                if variant_set.name not in selections:
                    continue
                choice = next(v for v in variant_set.choices if v.name == selections[variant_set.name])
                choice_refs, choice_variants, choice_local = {}, {}, {}
                props = {p.name: p for p in choice.items if isinstance(p, Property)}
                choice_local[path] = StagePrim(None, props)
                self.collect([p for p in choice.items if isinstance(p, Prim)], path, file,
                             choice_refs, choice_variants, choice_local)
                for opinions in (choice_refs, choice_variants, choice_local):
                    merge(variants, opinions)

            props = {p.name: p for p in prim.items if isinstance(p, Property)}
            merge(local, {path: StagePrim(prim.type_name, props)})
            self.collect([p for p in prim.items if isinstance(p, Prim)], path, file, refs, variants, local)

    def compose(self, file):
        """PrismUSD의 단순화된 Strength 순서에 따라 약한 의견부터 합친다."""
        if file in self.cache:
            return self.cache[file]
        layer = self.layers[file]
        stage = {}
        # subLayers 목록 앞쪽이 강하므로 뒤에서부터 병합한다.
        for asset, _ in reversed(layer.sublayers):
            merge(stage, self.compose((file.parent / asset).resolve()))
        refs, variants, local = {}, {}, {}
        self.collect(layer.prims, "", file, refs, variants, local)
        for opinions in (refs, variants, local):
            merge(stage, opinions)
        # 여기서는 over를 유지한다. 상위 Layer의 def와 합쳐질 수 있기 때문이다.
        self.cache[file] = stage
        return stage


def as_json_data(stage):
    """AST의 개별 의견 대신 최종 선택된 Property만 출력한다."""
    return {
        path: {
            "type": node.type_name,
            "attributes": {name: {"type": p.type_name, "value": p.value}
                           for name, p in sorted(node.properties.items()) if p.type_name != "rel"},
            "relationships": {name: p.value for name, p in sorted(node.properties.items())
                              if p.type_name == "rel"}
        }
        for path, node in sorted(stage.items())
    }
