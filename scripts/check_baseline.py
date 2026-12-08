#!/usr/bin/env python3
"""Read-only L0 baseline static check for agent-ops-kit and user workspaces.

Scope (L0 static checks only; does not replace runtime tests or behavioral evals):
1. Skill directory naming, SKILL.md presence, and YAML frontmatter (name/description).
2. SKILL.md byte size advisory warnings (18KB / 20KB reference thresholds).
3. Local relative Markdown link integrity across docs, hosts, references, and skills.
4. Optional workspace .agents/skills.json registration consistency.
5. Read-only check for broken symlinks/junctions in target host skill roots.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote

REPO_ROOT = Path(__file__).resolve().parent.parent
NAME_RE = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")
MD_LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)]+)\)")
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")

DEFAULT_WARN_BYTES = 18_000
DEFAULT_HIGH_WARN_BYTES = 20_000
SCAN_SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".pytest_cache"}


@dataclass
class Finding:
    severity: str  # ERROR | WARN | INFO
    check: str
    location: str
    message: str
    fix_hint: str


def is_link(path: Path) -> bool:
    return path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())


def parse_frontmatter(text: str) -> tuple[dict[str, str] | None, str, str | None]:
    """Return (fields, body, error_message)."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, text, "Missing opening YAML frontmatter delimiter `---`"
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return None, text, "Missing closing YAML frontmatter delimiter `---`"

    fields: dict[str, str] = {}
    current_key: str | None = None
    for line in lines[1:end_idx]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if re.match(r"^[ \t]+", line) and current_key is not None:
            fields[current_key] = (fields[current_key] + " " + line.strip()).strip()
            continue
        match = re.match(r"^([A-Za-z0-9_-]+)[ \t]*:[ \t]*(.*)$", line)
        if match:
            current_key = match.group(1)
            val = match.group(2).strip().strip('"').strip("'")
            if val in (">", "|", ">-", "|-"):
                val = ""
            fields[current_key] = val
    body = "\n".join(lines[end_idx + 1 :])
    return fields, body, None


def strip_fenced_code_and_inline_code(lines: list[str]) -> list[tuple[int, str]]:
    """Return (1-based line_no, text) outside fenced code blocks and inline code spans."""
    result: list[tuple[int, str]] = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    for idx, raw in enumerate(lines, start=1):
        fence_match = FENCE_RE.match(raw)
        if fence_match:
            token = fence_match.group(1)
            if not in_fence:
                in_fence = True
                fence_char = token[0]
                fence_len = len(token)
                continue
            if token[0] == fence_char and len(token) >= fence_len:
                in_fence = False
                fence_char = ""
                fence_len = 0
                continue
        if not in_fence:
            cleaned = re.sub(r"`[^`]*`", "", raw)
            result.append((idx, cleaned))
    return result


def resolve_local_target(raw_target: str, source_file: Path) -> Path | None:
    target = raw_target.strip()
    if not target or target.startswith("#"):
        return None
    if target.startswith("<") and target.endswith(">"):
        target = target[1:-1].strip()
    target = target.split()[0]
    lowered = target.lower()
    if lowered.startswith(("http://", "https://", "mailto:", "tel:", "data:", "javascript:")):
        return None
    if any(ch in target for ch in ("<", ">", "{", "}", "*")):
        return None
    path_part = target.split("#", 1)[0].split("?", 1)[0]
    if not path_part:
        return None
    path_part = unquote(path_part)
    if re.match(r"^[a-zA-Z]:[\\/]", path_part) or path_part.startswith(("~/", "~\\", "/")):
        return None
    return (source_file.parent / path_part).resolve()


def check_skills(
    skills_dir: Path,
    findings: list[Finding],
    warn_bytes: int,
    high_warn_bytes: int,
) -> dict[str, Path]:
    discovered: dict[str, Path] = {}
    if not skills_dir.is_dir():
        findings.append(
            Finding("ERROR", "skills", str(skills_dir), "Skills directory does not exist", "Create skills/ or pass --skills-dir")
        )
        return discovered

    for child in sorted(skills_dir.iterdir(), key=lambda p: p.name.casefold()):
        if not child.is_dir() or child.name.startswith("."):
            continue
        if not NAME_RE.fullmatch(child.name):
            findings.append(
                Finding("ERROR", "skill-name", str(child), f"Invalid skill directory name: {child.name}", "Use lowercase a-z0-9_- starting with a letter")
            )
            continue
        if is_link(child):
            findings.append(
                Finding("ERROR", "skill-link", str(child), f"Source skill directory must not be a symlink/junction: {child.name}", "Store real skill files in source directory")
            )
            continue
        skill_md = child / "SKILL.md"
        if not skill_md.is_file():
            findings.append(
                Finding("ERROR", "skill-md", str(child), f"Missing SKILL.md in {child.name}", "Add SKILL.md with valid YAML frontmatter")
            )
            continue
        text = skill_md.read_text(encoding="utf-8-sig")
        size = skill_md.stat().st_size
        if size > high_warn_bytes:
            findings.append(
                Finding("WARN", "skill-size", str(skill_md), f"SKILL.md is {size}B (>{high_warn_bytes}B); move heavy details to references/", "Keep SKILL.md concise and move reference material to references/")
            )
        elif size > warn_bytes:
            findings.append(
                Finding("WARN", "skill-size", str(skill_md), f"SKILL.md is {size}B (>{warn_bytes}B advisory threshold)", "Consider moving secondary guidance to references/")
            )

        fields, _, err = parse_frontmatter(text)
        if err or fields is None:
            findings.append(Finding("ERROR", "skill-frontmatter", str(skill_md), err or "Invalid frontmatter", "Add valid --- YAML frontmatter"))
            continue
        if fields.get("name") != child.name:
            findings.append(
                Finding("ERROR", "skill-frontmatter", str(skill_md), f"Frontmatter name '{fields.get('name')}' != directory '{child.name}'", f"Set name: {child.name}")
            )
            continue
        if not fields.get("description", "").strip():
            findings.append(
                Finding("ERROR", "skill-frontmatter", str(skill_md), "Frontmatter description is empty", "Provide a clear triggering description")
            )
            continue
        discovered[child.name] = child
    return discovered


def collect_markdown_files(repo_root: Path, skills_dir: Path, scan_dirs: list[Path]) -> list[Path]:
    files: set[Path] = set()
    for top in (repo_root / "README.md", repo_root / "README.zh-CN.md"):
        if top.is_file():
            files.add(top.resolve())
    for sub in ("docs", "hosts", "references", "templates"):
        d = repo_root / sub
        if d.is_dir():
            for md in d.rglob("*.md"):
                if not any(part in SCAN_SKIP_DIRS for part in md.parts):
                    files.add(md.resolve())
    if skills_dir.is_dir():
        for md in skills_dir.rglob("*.md"):
            if not any(part in SCAN_SKIP_DIRS for part in md.parts):
                files.add(md.resolve())
    for extra in scan_dirs:
        if extra.is_file() and extra.suffix.lower() == ".md":
            files.add(extra.resolve())
        elif extra.is_dir():
            for md in extra.rglob("*.md"):
                if not any(part in SCAN_SKIP_DIRS for part in md.parts):
                    files.add(md.resolve())
    return sorted(files)


def check_markdown_links(md_files: list[Path], findings: list[Finding]) -> int:
    checked = 0
    for md in md_files:
        text = md.read_text(encoding="utf-8-sig", errors="replace")
        for line_no, cleaned in strip_fenced_code_and_inline_code(text.splitlines()):
            for match in MD_LINK_RE.finditer(cleaned):
                target = resolve_local_target(match.group(1), md)
                if target is None:
                    continue
                checked += 1
                if not target.exists():
                    findings.append(
                        Finding(
                            "ERROR",
                            "md-link",
                            f"{md}:{line_no}",
                            f"Broken local Markdown link: {match.group(1)} -> {target}",
                            "Fix or remove the broken relative link",
                        )
                    )
    return checked


def check_skills_json(skills_json: Path, workspace_root: Path, findings: list[Finding]) -> None:
    if not skills_json.is_file():
        return
    try:
        data = json.loads(skills_json.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        findings.append(Finding("ERROR", "skills-json", str(skills_json), f"Invalid JSON: {exc}", "Fix JSON syntax"))
        return
    for entry in data.get("entries", []):
        raw_path = entry.get("path", "")
        resolved = (workspace_root / raw_path).resolve()
        if not resolved.is_dir():
            findings.append(
                Finding("ERROR", "skills-json", str(skills_json), f"Entry path does not exist: {raw_path}", "Fix path in .agents/skills.json")
            )
            continue
        skill_names = [
            c.name for c in resolved.iterdir() if c.is_dir() and (c / "SKILL.md").is_file()
        ]
        for pat_raw in entry.get("include_only", []):
            try:
                pat = re.compile(pat_raw)
            except re.error as exc:
                findings.append(
                    Finding(
                        "ERROR",
                        "skills-json",
                        str(skills_json),
                        f"Invalid regex '{pat_raw}' in include_only: {exc}",
                        "Fix invalid regex pattern in .agents/skills.json",
                    )
                )
                continue
            if not any(pat.search(name) for name in skill_names):
                findings.append(
                    Finding(
                        "ERROR",
                        "skills-json",
                        str(skills_json),
                        f"include_only pattern '{pat_raw}' matched 0 skills in {resolved}",
                        "Remove stale pattern or add matching skill",
                    )
                )


def check_host_links(home: Path, findings: list[Finding]) -> None:
    for rel in (".agents/skills", ".claude/skills"):
        root = home / rel
        if not root.is_dir():
            continue
        for child in sorted(root.iterdir(), key=lambda p: p.name.casefold()):
            if is_link(child) and not child.exists():
                findings.append(
                    Finding(
                        "ERROR",
                        "host-link",
                        str(child),
                        f"Broken symlink/junction in {rel}: {child.name}",
                        "Remove broken link or re-run sync.py apply",
                    )
                )


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Read-only L0 baseline static check.")
    parser.add_argument("--repo", type=Path, default=REPO_ROOT, help="Repository root to check")
    parser.add_argument("--skills-dir", type=Path, default=None, help="Skills directory (default: <repo>/skills)")
    parser.add_argument("--home", type=Path, default=None, help="Optional user home to check for broken host skill links")
    parser.add_argument("--skills-json", type=Path, default=None, help="Optional .agents/skills.json file to validate")
    parser.add_argument("--scan-dir", type=Path, action="append", default=[], help="Extra directory/file to check Markdown links")
    parser.add_argument("--warn-bytes", type=int, default=DEFAULT_WARN_BYTES)
    parser.add_argument("--high-warn-bytes", type=int, default=DEFAULT_HIGH_WARN_BYTES)
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args(argv)

    repo_root = args.repo.resolve()
    skills_dir = (args.skills_dir or (repo_root / "skills")).resolve()
    findings: list[Finding] = []

    skills = check_skills(skills_dir, findings, args.warn_bytes, args.high_warn_bytes)
    md_files = collect_markdown_files(repo_root, skills_dir, [p.resolve() for p in args.scan_dir])
    checked_links = check_markdown_links(md_files, findings)

    if args.skills_json:
        check_skills_json(args.skills_json.resolve(), repo_root, findings)
    if args.home:
        check_host_links(args.home.resolve(), findings)

    errors = [f for f in findings if f.severity == "ERROR"]
    warns = [f for f in findings if f.severity == "WARN"]
    infos = [f for f in findings if f.severity == "INFO"]

    if args.json:
        payload = {
            "skills_checked": len(skills),
            "markdown_files_checked": len(md_files),
            "local_links_checked": checked_links,
            "errors": len(errors),
            "warnings": len(warns),
            "infos": len(infos),
            "findings": [asdict(f) for f in findings],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(
            f"Baseline summary: skills={len(skills)}, docs={len(md_files)}, links={checked_links} | "
            f"ERROR {len(errors)} | WARN {len(warns)} | INFO {len(infos)}"
        )
        for item in findings:
            print(f"  [{item.severity}] ({item.check}) {item.location}: {item.message}")

    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
