# Stage IR을 외부 의존성이 없는 USDA 텍스트로 변환한다.
import json


def format_value(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=True)
    if isinstance(value, tuple):
        return "(" + ", ".join(map(format_value, value)) + ")"
    if isinstance(value, list):
        return "[" + ", ".join(map(format_value, value)) + "]"
    return str(value)


def emit(stage):
    """절대 경로에서 부모-자식 관계를 복원하여 def 트리를 출력한다."""
    children = {}
    for path in sorted(stage):
        parent = path.rsplit("/", 1)[0]
        children.setdefault(parent, []).append(path)
    lines = ["#usda 1.0", ""]

    def write(path, depth):
        node = stage[path]
        name = path.rsplit("/", 1)[-1]
        indent = "    " * depth
        lines.append(f'{indent}def {node.type_name} "{name}" {{')
        for prop in sorted(node.properties.values(), key=lambda p: p.name):
            value = f"<{prop.value}>" if prop.type_name == "rel" else format_value(prop.value)
            lines.append(f"{indent}    {prop.type_name} {prop.name} = {value}")
        for child in children.get(path, []):
            write(child, depth + 1)
        lines.append(indent + "}")

    for path in children.get("", []):
        write(path, 0)
    return "\n".join(lines).rstrip()
