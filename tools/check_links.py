#!/usr/bin/env python3
"""Fail when a relative Markdown/HTML link in the repository does not resolve."""
# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import re
import subprocess
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {
    ".git",
    ".work",
    ".builddeps",
    ".buildtmp",
    "build",
    "dist",
    "node_modules",
    "__pycache__",
    "data",
    "release",
    "_internal",
}
MARKDOWN_LINK = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
HTML_LINK = re.compile(r"""(?:href|src)\s*=\s*["']([^"']+)["']""", re.IGNORECASE)
FENCED_CODE = re.compile(r"```.*?```", re.DOTALL)
INLINE_CODE = re.compile(r"`[^`\n]*`")


def markdown_files() -> list[Path]:
    try:
        completed = subprocess.run(
            ["git", "ls-files", "-z", "--", "*.md"],
            cwd=ROOT,
            capture_output=True,
            check=True,
            timeout=20,
        )
        names = [item for item in completed.stdout.decode("utf-8", "replace").split("\0") if item]
        if names:
            return [ROOT / name for name in names]
    except (OSError, subprocess.SubprocessError):
        pass
    found: list[Path] = []
    for path in ROOT.rglob("*.md"):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        found.append(path)
    return sorted(found)


def relative_target(raw: str) -> str | None:
    target = raw.strip().strip("<>")
    if not target:
        return None
    lowered = target.lower()
    if lowered.startswith(("#", "http://", "https://", "mailto:", "tel:", "data:", "javascript:")):
        return None
    target = target.split("#", 1)[0].strip()
    if not target:
        return None
    return urllib.parse.unquote(target)


def broken_links() -> tuple[int, list[str]]:
    checked = 0
    broken: list[str] = []
    for path in markdown_files():
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        text = FENCED_CODE.sub("", text)
        text = INLINE_CODE.sub("", text)
        relative = path.relative_to(ROOT).as_posix()
        for pattern in (MARKDOWN_LINK, HTML_LINK):
            for match in pattern.finditer(text):
                target = relative_target(match.group(1))
                if target is None:
                    continue
                checked += 1
                candidate = (path.parent / target).resolve()
                try:
                    candidate.relative_to(ROOT.resolve())
                except ValueError:
                    broken.append(f"{relative}: link escapes the repository: {target}")
                    continue
                if not candidate.exists():
                    broken.append(f"{relative}: missing target: {target}")
    return checked, broken


def main() -> int:
    checked, broken = broken_links()
    if broken:
        print(f"Found {len(broken)} broken relative link(s) after checking {checked}:", file=sys.stderr)
        for item in broken:
            print(" -", item, file=sys.stderr)
        return 1
    print(f"Links OK: {checked} relative links checked in {len(markdown_files())} Markdown files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
