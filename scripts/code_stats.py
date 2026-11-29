"""源代码规模统计（开发工具，不属于交付程序本体）。

按模块统计文件数、总行数、空行/注释行与有效代码行。
统计范围只包含手写源代码，不包含 ``.git``、数据库文件、缓存与文档。

用法::

    python scripts/code_stats.py
    python scripts/code_stats.py --details
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", "data", "__pycache__", ".pytest_cache", ".mypy_cache"}
SUFFIXES = {".py", ".js", ".css", ".html"}

_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.S)
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.S)


def classify(relative: Path) -> str:
    parts = relative.parts
    if len(parts) == 1 and parts[0] == "main.py":
        return "入口 main.py"
    if parts[0] == "frontend" and len(parts) > 2 and parts[1] == "web":
        return "Web 前端 frontend/web/"
    return {
        "backend": "后端 backend/",
        "shared": "共享领域 shared/",
        "frontend": "Python 客户端 frontend/",
        "tests": "单元测试 tests/",
        "scripts": "开发脚本 scripts/",
    }.get(parts[0], "其他")


def code_line_count(path: Path, text: str) -> int:
    suffix = path.suffix
    if suffix == ".py":
        lines = [
            line
            for line in text.splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        ]
        return len(lines)
    if suffix == ".js":
        stripped = _BLOCK_COMMENT.sub("", text)
        lines = [
            line
            for line in stripped.splitlines()
            if line.strip() and not line.lstrip().startswith("//")
        ]
        return len(lines)
    if suffix == ".css":
        stripped = _BLOCK_COMMENT.sub("", text)
        return len([line for line in stripped.splitlines() if line.strip()])
    if suffix == ".html":
        stripped = _HTML_COMMENT.sub("", text)
        return len([line for line in stripped.splitlines() if line.strip()])
    return 0


def iter_source_files() -> list[Path]:
    files: list[Path] = []
    for path in ROOT.rglob("*"):
        if not path.is_file() or path.suffix not in SUFFIXES:
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        files.append(path)
    return sorted(files)


def main() -> int:
    show_details = "--details" in sys.argv[1:]
    files = iter_source_files()
    stats: dict[str, dict[str, int]] = {}

    for path in files:
        relative = path.relative_to(ROOT)
        category = classify(relative)
        text = path.read_text(encoding="utf-8")
        entry = stats.setdefault(
            category, {"files": 0, "lines": 0, "blank": 0, "code": 0}
        )
        entry["files"] += 1
        entry["lines"] += len(text.splitlines())
        entry["blank"] += len(
            [line for line in text.splitlines() if not line.strip()]
        )
        entry["code"] += code_line_count(path, text)
        if show_details:
            print(
                f"  {relative.as_posix():<52}"
                f"{len(text.splitlines()):>7}{code_line_count(path, text):>8}"
            )

    order = [
        "后端 backend/",
        "共享领域 shared/",
        "Python 客户端 frontend/",
        "Web 前端 frontend/web/",
        "入口 main.py",
        "单元测试 tests/",
        "开发脚本 scripts/",
    ]
    order.extend(name for name in stats if name not in order)

    header = f"{'模块':<28}{'文件':>6}{'总行数':>9}{'空行':>8}{'代码行':>9}"
    print(header)
    print("-" * 62)
    totals = {"files": 0, "lines": 0, "blank": 0, "code": 0}
    for name in order:
        if name not in stats:
            continue
        entry = stats[name]
        print(
            f"{name:<28}{entry['files']:>6}{entry['lines']:>9}"
            f"{entry['blank']:>8}{entry['code']:>9}"
        )
        for key in totals:
            totals[key] += entry[key]
    print("-" * 62)
    print(
        f"{'合计':<28}{totals['files']:>6}{totals['lines']:>9}"
        f"{totals['blank']:>8}{totals['code']:>9}"
    )
    python_categories = (
        "后端 backend/",
        "共享领域 shared/",
        "Python 客户端 frontend/",
        "入口 main.py",
        "单元测试 tests/",
        "开发脚本 scripts/",
    )
    python_code = sum(
        entry["code"] for name, entry in stats.items() if name in python_categories
    )
    print()
    print("说明：代码行 = 非空行 - 整行注释；文档字符串按代码行计算。")
    print(f"其中 Python 代码行：{python_code}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
