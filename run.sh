#!/usr/bin/env bash
# 실행 위치와 관계없이 프로젝트의 main.py를 호출한다.
set -e
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "${PYTHON:-python3}" "$ROOT/src/main.py" "$@"
