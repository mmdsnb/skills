#!/usr/bin/env python3
"""Extract human prompts from qoder / opencode session history (read-only)."""

import argparse
import json
import re
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

SKIP_PREFIXES = (
    "This session is being continued",
    "Output token limit hit",
    "[SYSTEM NOTIFICATION",
    "[Request interrupted",
    "[Image #",
    "Base directory for this skill",
    "<command-name>",
    "<local-command",
)


class ArgError(Exception):
    pass


def slug(project: Path) -> str:
    text = str(project)
    for char in ("/", "\\", "."):
        text = text.replace(char, "-")
    return text


def local_ts(value):
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(value / 1000).strftime("%Y-%m-%d %H:%M")
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return dt.astimezone().strftime("%Y-%m-%d %H:%M")
    except (ValueError, OSError, OverflowError):
        return str(value)


def epoch_of(value) -> float:
    try:
        if isinstance(value, (int, float)):
            return float(value) / 1000
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except (ValueError, OSError, OverflowError):
        return 0.0


def clean(text: str) -> str:
    text = text.strip()
    if not text or any(text.startswith(prefix) for prefix in SKIP_PREFIXES):
        return ""
    return text


def message_text(message):
    content = (message or {}).get("content")
    if isinstance(content, str):
        yield content
    elif isinstance(content, list):
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                yield block.get("text", "")


def qoder_rows(session_dir: Path, project_label: str, label_from_cwd: bool = False):
    rows = []
    for session_file in sorted(session_dir.glob("*.jsonl")):
        with session_file.open(encoding="utf-8") as handle:
            for line in handle:
                try:
                    data = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if data.get("type") != "user" or data.get("isSidechain"):
                    continue
                # origin 记录输入通道：human=本地终端，bridge=手机/远程控制，无 origin=工具结果与注入
                if (data.get("origin") or {}).get("kind") not in ("human", "bridge"):
                    continue
                text = clean((data.get("humanInput") or {}).get("text") or "")
                if not text:
                    text = clean("\n".join(message_text(data.get("message"))))
                if text:
                    cwd = (data.get("cwd") or "").rstrip("/\\")
                    rows.append({
                        "source": "qoder",
                        "project": (Path(cwd).name or project_label) if label_from_cwd and cwd else project_label,
                        "project_path": cwd or str(project_label),
                        "session": session_file.stem,
                        "ts": data.get("timestamp", ""),
                        "epoch": epoch_of(data.get("timestamp", "")),
                        "text": text,
                    })
    return rows


def qoder_messages(project: Path, qoder_home: Path):
    base = qoder_home / "projects" / slug(project)
    if not base.is_dir():
        return []
    return qoder_rows(base, str(project))


def personal_messages(qoder_home: Path):
    base = qoder_home / "projects"
    if not base.is_dir():
        return []
    rows = []
    for session_dir in sorted(item for item in base.iterdir() if item.is_dir()):
        rows += qoder_rows(session_dir, session_dir.name, label_from_cwd=True)
    return rows


def opencode_messages(project: Path, db_path: Path):
    if not db_path.is_file():
        return []
    uri = f"file:{db_path}?mode=ro"
    try:
        conn = sqlite3.connect(uri, uri=True, timeout=10)
    except sqlite3.Error:
        return []
    try:
        rows = conn.execute(
            """
            SELECT s.id, m.time_created, m.data
            FROM session s
            JOIN session_message m ON m.session_id = s.id
            WHERE s.directory IN (?, ?)
              AND (s.parent_id IS NULL OR s.parent_id = '')
              AND m.type = 'user'
            ORDER BY s.time_created, m.seq
            """,
            (str(project), str(project) + "/"),
        ).fetchall()
    except sqlite3.Error:
        return []
    finally:
        conn.close()

    out = []
    for session_id, created, raw in rows:
        try:
            data = json.loads(raw)
        except (TypeError, json.JSONDecodeError):
            continue
        text = clean(data.get("text") or "")
        if text:
            out.append({
                "source": "opencode",
                "session": session_id,
                "ts": created,
                "epoch": epoch_of(created),
                "text": text,
            })
    return out


def dedup(messages):
    seen = {}
    order = []
    for item in messages:
        key = re.sub(r"\s+", " ", item["text"]).strip()
        if key in seen:
            seen[key]["repeats"] += 1
            continue
        entry = dict(item, repeats=1)
        seen[key] = entry
        order.append(entry)
    return order


def cross_project_patterns(messages, min_chars=6):
    groups = {}
    for item in messages:
        text = re.sub(r"\s+", " ", item["text"]).strip()
        if len(text) < min_chars:
            continue
        name = item.get("project") or "?"
        path = item.get("project_path") or name
        entry = groups.setdefault(text, {
            "text": text, "count": 0, "projects": {}, "paths": {},
            "first": item["ts"], "last": item["ts"], "first_epoch": item["epoch"], "last_epoch": item["epoch"],
        })
        entry["count"] += 1
        entry["projects"][name] = entry["projects"].get(name, 0) + 1
        entry["paths"][path] = name
        if item["epoch"] < entry["first_epoch"]:
            entry["first"], entry["first_epoch"] = item["ts"], item["epoch"]
        if item["epoch"] > entry["last_epoch"]:
            entry["last"], entry["last_epoch"] = item["ts"], item["epoch"]
    patterns = [entry for entry in groups.values() if len(entry["paths"]) >= 2]
    patterns.sort(key=lambda entry: (-len(entry["paths"]), -entry["count"], entry["text"]))
    for entry in patterns:
        entry.pop("paths")
        entry.pop("first_epoch")
        entry.pop("last_epoch")
    return patterns


def digest(messages, project, max_chars):
    lines = [f"project: {project}", f"prompts: {len(messages)}", ""]
    for index, item in enumerate(messages, 1):
        flat = re.sub(r"\s+", " ", item["text"]).strip()
        if len(flat) > max_chars:
            flat = flat[:max_chars] + "…"
        tag = item["source"]
        if item["repeats"] > 1:
            tag += f" x{item['repeats']}"
        lines.append(f"#{index} [{local_ts(item['ts'])}|{tag}] {flat}")
    return "\n".join(lines)


def pattern_digest(patterns, stats, limit=40):
    lines = [
        "scope: personal",
        f"projects: {stats['projects']} prompts: {stats['prompts']} patterns: {len(patterns)}",
        "",
    ]
    for index, entry in enumerate(patterns[:limit], 1):
        projects = ", ".join(
            f"{name} x{count}"
            for name, count in sorted(entry["projects"].items(), key=lambda kv: (-kv[1], kv[0]))
        )
        lines.append(
            f"#{index} [x{entry['count']} | {len(entry['projects'])} 个项目] {entry['text']}"
            f" | {projects} | {local_ts(entry['first'])} → {local_ts(entry['last'])}"
        )
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description="提取 qoder / opencode 历史会话中的用户原话")
    parser.add_argument("--project", default=".", help="项目目录，默认当前目录")
    parser.add_argument("--scope", choices=["project", "personal"], default="project",
                        help="project=只取本项目会话；personal=扫描全部 qoder 项目，找跨项目字面重复的句子")
    parser.add_argument("--source", choices=["auto", "qoder", "opencode", "all"], default="auto")
    parser.add_argument("--days", type=int, default=0, help="只取最近 N 天，0 为全部")
    parser.add_argument("--qoder-home", default=str(Path.home() / ".qoder"))
    parser.add_argument("--opencode-db", default=str(Path.home() / ".local/share/opencode/opencode.db"))
    parser.add_argument("--json", action="store_true", help="输出 JSON，默认输出可读摘要")
    parser.add_argument("--out", help="写入文件而不是 stdout")
    parser.add_argument("--max-chars", type=int, default=400)
    args = parser.parse_args(argv)

    if args.days < 0:
        print(json.dumps({"ok": False, "error": "--days 不能为负数"}, ensure_ascii=False))
        return 2
    project = Path(args.project).expanduser().resolve()
    if args.scope == "project" and not project.is_dir():
        print(json.dumps({"ok": False, "error": f"项目目录不存在: {project}"}, ensure_ascii=False))
        return 2

    if args.scope == "personal":
        messages = personal_messages(Path(args.qoder_home).expanduser())
        if not messages:
            print(json.dumps({"ok": False, "error": "没有找到任何 qoder 历史会话"}, ensure_ascii=False))
            return 1
        if args.days:
            cutoff = datetime.now().timestamp() - args.days * 86400
            messages = [item for item in messages if not item["epoch"] or item["epoch"] >= cutoff]
        messages.sort(key=lambda item: item["epoch"])
        patterns = cross_project_patterns(messages)
        stats = {
            "projects": len({item.get("project_path") for item in messages}),
            "prompts": len(messages),
            "patterns": len(patterns),
        }
        if args.json:
            body = json.dumps({"ok": True, "scope": "personal", "stats": stats, "patterns": patterns},
                              ensure_ascii=False, indent=2)
        else:
            body = pattern_digest(patterns, stats)
        if args.out:
            Path(args.out).expanduser().write_text(body, encoding="utf-8")
            print(json.dumps({"ok": True, "out": args.out, **stats}, ensure_ascii=False))
        else:
            print(body)
        return 0

    use_qoder = args.source in ("auto", "qoder", "all")
    use_opencode = args.source in ("auto", "opencode", "all")
    messages = []
    if use_qoder:
        messages += qoder_messages(project, Path(args.qoder_home).expanduser())
    if use_opencode:
        messages += opencode_messages(project, Path(args.opencode_db).expanduser())

    if not messages:
        print(json.dumps({
            "ok": False,
            "error": f"没有找到 {project} 的历史会话；qoder 与 opencode 均可指定 --source",
        }, ensure_ascii=False))
        return 1

    if args.days:
        cutoff = datetime.now().timestamp() - args.days * 86400
        messages = [item for item in messages if not item["epoch"] or item["epoch"] >= cutoff]

    messages.sort(key=lambda item: item["epoch"])
    unique = dedup(messages)
    for index, item in enumerate(unique, 1):
        item.pop("epoch", None)
        item["n"] = index
    stats = {
        "prompts": len(messages),
        "unique": len(unique),
        "duplicates": len(messages) - len(unique),
        "sessions": len({(item["source"], item["session"]) for item in messages}),
    }

    if args.json:
        body = json.dumps({
            "ok": True,
            "project": str(project),
            "stats": stats,
            "messages": unique,
        }, ensure_ascii=False, indent=2)
    else:
        body = digest(unique, project, args.max_chars)

    if args.out:
        Path(args.out).expanduser().write_text(body, encoding="utf-8")
        print(json.dumps({"ok": True, "out": args.out, **stats}, ensure_ascii=False))
    else:
        print(body)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
