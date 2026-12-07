# 각 파일에 작성된 정보를 보존하는 AST 자료구조다.
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from errors import Location


@dataclass
class Property:
    type_name: str  # rel은 일반 Attribute 대신 경로를 값으로 가진다.
    name: str
    value: Any
    loc: Location


@dataclass
class Metadata:
    kind: str
    value: Any
    loc: Location


@dataclass
class Variant:
    name: str
    items: list
    loc: Location


@dataclass
class VariantSet:
    name: str
    choices: list[Variant]
    loc: Location


@dataclass
class Prim:
    specifier: str
    type_name: str | None
    name: str
    loc: Location
    metadata: list[Metadata] = field(default_factory=list)
    items: list = field(default_factory=list)


@dataclass
class Layer:
    file: Path
    sublayers: list[tuple[str, Location]]
    prims: list[Prim]
    metadata: list[Metadata] = field(default_factory=list)
