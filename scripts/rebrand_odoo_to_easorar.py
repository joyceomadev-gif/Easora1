#!/usr/bin/env python3
"""
Safe find-and-replace rebranding script: Odoo -> Easorar.

Defaults to --dry-run (prints planned changes without modifying files).
Pass --apply to write changes to disk.

Examples:
    python scripts/rebrand_odoo_to_easorar.py vendor/odoo/addons/web
    python scripts/rebrand_odoo_to_easorar.py vendor/odoo/addons/mail --apply
    python scripts/rebrand_odoo_to_easorar.py vendor/odoo --include-po --apply
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

SKIP_DIRS = {
    ".git",
    "__pycache__",
    "node_modules",
    ".venv",
    "venv",
    "tests",
    "doc",
}

SKIP_FILES = {
    "LICENSE",
    "COPYRIGHT",
    "CONTRIBUTING.md",
    "SECURITY.md",
    "CLA",
    ".weblate.json",
    "rebrand_odoo_to_easorar.py",
}

DEFAULT_EXTENSIONS = {
    ".py",
    ".js",
    ".xml",
    ".html",
    ".qweb",
    ".csv",
    ".md",
    ".yml",
    ".yaml",
    ".conf",
    ".txt",
}

# Lines matching these patterns are skipped so core imports, XML schemas,
# runtime globals, and copyright headers are never broken.
PROTECTED_LINE_PATTERNS = [
    re.compile(r"^\s*(from|import)\s+odoo\b"),
    re.compile(r"Part of Odoo\.\s*See LICENSE", re.IGNORECASE),
    re.compile(r"@odoo/owl\b"),
    re.compile(r"@odoo-module\b"),
    re.compile(r"\bodoo\.(addons|exceptions|fields|models|api|http|tools|service|modules|sql_db|release)\b"),
    re.compile(r"\bodoo\.__session_info__\b"),
    re.compile(r"\bwindow\.odoo\b"),
    re.compile(r"\bvar\s+odoo\s*=\s*\{"),
    re.compile(r"</?odoo(\s|>)"),
    re.compile(r"\bodoobot_state\b"),
    re.compile(r"\bOdooError\b|\bOdooBot\b\s*=\s*"),
    re.compile(r"\bodoo\.com/CLA\b", re.IGNORECASE),
    re.compile(r"\bgithub\.com/odoo/odoo\b", re.IGNORECASE),
    re.compile(r"@http\.route\(\['/odoo"),
]

# Ordered phrase replacements (most specific first)
REPLACEMENTS = [
    (re.compile(r"https?://(?:www\.)?odoo\.com/privacy\b", re.IGNORECASE), "https://jetsoft.com"),
    (re.compile(r"https?://(?:www\.)?odoo\.com/documentation[^\s\"'<>]*", re.IGNORECASE), "https://jetsoft.com"),
    (re.compile(r"https?://(?:www\.)?odoo\.com/support[^\s\"'<>]*", re.IGNORECASE), "https://jetsoft.com"),
    (re.compile(r"https?://accounts\.odoo\.com[^\s\"'<>]*", re.IGNORECASE), "https://jetsoft.com"),
    (re.compile(r"https?://(?:www\.)?odoo\.com[^\s\"'<>]*", re.IGNORECASE), "https://jetsoft.com"),
    (re.compile(r"odoobot@example\.com", re.IGNORECASE), "easorarbot@easorar.com"),
    (re.compile(r"\bPowered by Odoo\b"), "Powered by Jetsoft"),
    (re.compile(r"\bOdooBot\b"), "EasorarBot"),
    (re.compile(r"\bOdoo's\b"), "Easorar's"),
    (re.compile(r"\bODOO\b"), "EASORAR"),
    (re.compile(r"\bOdoo\b"), "Easorar"),
    # Route prefix replacements when clearly used as URL paths
    (re.compile(r"""(?<=['"`])/odoo(?=/|\?|['"`]|$)"""), "/easorar"),
]


def is_protected_line(line: str) -> bool:
    return any(pat.search(line) for pat in PROTECTED_LINE_PATTERNS)


def transform_content(text: str) -> tuple[str, int]:
    total = 0
    out_lines: list[str] = []
    for line in text.splitlines(keepends=True):
        if is_protected_line(line):
            out_lines.append(line)
            continue
        new_line = line
        for pattern, repl in REPLACEMENTS:
            new_line, count = pattern.subn(repl, new_line)
            total += count
        out_lines.append(new_line)
    return "".join(out_lines), total


def iter_files(root: Path, extensions: set[str]):
    if root.is_file():
        if root.name not in SKIP_FILES and root.suffix.lower() in extensions:
            yield root
        return
    for dirpath, dirnames, filenames in os.walk(root):
        rel_parts = Path(dirpath).parts
        is_in_static = "static" in rel_parts
        dirnames[:] = [
            d
            for d in dirnames
            if d not in SKIP_DIRS and not (is_in_static and d == "lib")
        ]
        for fname in filenames:
            if fname in SKIP_FILES:
                continue
            fpath = Path(dirpath) / fname
            if fpath.suffix.lower() in extensions:
                yield fpath


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Safely rebrand user-facing Odoo references to Easorar."
    )
    parser.add_argument("paths", nargs="+", help="Files or directories to scan.")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write changes to files (default is dry-run).",
    )
    parser.add_argument(
        "--include-po",
        action="store_true",
        help="Also scan .po/.pot translation files.",
    )
    parser.add_argument(
        "--max-files",
        type=int,
        default=50,
        help="Maximum number of changed files to print (default: 50).",
    )
    args = parser.parse_args()

    extensions = set(DEFAULT_EXTENSIONS)
    if args.include_po:
        extensions.update({".po", ".pot"})

    mode = "APPLY" if args.apply else "DRY-RUN"
    files_changed = 0
    total_replacements = 0
    printed = 0

    for raw_path in args.paths:
        root = Path(raw_path)
        if not root.exists():
            print(f"[WARN] Path not found: {root}", file=sys.stderr)
            continue
        for fpath in iter_files(root, extensions):
            try:
                content = fpath.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue

            new_content, count = transform_content(content)
            if count == 0:
                continue

            files_changed += 1
            total_replacements += count
            if printed < args.max_files:
                print(f"[{mode}] {fpath} ({count} replacements)")
                printed += 1

            if args.apply:
                fpath.write_text(new_content, encoding="utf-8")

    if files_changed > args.max_files:
        print(f"... and {files_changed - args.max_files} more files.")
    print(f"\nSummary ({mode}): {total_replacements} replacements across {files_changed} files.")
    if not args.apply and files_changed > 0:
        print("Re-run with --apply to write these changes.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
