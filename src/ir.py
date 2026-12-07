# 여러 Layer의 의견을 합쳐 절대 Prim Path 기반 Stage IR을 생성한다.
from dataclasses import dataclass, field, replace
from ast_nodes import Prim, Property, VariantSet
from errors import CompileError


@dataclass
class StagePrim:
    defined: bool = False
    type_name: str | None = None
    properties: dict[str, Property] = field(default_factory=dict)


def path_overlaps(p1, p2):
    if not p1 or not p2:
        return True
    return p1 == p2 or p1.startswith(p2 + "/") or p2.startswith(p1 + "/")


def path_in_subtree(path, root):
    if not root:
        return True
    return path == root or path.startswith(root + "/")


def remap(path, old, new):
    if path == old or path.startswith(old + "/"):
        return new + path[len(old):]
    return path


def merge(target, source):
    """약한 의견 뒤에 강한 의견을 적용한다. 프로퍼티 타입/종류 불일치는 거부한다."""
    for path, opinion in source.items():
        node = target.setdefault(path, StagePrim())
        if opinion.defined:
            node.defined = True
        if opinion.type_name is not None:
            node.type_name = opinion.type_name
        for name, prop in opinion.properties.items():
            if name in node.properties and node.properties[name].type_name != prop.type_name:
                raise CompileError(
                    "SEM002",
                    prop.loc,
                    f"conflicting type for '{name}': '{prop.type_name}' vs '{node.properties[name].type_name}'",
                )
            node.properties[name] = prop


def merge_variant_defs(target, source):
    for path, sets in source.items():
        dst_sets = target.setdefault(path, {})
        for set_name, choices in sets.items():
            dst_sets.setdefault(set_name, set()).update(choices)


def merge_selections(base, overrides):
    result = {p: dict(s) for p, s in base.items()}
    for path, sets in overrides.items():
        result.setdefault(path, {}).update(sets)
    return result


def prune(stage):
    """정의되지 않은 Prim과 그 아래의 경로를 최종 결과에서 제거한다."""
    result = {}
    for path in sorted(stage, key=lambda p: (p.count("/"), p)):
        parent = path.rsplit("/", 1)[0]
        if stage[path].defined and (not parent or parent in result):
            result[path] = stage[path]
    return result


class Composer:
    def __init__(self, layers):
        self.layers = layers
        self.cache = {}

    def default_prim_path(self, file, loc):
        layer = self.layers[file]
        for entry in layer.metadata:
            if entry.kind == "defaultPrim":
                return "/" + entry.value
        raise CompileError("SEM006", loc, f"no defaultPrim in '{file.name}'")

    def check_cycle(self, target_file, target_path, active_stack, loc):
        for active_file, active_path in active_stack:
            if active_file == target_file and path_overlaps(active_path, target_path):
                raise CompileError("SEM007", loc, f"circular dependency involving '{target_file.name}'")

    def collect_layer_selections(self, prims, parent, target_path, out):
        for prim in prims:
            path = parent + "/" + prim.name
            if target_path and not path_overlaps(path, target_path):
                continue
            for meta in prim.metadata:
                if meta.kind == "variants":
                    sel = out.setdefault(path, {})
                    for _, name, choice, loc in meta.value:
                        sel[name] = (choice, loc)
            self.collect_layer_selections([p for p in prim.items if isinstance(p, Prim)], path, target_path, out)

    def collect_stack_selections(self, file, target_path, out):
        layer = self.layers[file]
        for asset, _ in reversed(layer.sublayers):
            sub_file = (file.parent / asset).resolve()
            self.collect_stack_selections(sub_file, target_path, out)
        self.collect_layer_selections(layer.prims, "", target_path, out)

    def import_reference(
        self,
        source_file,
        source,
        loc,
        destination,
        ref_overrides,
        active_stack,
        deps,
        sub_target=None,
    ):
        target = sub_target or source
        self.check_cycle(source_file, target, active_stack, loc)
        deps.add((source_file, target))
        next_stack = active_stack + ((source_file, target),)
        raw_stage, raw_vdefs, raw_vchecks, sub_deps = self.compose_target(
            source_file, target, ref_overrides, next_stack, loc
        )
        deps.update(sub_deps)
        pruned = prune(raw_stage)
        if source not in pruned:
            raise CompileError("SEM006", loc, f"undefined reference target '{source}' in '{source_file.name}'")
        remapped_stage = {}
        for path, node in pruned.items():
            if not path_in_subtree(path, source):
                continue
            props = {
                name: replace(prop, value=remap(prop.value, source, destination))
                if prop.type_name == "rel" else prop
                for name, prop in node.properties.items()
            }
            remapped_stage[remap(path, source, destination)] = StagePrim(node.defined, node.type_name, props)
        remapped_vdefs = {
            remap(path, source, destination): {k: set(v) for k, v in sets.items()}
            for path, sets in raw_vdefs.items()
            if path_in_subtree(path, source)
        }
        remapped_vchecks = [
            (remap(path, source, destination), meta)
            for path, meta in raw_vchecks
            if path_in_subtree(path, source)
        ]
        return remapped_stage, remapped_vdefs, remapped_vchecks

    def collect(
        self,
        prims,
        parent,
        file,
        target_path,
        effective_selections,
        active_stack,
        refs,
        variants,
        local,
        variant_defs,
        variant_checks,
        deps,
    ):
        """한 Layer의 의견을 Reference, Variant, Local 세 종류로 수집한다."""
        for prim in prims:
            path = parent + "/" + prim.name
            if target_path and not path_overlaps(path, target_path):
                continue
            metadata = {m.kind: m for m in prim.metadata}
            for kind in ("variantSets", "variants"):
                if kind in metadata:
                    variant_checks.append((path, metadata[kind]))

            sets = [item for item in prim.items if isinstance(item, VariantSet)]
            if sets:
                local_vdefs = variant_defs.setdefault(path, {})
                for vs in sets:
                    local_vdefs.setdefault(vs.name, set()).update(v.name for v in vs.choices)

            if "reference" in metadata:
                for asset, ref_prim_path, ref_loc in reversed(metadata["reference"].value):
                    source_file = (file.parent / asset).resolve()
                    source = ref_prim_path or self.default_prim_path(source_file, ref_loc)
                    if not target_path or path_in_subtree(path, target_path):
                        sub_target = source
                    else:
                        sub_target = source + target_path[len(path):]
                    ref_overrides = {
                        remap(p, path, source): dict(s)
                        for p, s in effective_selections.items()
                        if path_in_subtree(p, path)
                    }
                    # sub_target이 source보다 좁을 때도 source 자체가 defined인지 확인한다.
                    ref_stage, ref_vdefs, ref_vchecks = self.import_reference(
                        source_file, source, ref_loc, path, ref_overrides,
                        active_stack + ((file, path),), deps, sub_target=sub_target
                    )
                    merge(refs, ref_stage)
                    merge_variant_defs(variant_defs, ref_vdefs)
                    variant_checks.extend(ref_vchecks)

            set_by_name = {vs.name: vs for vs in sets}
            ordered_names = []
            if "variantSets" in metadata:
                for name in metadata["variantSets"].value:
                    if name in set_by_name and name not in ordered_names:
                        ordered_names.append(name)
            for vs in sets:
                if vs.name not in ordered_names:
                    ordered_names.append(vs.name)

            prim_selections = effective_selections.get(path, {})
            for set_name in reversed(ordered_names):
                if set_name not in prim_selections:
                    continue
                choice_name, _ = prim_selections[set_name]
                choice_map = {v.name: v for v in set_by_name[set_name].choices}
                if choice_name not in choice_map:
                    continue
                choice = choice_map[choice_name]
                choice_refs, choice_variants, choice_local = {}, {}, {}
                props = {p.name: p for p in choice.items if isinstance(p, Property)}
                choice_local[path] = StagePrim(False, None, props)
                choice_prims = [p for p in choice.items if isinstance(p, Prim)]
                choice_selections = {}
                self.collect_layer_selections(choice_prims, path, target_path, choice_selections)
                merged_selections = merge_selections(choice_selections, effective_selections)
                self.collect(
                    choice_prims, path, file, target_path, merged_selections, active_stack,
                    choice_refs, choice_variants, choice_local, variant_defs, variant_checks, deps
                )
                for opinions in (choice_refs, choice_variants, choice_local):
                    merge(variants, opinions)

            props = {p.name: p for p in prim.items if isinstance(p, Property)}
            merge(local, {path: StagePrim(prim.specifier == "def", prim.type_name, props)})
            self.collect(
                [p for p in prim.items if isinstance(p, Prim)],
                path, file, target_path, effective_selections, active_stack,
                refs, variants, local, variant_defs, variant_checks, deps
            )

    def compose_target(self, file, target_path="", selection_overrides=None, active_stack=(), ref_loc=None):
        overrides = {
            p: dict(s)
            for p, s in (selection_overrides or {}).items()
            if path_overlaps(p, target_path)
        }
        frozen_overrides = tuple(
            (p, tuple(sorted((k, v[0]) for k, v in s.items())))
            for p, s in sorted(overrides.items())
        )
        key = (file, target_path, frozen_overrides)
        if key in self.cache:
            cached_stage, cached_vdefs, cached_vchecks, cached_deps = self.cache[key]
            for dep_file, dep_path in cached_deps:
                self.check_cycle(dep_file, dep_path, active_stack, ref_loc)
            return cached_stage, cached_vdefs, cached_vchecks, cached_deps

        stack_selections = {}
        self.collect_stack_selections(file, target_path, stack_selections)
        effective_selections = merge_selections(stack_selections, overrides)

        layer = self.layers[file]
        stage, variant_defs, variant_checks, deps = {}, {}, [], set()
        for asset, _ in reversed(layer.sublayers):
            sub_file = (file.parent / asset).resolve()
            sub_stage, sub_vdefs, sub_vchecks, sub_deps = self.compose_target(
                sub_file, target_path, effective_selections, active_stack, ref_loc
            )
            merge(stage, sub_stage)
            merge_variant_defs(variant_defs, sub_vdefs)
            variant_checks.extend(sub_vchecks)
            deps.update(sub_deps)

        refs, variants, local = {}, {}, {}
        self.collect(
            layer.prims, "", file, target_path, effective_selections, active_stack,
            refs, variants, local, variant_defs, variant_checks, deps
        )
        for opinions in (refs, variants, local):
            merge(stage, opinions)

        result = (stage, variant_defs, variant_checks, deps)
        self.cache[key] = result
        return result

    def validate_reference(self, file, prim_path, asset, target_path, loc):
        source_file = (file.parent / asset).resolve()
        source = target_path or self.default_prim_path(source_file, loc)
        deps = set()
        self.import_reference(source_file, source, loc, prim_path, {}, ((file, prim_path),), deps)

    def validate_variant_checks(self, variant_defs, variant_checks):
        for path, meta in variant_checks:
            avail = variant_defs.get(path, {})
            if meta.kind == "variantSets":
                for name in meta.value:
                    if name not in avail:
                        raise CompileError("SEM008", meta.loc, f"unknown variant set '{name}'")
            elif meta.kind == "variants":
                for type_name, name, choice, loc in meta.value:
                    if type_name != "string" or name not in avail:
                        raise CompileError("SEM008", loc, f"invalid selection for variant set '{name}'")
                    if choice not in avail[name]:
                        raise CompileError("SEM009", loc, f"unknown variant '{choice}' in set '{name}'")

    def compose(self, file):
        """PrismUSD의 단순화된 Strength 순서에 따라 약한 의견부터 합친다."""
        stage, variant_defs, variant_checks, _ = self.compose_target(file, "", {}, ())
        self.validate_variant_checks(variant_defs, variant_checks)
        return stage


def as_json_data(stage):
    """AST의 개별 의견 대신 최종 선택된 Property만 출력한다."""
    return {
        path: {
            "type": node.type_name,
            "attributes": {
                name: {"type": p.type_name, "value": p.value}
                for name, p in sorted(node.properties.items()) if p.type_name != "rel"
            },
            "relationships": {
                name: p.value for name, p in sorted(node.properties.items())
                if p.type_name == "rel"
            },
        }
        for path, node in sorted(stage.items())
    }
