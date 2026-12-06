# 입력 오류의 위치와 메시지를 공통 형식으로 관리한다.
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Location:
    file: Path
    line: int = 1
    column: int = 1


class CompileError(Exception):
    def __init__(self, code, loc, message):
        self.code = code
        self.loc = loc
        self.message = message
        super().__init__(message)

    def __str__(self):
        diagnostic = (f"{self.loc.file}:{self.loc.line}:{self.loc.column}: "
                      f"error[{self.code}]: {self.message}")
        # 줄바꿈 등 출력 불가능한 문자를 이스케이프하여 항상 한 줄로 출력한다.
        return "".join(c if c.isprintable() else repr(c)[1:-1] for c in diagnostic)


class ParseErrors(CompileError):
    """복구 중 수집된 구문 오류를 기존 CLI 오류 처리로 전달한다."""
    def __init__(self, errors):
        first = errors[0]
        super().__init__(first.code, first.loc, first.message)
        self.errors = errors

    def __str__(self):
        return "\n".join(str(error) for error in self.errors)
