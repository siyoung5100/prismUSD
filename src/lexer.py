# Lark의 기본 Lexer를 사용하여 토큰 종류, 원문, 위치를 출력한다.
from pathlib import Path
import json
from lark import Lark, UnexpectedCharacters
from errors import CompileError, Location

GRAMMAR = Lark.open(str(Path(__file__).with_name("grammar.lark")),
                    parser="lalr", lexer="basic", propagate_positions=True,
                    maybe_placeholders=False)


def tokenize(text, file):
    """Parser와 같은 토큰 정의를 사용하며 문법 검사는 하지 않는다."""
    try:
        tokens = list(GRAMMAR.lex(text))
    except UnexpectedCharacters as exc:
        raise CompileError("LEX001", Location(file, exc.line, exc.column),
                           f"invalid character {text[exc.pos_in_stream:exc.pos_in_stream+1]!r}") from None
    if not tokens:
        raise CompileError("LEX002", Location(file), "empty input")
    return tokens


def format_tokens(tokens):
    names = {"NAME": "IDENTIFIER", "_EQ": "EQUALS"}
    return "\n".join(f"{names.get(t.type, t.type.lstrip('_'))}\t"
                     f"{json.dumps(str(t), ensure_ascii=True)}\t{t.line}:{t.column}"
                     for t in tokens)
