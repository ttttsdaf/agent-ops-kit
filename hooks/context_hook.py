#!/usr/bin/env python3
"""Zero-bloat multi-host SessionStart workspace project navigator.

Instead of dumping all project documentation into every session's context window,
this hook injects a single compact pointer at SessionStart (only when inside the
configured workspace) and exposes `--search` and `--catalog` on-demand CLI queries.

Supported protocols:
- Codex CLI (`hook_event_name` -> `hookSpecificOutput.additionalContext`) [Live-verified on Windows]
- Antigravity (`hookEventName` / `workspacePaths` -> `injectSteps.systemMessage`) [Protocol-mapped, unit-tested]
- Claude Code (`hook_event_name` -> `hookSpecificOutput.additionalContext`) [Protocol-mapped, unit-tested]

Security:
- Rejects symlinks and Windows NTFS junctions (including intermediate directories)
- Caps file reads (`MAX_FILE_BYTES`) and stdin payload (`256KB`)
- Strips control characters and skips YAML frontmatter & fenced code blocks
- Supports instant kill-switch via `<script>.DISABLED` or `AGENT_OPS_HOOK_DISABLE_FILE`
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
DEFAULT_DISABLE_MARKER = Path(__file__).resolve().with_suffix(".DISABLED")
MAX_SEARCH_RESULTS = 5
MAX_FILE_BYTES = 256_000
DEFAULT_DOC_PATHS = (
    "README.md",
    "docs/STATUS.md",
    "STATUS.md",
    "HANDOFF.md",
    "docs/HANDOFF.md",
    "PROJECT_STATUS.md",
    "REPORT.md",
)
DEFAULT_EXTRA_PARENTS = ("experiments",)
EXCLUDED_DIRS = {"key", "keys", "node_modules", "vendor", "venv", ".venv", "__pycache__"}


def is_link_or_junction(path: Path) -> bool:
    return path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())


def inside(path: Path, root: Path) -> bool:
    return path == root or root in path.parents


def safe_path(path: Path, root: Path) -> bool:
    """Reject symlinks and Windows junctions, including intermediate directories."""
    try:
        path.relative_to(root)
        if not inside(path.resolve(), root.resolve()):
            return False
        current = path
        while current != root:
            if is_link_or_junction(current):
                return False
            current = current.parent
        return True
    except (OSError, ValueError):
        return False


def clean(text: str, limit: int) -> str:
    text = re.sub(r"[\x00-\x1f\x7f]", " ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\s+", " ", text).strip(" #*`|-")
    return text[:limit] + ("…" if len(text) > limit else "")


def describe(path: Path, root: Path) -> dict[str, str] | None:
    if not safe_path(path, root) or not path.is_file() or path.stat().st_size > MAX_FILE_BYTES:
        return None
    try:
        with path.open(encoding="utf-8-sig") as stream:
            lines = stream.read(16000).splitlines()
    except (OSError, UnicodeError):
        return None

    start_idx = 0
    if lines and lines[0].strip() == "---":
        for idx in range(1, min(len(lines), 40)):
            if lines[idx].strip() == "---":
                start_idx = idx + 1
                break

    title = ""
    summary = ""
    fenced = False
    for line in lines[start_idx : start_idx + 120]:
        stripped = line.strip()
        if stripped.startswith(("```", "~~~")):
            fenced = not fenced
            continue
        if fenced or not stripped:
            continue
        if not title and line.startswith("# "):
            title = clean(line, 56)
            continue
        if not summary:
            if stripped.startswith(("#", "---", "\\---", "|", ">", "<", "![", "***", "___")):
                continue
            cand = clean(line, 85)
            if len(re.sub(r"[\W_]+", "", cand)) >= 4:
                summary = cand
        if title and summary:
            break

    if not title:
        title = path.parent.name
    return {"path": path.relative_to(root).as_posix(), "title": title, "summary": summary}


def projects(root: Path, extra_parents: tuple[str, ...] = DEFAULT_EXTRA_PARENTS) -> list[Path]:
    """Scan workspace direct children and optional immediate container folders; never recursive."""
    result: list[Path] = []
    container_names = {name.casefold() for name in extra_parents}
    parents = [root] + [root / name for name in extra_parents]
    for parent in parents:
        if not safe_path(parent, root) or not parent.is_dir():
            continue
        for child in sorted(parent.iterdir(), key=lambda p: p.name.casefold()):
            lowered = child.name.casefold()
            if child.name.startswith((".", "tmp")) or lowered in EXCLUDED_DIRS:
                continue
            if parent == root and lowered in container_names:
                continue
            if safe_path(child, root) and child.is_dir():
                result.append(child)
    return result


def catalog(
    root: Path,
    doc_paths: tuple[str, ...] = DEFAULT_DOC_PATHS,
    extra_parents: tuple[str, ...] = DEFAULT_EXTRA_PARENTS,
) -> list[dict]:
    entries: list[dict] = []
    for project in projects(root, extra_parents=extra_parents):
        docs: list[dict[str, str]] = []
        for name in doc_paths:
            try:
                doc = describe(project / name, root)
            except OSError:
                doc = None
            if doc:
                docs.append(doc)
        if docs:
            status = next((d for d in docs if d["path"].endswith("STATUS.md")), None)
            primary = next((d for d in docs if d["path"].endswith("/README.md")), docs[0])
            entries.append(
                {
                    "directory": project.relative_to(root).as_posix(),
                    "title": primary["title"],
                    "summary": (status or primary)["summary"],
                    "docs": docs,
                }
            )
    return entries


def search_catalog(entries: list[dict], terms: list[str]) -> dict:
    norm_terms = {term.casefold().strip() for term in terms if term.strip()}
    matches: list[tuple[tuple[bool, int, int], dict]] = []
    for entry in entries:
        name = entry["title"].casefold()
        directory = entry["directory"].casefold()
        fields = [directory]
        for doc in entry["docs"]:
            fields.extend((doc["title"].casefold(), doc["summary"].casefold()))
        hits = sum(any(term in field for field in fields) for term in norm_terms)
        if hits:
            exact = name in norm_terms or directory.rsplit("/", 1)[-1] in norm_terms
            named = sum(term in name or term in directory for term in norm_terms)
            matches.append(((exact, hits, named), entry))
    matches.sort(key=lambda item: item[0], reverse=True)
    return {"total": len(matches), "projects": [entry for _, entry in matches[:MAX_SEARCH_RESULTS]]}


def resolve_root(cli_root: str | None, event: dict | None = None) -> Path | None:
    if cli_root:
        return Path(cli_root).expanduser().resolve()
    env_root = os.environ.get("AGENT_OPS_WORKSPACE")
    if env_root:
        return Path(env_root).expanduser().resolve()
    if event:
        cwd = event.get("cwd")
        if isinstance(cwd, str) and cwd:
            return Path(cwd).expanduser().resolve()
        ws_paths = event.get("workspacePaths")
        if isinstance(ws_paths, list) and ws_paths and isinstance(ws_paths[0], str):
            return Path(ws_paths[0]).expanduser().resolve()
    return None


def in_workspace(event: dict, root: Path) -> bool:
    candidates: list[str] = []
    cwd = event.get("cwd")
    if isinstance(cwd, str) and cwd:
        candidates.append(cwd)
    ws_paths = event.get("workspacePaths")
    if isinstance(ws_paths, list):
        candidates.extend(p for p in ws_paths if isinstance(p, str) and p)
    resolved_root = root.resolve()
    for candidate in candidates:
        try:
            if inside(Path(candidate).resolve(), resolved_root):
                return True
        except OSError:
            continue
    return False


def build_context(event: dict, root: Path) -> str:
    event_name = event.get("hookEventName") or event.get("hook_event_name")
    if event_name != "SessionStart":
        return ""
    if not in_workspace(event, root):
        return ""
    script_path = Path(__file__).resolve()
    return (
        "Existing workspace projects: when a project name is clear, read its README.md or STATUS.md directly "
        "(check verified assets and rejected approaches). When a reference is fuzzy, query the index on demand with: "
        f'"{sys.executable}" -I -S -B "{script_path}" --root "{root}" --search <keywords> '
        "(or --catalog for the full index). Do not resume paused projects without explicit user confirmation."
    )


def is_antigravity_event(event: dict) -> bool:
    return "hookEventName" in event or "workspacePaths" in event


def write_json(payload: dict) -> None:
    sys.stdout.buffer.write(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
    sys.stdout.buffer.flush()


def is_disabled() -> bool:
    override = os.environ.get("AGENT_OPS_HOOK_DISABLE_FILE")
    marker = Path(override) if override else DEFAULT_DISABLE_MARKER
    return marker.exists()


def parse_cli(argv: list[str]) -> tuple[str | None, str | None, list[str]]:
    """Minimal stdlib parser to keep startup fast even with python -I -S -B."""
    cli_root: str | None = None
    mode: str | None = None
    terms: list[str] = []
    idx = 0
    while idx < len(argv):
        tok = argv[idx]
        if tok == "--root" and idx + 1 < len(argv):
            cli_root = argv[idx + 1]
            idx += 2
            continue
        if tok == "--catalog":
            mode = "catalog"
            idx += 1
            continue
        if tok == "--search":
            mode = "search"
            terms.extend(argv[idx + 1 :])
            break
        return None, "unknown", []
    return cli_root, mode, terms


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    cli_root, mode, terms = parse_cli(args)

    if is_disabled():
        if mode is None:
            write_json({})
        return 0

    try:
        if mode == "unknown":
            return 0
        if mode == "search":
            root = resolve_root(cli_root)
            if root is None or not terms:
                write_json({"total": 0, "projects": []})
                return 0
            write_json(search_catalog(catalog(root), terms))
            return 0
        if mode == "catalog":
            root = resolve_root(cli_root)
            if root is None:
                write_json({"workspace": "", "projects": []})
                return 0
            write_json({"workspace": str(root), "projects": catalog(root)})
            return 0

        raw = sys.stdin.buffer.read(256001)
        if not raw or len(raw) > 256000:
            write_json({})
            return 0
        event = json.loads(raw.decode("utf-8-sig"))
        if not isinstance(event, dict):
            write_json({})
            return 0

        ag_mode = is_antigravity_event(event)
        root = resolve_root(cli_root, event)
        if root is None or not root.is_dir():
            if ag_mode:
                write_json({})
            return 0

        context = build_context(event, root)
        if not context:
            if ag_mode:
                write_json({})
            return 0

        if ag_mode:
            result: dict = {
                "injectSteps": [
                    {
                        "systemMessage": {
                            "systemMessage": context,
                        }
                    }
                ]
            }
        else:
            result = {
                "hookSpecificOutput": {
                    "hookEventName": event["hook_event_name"],
                    "additionalContext": context,
                }
            }
        write_json(result)
        return 0
    except (OSError, ValueError, KeyError, TypeError):
        if mode is None:
            write_json({})
        return 0


if __name__ == "__main__":
    sys.exit(main())
