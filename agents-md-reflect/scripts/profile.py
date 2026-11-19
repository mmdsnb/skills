#!/usr/bin/env python3
"""Summarize a project's structure and artifacts for intent inference (read-only)."""

import argparse
import json
import os
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv", "env",
    "dist", "build", ".next", ".nuxt", ".cache", ".idea", ".vscode", "target",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", "coverage", ".angular",
    ".qoder", ".claude", ".codex",
}
ARTIFACT_EXTS = {
    ".html", ".htm", ".md", ".pdf", ".png", ".jpg", ".jpeg", ".svg",
    ".ipynb", ".docx", ".pptx", ".xlsx", ".mmd",
}
MARKERS = (
    "package.json", "pyproject.toml", "setup.py", "Cargo.toml", "go.mod",
    "requirements.txt", "Makefile", "docker-compose.yml", "Dockerfile",
)
MAX_DEPTH = 4
MAX_FILES = 20000


def fmt_date(ts):
    try:
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%d")
    except (OSError, OverflowError, ValueError):
        return ""


def empty_top():
    return {"files": 0, "exts": Counter(), "newest": 0.0, "newest_path": ""}


def scan(project: Path):
    top_stats = {}
    artifacts = []
    files = 0
    for root, dirs, names in os.walk(project):
        rel = Path(root).relative_to(project)
        if len(rel.parts) >= MAX_DEPTH:
            dirs[:] = []
        dirs[:] = sorted(name for name in dirs if name not in SKIP_DIRS)
        top = rel.parts[0] if rel.parts else None
        for name in names:
            path = Path(root) / name
            ext = path.suffix.lower()
            files += 1
            if top is None:
                continue
            entry = top_stats.setdefault(top, empty_top())
            entry["files"] += 1
            entry["exts"][ext[1:] if ext else "<none>"] += 1
            if ext not in ARTIFACT_EXTS:
                continue
            try:
                mtime = path.stat().st_mtime
            except OSError:
                continue
            rel_path = path.relative_to(project).as_posix()
            artifacts.append((mtime, rel_path, ext))
            if mtime > entry["newest"]:
                entry["newest"], entry["newest_path"] = mtime, rel_path
        if files >= MAX_FILES:
            break
    return top_stats, artifacts, files


def profile(project: Path):
    top_stats, artifacts, files = scan(project)
    for child in sorted(project.iterdir()):
        if child.is_dir() and child.name not in SKIP_DIRS:
            top_stats.setdefault(child.name, empty_top())

    dirs = []
    for name, entry in sorted(top_stats.items()):
        dirs.append({
            "name": name,
            "files": entry["files"],
            "exts": dict(entry["exts"].most_common(6)),
            "newest_artifact": {
                "path": entry["newest_path"],
                "date": fmt_date(entry["newest"]),
            } if entry["newest_path"] else None,
        })

    root_entries = sorted(project.iterdir(), key=lambda item: item.name)
    root_files = [item.name for item in root_entries if item.is_file()]
    by_ext = Counter(ext[1:] for _, _, ext in artifacts)
    newest = [
        {"path": rel_path, "ext": ext.lstrip("."), "date": fmt_date(mtime)}
        for mtime, rel_path, ext in sorted(artifacts, key=lambda item: -item[0])[:15]
    ]

    agents_md = {"exists": False, "lines": 0}
    agents_path = project / "AGENTS.md"
    if agents_path.is_file():
        try:
            agents_md = {"exists": True, "lines": len(agents_path.read_text(encoding="utf-8").splitlines())}
        except (OSError, UnicodeDecodeError):
            agents_md = {"exists": True, "lines": 0}

    return {
        "ok": True,
        "project": str(project),
        "files": files,
        "top_dirs": dirs,
        "root_files": root_files[:40],
        "markers": [name for name in MARKERS if (project / name).exists()],
        "artifacts": {"count": len(artifacts), "by_ext": dict(by_ext.most_common()), "newest": newest},
        "agents_md": agents_md,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="汇总项目的目录结构与产出物，供推断项目用途")
    parser.add_argument("--project", default=".", help="项目目录，默认当前目录")
    args = parser.parse_args(argv)

    project = Path(args.project).expanduser().resolve()
    if not project.is_dir():
        print(json.dumps({"ok": False, "error": f"项目目录不存在: {project}"}, ensure_ascii=False))
        return 2
    try:
        data = profile(project)
    except OSError as error:
        print(json.dumps({"ok": False, "error": f"读取失败: {error}"}, ensure_ascii=False))
        return 1
    print(json.dumps(data, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
