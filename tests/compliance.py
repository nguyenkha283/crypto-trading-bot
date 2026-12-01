"""Quét repo để bảo đảm không có code chạm vào XM hay tự động hóa trình duyệt/nền tảng giao dịch."""
import re
from pathlib import Path
from typing import List, NamedTuple

# Mẫu tên miền (không phân biệt hoa thường; có ranh giới nên `my.xml`, `abcxm.com` không khớp).
DOMAIN_PATTERNS = [
    r"(?<![a-z0-9])xm\.com(?![a-z0-9])",
    r"(?<![a-z0-9])xmglobal",
    r"(?<![a-z0-9])xmtrading",
    r"(?<![a-z0-9])my\.xm(?![a-z0-9])",
]

# Mẫu thư viện (regex có \b).
LIBRARY_PATTERNS = [
    r"\bselenium\b",
    r"\bplaywright\b",
    r"\bpyautogui\b",
    r"\bpuppeteer\b",
    r"\bpyppeteer\b",
    r"\bMetaTrader5\b",
    r"\bimport mt5\b",
    r"\bpymt5\b",
    r"\bmt5linux\b",
    r"\bmetaapi\b",
    r"\bpywinauto\b",
    r"\bwebdriver\b",
    r"\bbrowser[-_]use\b",
    r"\bundetected_chromedriver\b",
]

SKIP_DIRS = {".git", ".venv", "venv", "__pycache__"}
ALLOW_MARK = "compliance: allow"
_DOMAIN_RE = [(p, re.compile(p, re.I)) for p in DOMAIN_PATTERNS]
_LIBRARY_RE = [(p, re.compile(p, re.I)) for p in LIBRARY_PATTERNS]


class Violation(NamedTuple):
    file: Path
    line: int
    pattern: str

    def __str__(self) -> str:
        return f"{self.file}:{self.line}: {self.pattern}"


def scan(root: Path) -> List[Violation]:
    root = Path(root)
    self_path = Path(__file__).resolve()
    found: List[Violation] = []
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root)
        if SKIP_DIRS & set(rel.parts[:-1]) or not path.is_file():
            continue
        if path.resolve() == self_path:
            continue
        try:
            data = path.read_bytes()
            if b"\0" in data:
                continue
            text = data.decode("utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        skip_lib = rel.parts[0] == "claude" or rel.as_posix() == ".claude/settings.json"
        is_md = path.suffix.lower() == ".md"
        regexes = list(_DOMAIN_RE) + ([] if skip_lib else _LIBRARY_RE)
        for n, line in enumerate(text.splitlines(), 1):
            if is_md and ALLOW_MARK in line:
                continue
            for pat, rx in regexes:
                if rx.search(line):
                    found.append(Violation(rel, n, pat))
    return found
