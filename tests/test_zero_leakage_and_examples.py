"""Zero-leakage and runnable example verification tests for verbwire."""

from __future__ import annotations

import re
import subprocess  # nosec B404
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]

_FORBIDDEN_INTERNAL_TOKENS: tuple[str, ...] = (
    "".join(["tok", "qor"]),
    "".join(["syn", "tex"]),
    "".join(["q", "loom"]),
    "".join(["mem", "palace"]),
    "".join(["vue", ".gov"]),
    "".join(["gate", "0"]),
    "".join(["gate", "-0"]),
    "".join(["ccm_", "layer"]),
    "".join(["bwi", "-"]),
    "".join(["bwi_", "lineage"]),
    "".join(["proto-", "v49"]),
)

_PRIVATE_PATH_OR_SECRET_RE = re.compile(
    r"(?:/home/[a-z0-9._-]+/|/users/[a-z0-9._-]+/|[a-z]:\\users\\[a-z0-9._-]+\\"
    r"|gh[pousr]_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16})",
    re.IGNORECASE,
)


def _iter_repo_files() -> list[Path]:
    files: list[Path] = []
    for dir_name in ("src", "docs", "tests", "examples", "skills", ".github", "rust"):
        sub = _REPO_ROOT / dir_name
        if sub.is_dir():
            for path in sorted(sub.rglob("*")):
                if (
                    path.is_file()
                    and "__pycache__" not in path.parts
                    and "target" not in path.parts
                    and path.suffix != ".pyc"
                ):
                    files.append(path)
    for top_name in (
        "README.md",
        "SKILL.md",
        "pyproject.toml",
        "CHANGELOG.md",
        "CONTRIBUTING.md",
        "SECURITY.md",
        "LICENSE",
        "NOTICE",
        "MANIFEST.in",
        "Makefile",
        ".gitignore",
    ):
        top_path = _REPO_ROOT / top_name
        if top_path.is_file():
            files.append(top_path)
    return files


def test_zero_internal_token_leakage() -> None:
    repo_files = _iter_repo_files()
    assert repo_files, "Expected standalone repository files to scan"
    home_token = Path.home().as_posix().lower()
    violations: list[str] = []
    for path in repo_files:
        raw_text = path.read_text(encoding="utf-8", errors="replace")
        text = raw_text.lower()
        rel = path.relative_to(_REPO_ROOT)
        for token in _FORBIDDEN_INTERNAL_TOKENS:
            if token in text:
                violations.append(f"{rel} contains {token!r}")
        if home_token in text:
            violations.append(f"{rel} contains runtime home path")
        if _PRIVATE_PATH_OR_SECRET_RE.search(raw_text):
            violations.append(f"{rel} matches private path or secret pattern")
    assert not violations, "Internal leakage detected:\n" + "\n".join(violations)


def test_all_examples_execute_cleanly() -> None:
    examples = sorted((_REPO_ROOT / "examples").glob("*.py"))
    assert len(examples) >= 3
    for script in examples:
        proc = subprocess.run(  # nosec B603
            [sys.executable, str(script)],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=15.0,
            shell=False,
            check=False,
        )
        assert proc.returncode == 0, f"{script.name} failed: {proc.stderr}"
