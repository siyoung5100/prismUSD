# 명령행 인터페이스: 요청된 컴파일 단계까지 실행하고 결과만 출력한다.
import argparse
import json
import sys
from pathlib import Path
from errors import CompileError
from lexer import tokenize, format_tokens
from parser import parse, format_ast
from semantic import read_source, validate_layers, check_reference_targets, check_resolved
from ir import Composer, prune, as_json_data
from codegen import emit


def run(phase, file):
    if phase == "lex":
        return format_tokens(tokenize(read_source(file), file))
    if phase == "parse":
        return format_ast(parse(read_source(file), file))

    layers = validate_layers(file)
    # 최종 경로 검사는 Composition 결과가 필요하므로 sema에서도 IR을 구성한다.
    composer = Composer(layers)
    check_reference_targets(layers, composer)
    stage = prune(composer.compose(file))
    check_resolved(stage)
    if phase == "sema":
        return f"OK: {len(layers)} layer(s), {len(stage)} defined prim(s)"
    if phase == "ir":
        return json.dumps(as_json_data(stage), indent=2, ensure_ascii=True, allow_nan=False)
    return emit(stage, layers[file])


def main():
    parser = argparse.ArgumentParser(description="PrismUSD compiler")
    parser.add_argument("--phase", required=True, choices=("lex", "parse", "sema", "ir", "codegen"))
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    try:
        print(run(args.phase, args.file.resolve()))
        return 0
    except CompileError as exc:
        print(exc, file=sys.stderr)
        return 2
    except Exception as exc:
        # 내부 오류는 잘못된 입력과 구분하되 Traceback으로 출력하지 않는다.
        print(f"internal compiler error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
