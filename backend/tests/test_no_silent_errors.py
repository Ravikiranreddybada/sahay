"""A broad ``except`` may not hide an error: it raises, logs, counts, records it, or says why in a comment."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "sahay"
BROAD = {"Exception", "BaseException"}
BARE_MARKS = {"noqa", "noqa: BLE001"}


def catches_all(handler: ast.ExceptHandler) -> bool:
    return handler.type is None or any(isinstance(n, ast.Name) and n.id in BROAD for n in ast.walk(handler.type))


def leaves_a_mark(handler: ast.ExceptHandler) -> bool:
    for node in ast.walk(ast.Module(body=handler.body, type_ignores=[])):
        if isinstance(node, ast.Raise):
            return True
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr == "inc" or (isinstance(node.func.value, ast.Name) and node.func.value.id == "log"):
                return True
        if handler.name and isinstance(node, ast.Name) and node.id == handler.name:
            return True  # the error itself is passed on
    return False


def has_reason(line: str) -> bool:
    comment = line.partition("#")[2].strip()
    return bool(comment) and comment not in BARE_MARKS


def silent(path: Path) -> list[str]:
    text = path.read_text()
    lines = text.splitlines()
    return [f"{path.relative_to(ROOT)}:{n.lineno}" for n in ast.walk(ast.parse(text))
            if isinstance(n, ast.ExceptHandler) and catches_all(n) and not leaves_a_mark(n) and not has_reason(lines[n.lineno - 1])]


def test_no_broad_except_hides_an_error():
    assert [hit for path in sorted(ROOT.rglob("*.py")) for hit in silent(path)] == []


def test_the_check_finds_a_silent_block():
    handler = ast.parse("try:\n    x()\nexcept Exception:\n    pass").body[0].handlers[0]
    assert catches_all(handler) and not leaves_a_mark(handler)
