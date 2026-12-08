#!/usr/bin/env python3
"""Ownership-safe, transactional cross-host Skills & MCP sync engine (Windows-first).

Deploys Skills via Windows NTFS directory junctions (no admin privileges required)
and merges shared MCP definitions into Codex CLI and Claude Code configs with:
- Ownership tracking (managed-mcp.json + TOML ownership markers for Codex)
- Fail-closed drift & unmanaged collision detection
- Atomic file replacement (ReplaceFileW) + non-blocking write lock (msvcrt)
- Restricted-ACL backup directory + journaled crash & manual rollback

Requires Python 3.12+ on Windows (tested). POSIX support is intentionally not
enabled until tested end-to-end on Linux/macOS CI.
"""

from __future__ import annotations

import argparse
import csv
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import tomllib
from urllib.parse import urlsplit
from uuid import uuid4

if sys.platform == "win32":
    import msvcrt
else:
    msvcrt = None  # type: ignore[assignment]


REPO_ROOT = Path(__file__).resolve().parent.parent
HOST_SKILL_ROOTS: dict[str, str] = {
    "codex": ".agents/skills",
    "claude": ".claude/skills",
}
HOST_MCP_CONFIGS: dict[str, str] = {
    "codex": ".codex/config.toml",
    "claude": ".claude.json",
}
VALID_HOSTS = tuple(HOST_SKILL_ROOTS.keys())
NAME_RE = re.compile(r"[a-z][a-z0-9_-]{0,63}\Z")
BEGIN_MARKER = b"# BEGIN agent-ops-kit MCP"
END_MARKER = b"# END agent-ops-kit MCP"
MARKER_BLOCK_RE = re.compile(
    re.escape(BEGIN_MARKER) + rb"\r?\n.*?" + re.escape(END_MARKER) + rb"(?:\r?\n)?",
    flags=re.DOTALL,
)


def ensure_windows_runtime() -> None:
    if sys.platform != "win32":
        raise RuntimeError(
            "agent-ops-kit sync.py is currently verified on Windows (Python 3.12+) only. "
            "Untested POSIX transactional symlink/rollback paths are intentionally disabled."
        )
    if sys.version_info < (3, 12):
        raise RuntimeError(
            f"Python 3.12+ is required (found {sys.version_info.major}.{sys.version_info.minor})."
        )


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_bytes_or_none(path: Path) -> bytes | None:
    return path.read_bytes() if path.exists() else None


def dump_json(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def atomic_write(path: Path, data: bytes | None) -> None:
    if data is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=".agent-ops-kit-")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        if path.exists():
            replace = ctypes.windll.kernel32.ReplaceFileW
            replace.argtypes = [
                ctypes.c_wchar_p,
                ctypes.c_wchar_p,
                ctypes.c_wchar_p,
                ctypes.c_ulong,
                ctypes.c_void_p,
                ctypes.c_void_p,
            ]
            if not replace(str(path), tmp_name, None, 0, None, None):
                raise ctypes.WinError()
        else:
            os.rename(tmp_name, path)
    finally:
        Path(tmp_name).unlink(missing_ok=True)


def is_link_or_junction(path: Path) -> bool:
    return path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())


def junction_target(path: Path) -> Path | None:
    if is_link_or_junction(path):
        target = os.readlink(path)
        if target.startswith("\\\\?\\UNC\\"):
            target = "\\\\" + target[8:]
        elif target.startswith("\\\\?\\"):
            target = target[4:]
        return Path(os.path.abspath(path.parent / target))
    return None


def lexists(path: Path) -> bool:
    return os.path.lexists(path)


def fingerprint(path: Path) -> dict[str, str] | None:
    target = junction_target(path)
    if target is not None:
        return {"link": str(target)}
    if not lexists(path):
        return None
    if not path.is_dir():
        raise ValueError(f"Expected a Skill directory at {path}")
    files: dict[str, str] = {}
    for entry in sorted(path.rglob("*")):
        if junction_target(entry) is not None:
            raise ValueError(f"Unexpected link inside {path}")
        if entry.is_file():
            files[entry.relative_to(path).as_posix()] = digest(entry.read_bytes())
    return {"tree": digest(dump_json(files))}


def make_junction(path: Path, target: Path) -> None:
    env = dict(os.environ, AGENT_OPS_LINK=str(path), AGENT_OPS_TARGET=str(target))
    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "$ErrorActionPreference='Stop'; New-Item -ItemType Junction "
            "-Path $env:AGENT_OPS_LINK -Target $env:AGENT_OPS_TARGET | Out-Null",
        ],
        env=env,
        capture_output=True,
    )
    if result.returncode or junction_target(path) != target:
        stderr = (result.stderr or b"").decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"Could not create Windows junction at {path}: {stderr}")


def source_skills(skills_dirs: list[Path]) -> dict[str, Path]:
    result: dict[str, Path] = {}
    for skills_dir in skills_dirs:
        if not skills_dir.is_dir():
            raise ValueError(f"Skills source directory does not exist: {skills_dir}")
        for directory in sorted(skills_dir.iterdir(), key=lambda p: p.name.casefold()):
            if not directory.is_dir():
                continue
            skill = directory / "SKILL.md"
            if not NAME_RE.fullmatch(directory.name) or not skill.is_file() or junction_target(directory):
                raise ValueError(f"Invalid Skill directory: {directory}")
            if junction_target(skill):
                raise ValueError(f"Linked SKILL.md is not allowed: {skill}")
            if directory.name in result:
                raise ValueError(f"Duplicate Skill across source directories: {directory.name}")
            parts = skill.read_text(encoding="utf-8-sig").split("---", 2)
            if (
                len(parts) != 3
                or parts[0].strip()
                or not re.search(
                    r"(?m)^name:[ \t]*" + re.escape(directory.name) + r"[ \t]*$",
                    parts[1],
                )
            ):
                raise ValueError(f"Skill frontmatter name differs from directory: {directory.name}")
            result[directory.name] = directory.resolve()
    return result


def mcp_targets(mcp_file: Path | None, selected_hosts: tuple[str, ...]) -> dict[str, dict[str, dict]]:
    targets: dict[str, dict[str, dict]] = {host: {} for host in selected_hosts}
    if mcp_file is None or not mcp_file.is_file():
        return targets
    raw_entries = json.loads(mcp_file.read_text(encoding="utf-8-sig"))
    if not isinstance(raw_entries, dict):
        raise ValueError(f"MCP config must be a JSON object: {mcp_file}")
    for name, entry in raw_entries.items():
        if not isinstance(entry, dict):
            raise ValueError(f"Invalid MCP entry: {name}")
        fields = set(entry) - {"hosts"}
        if not NAME_RE.fullmatch(name) or fields not in ({"url"}, {"command", "args"}):
            raise ValueError(f"Invalid shared MCP entry: {name}")
        transport = "http" if "url" in entry else "stdio"
        if transport == "http":
            url = urlsplit(entry["url"])
            if (
                url.scheme != "https"
                or not url.hostname
                or url.username
                or url.password
                or url.query
                or url.fragment
                or any(c.isspace() for c in entry["url"])
            ):
                raise ValueError(f"Shared MCP URL must be public HTTPS without credentials: {name}")
        elif (
            not isinstance(entry["command"], str)
            or not entry["command"].strip()
            or not isinstance(entry["args"], list)
            or any(not isinstance(arg, str) or "\x00" in arg for arg in [entry["command"], *entry["args"]])
        ):
            raise ValueError(f"Invalid local MCP command or args: {name}")
        hosts = entry.get("hosts")
        if not isinstance(hosts, list) or not hosts:
            raise ValueError(f"Declare at least one MCP target host: {name}")
        for host in hosts:
            if host not in HOST_MCP_CONFIGS:
                raise ValueError(f"Unknown MCP host: {host}")
            if host not in selected_hosts:
                continue
            spec: dict = {key: entry[key] for key in sorted(fields)}
            if host == "claude":
                spec["type"] = transport
            targets[host][name] = spec
    return targets


def merge_mcp(current: dict, owned: dict, desired: dict, host: str) -> dict:
    result = dict(current)
    for name in owned.keys() | desired.keys():
        now = current.get(name)
        if name in owned and now != owned[name]:
            raise ValueError(f"{host} MCP has local drift: {name}")
        if name not in owned and now is not None and now != desired[name]:
            raise ValueError(f"{host} MCP has an unmanaged name collision: {name}")
        result.pop(name, None)
    result.update(desired)
    return result


def mcp_update(host: str, raw: bytes | None, owned: dict, desired: dict) -> bytes | None:
    if not owned and not desired:
        return raw
    if host != "codex":
        doc = json.loads((raw or b"{}").decode("utf-8-sig"))
        original = doc.setdefault("mcpServers", {})
        target = merge_mcp(original, owned, desired, host)
        if original == target:
            return raw
        doc["mcpServers"] = target
        return dump_json(doc)

    raw_bytes = raw or b""
    has_bom = raw_bytes.startswith(b"\xef\xbb\xbf")
    body_bytes = raw_bytes[3:] if has_bom else raw_bytes
    config = tomllib.loads(body_bytes.decode("utf-8"))
    clean, count = MARKER_BLOCK_RE.subn(b"", body_bytes)
    if (BEGIN_MARKER in clean or END_MARKER in clean) or count > 1 or (count == 0 and owned):
        raise ValueError("Codex MCP ownership markers are missing or damaged")
    current = config.get("mcp_servers", {})
    verify = merge_mcp(current, owned, desired, host)
    if any(name in current and name not in owned for name in desired):
        raise ValueError("Move matching existing Codex MCP out of the way before adopting it")
    if current == verify:
        return raw
    if desired:
        tables = []
        for name, spec in sorted(desired.items()):
            assignments = [
                f"{key} = {json.dumps(value, ensure_ascii=False)}"
                for key, value in spec.items()
            ]
            tables.append("\n".join([f"\n[mcp_servers.{name}]", *assignments, ""]))
        block = "".join(tables).encode("utf-8")
        if clean and not clean.endswith(b"\n"):
            clean += b"\n"
        clean += BEGIN_MARKER + b"\n" + block + END_MARKER + b"\n"
    expected = dict(config, mcp_servers=verify)
    parsed = tomllib.loads(clean.decode("utf-8"))
    if not verify and "mcp_servers" not in parsed:
        expected.pop("mcp_servers")
    if parsed != expected:
        raise ValueError("Managed Codex MCP update would affect unrelated configuration")
    return (b"\xef\xbb\xbf" + clean) if has_bom else clean


def config_path(home: Path, state_path: Path, key: str) -> Path:
    if key != "@state" and key not in HOST_MCP_CONFIGS.values():
        raise ValueError(f"Unexpected config key: {key}")
    path = state_path if key == "@state" else home / key
    if junction_target(path) or (path.parent.exists() and junction_target(path.parent)):
        raise ValueError(f"Redirected config path: {path}")
    return path


def skill_path(home: Path, key: str) -> Path:
    parent, _, name = key.rpartition("/")
    if parent not in HOST_SKILL_ROOTS.values() or not NAME_RE.fullmatch(name):
        raise ValueError(f"Unexpected Skill path key: {key}")
    native = home / parent
    if junction_target(native) or (native.parent.exists() and junction_target(native.parent)):
        raise ValueError(f"Redirected Skill root: {native}")
    return native / name


def plan(
    skills_dirs: list[Path],
    mcp_file: Path | None,
    home: Path,
    state_path: Path,
    selected_hosts: tuple[str, ...],
    init_roots: bool = False,
) -> tuple[list[dict], list[tuple[str, bytes | None, bytes | None]]]:
    skills = source_skills(skills_dirs)
    desired = mcp_targets(mcp_file, selected_hosts)
    raw_state = read_bytes_or_none(state_path)
    state = json.loads(raw_state.decode("utf-8-sig")) if raw_state is not None else {}
    managed_parents = {d.resolve() for d in skills_dirs}

    links: list[dict] = []
    for host in selected_hosts:
        native = HOST_SKILL_ROOTS[host]
        base = home / native
        if not base.exists():
            if not init_roots:
                raise ValueError(
                    f"Native Skill root is missing: {base} "
                    "(pass --init-roots to create missing host directories during apply)"
                )
            if base.parent.exists() and junction_target(base.parent):
                raise ValueError(f"Native Skill root parent is redirected: {base.parent}")
            found: set[str] = set()
        else:
            if not base.is_dir() or junction_target(base) or junction_target(base.parent):
                raise ValueError(f"Native Skill root is invalid or redirected: {base}")
            found = {entry.name for entry in base.iterdir()}
        for name in sorted(found | skills.keys()):
            path = base / name
            key = f"{native}/{name}"
            target = skills.get(name)
            live_link = junction_target(path) if base.exists() else None
            managed = live_link is not None and live_link.parent in managed_parents and live_link.name == name
            if (target is None and not managed) or (managed and live_link == target):
                continue
            before = fingerprint(path) if base.exists() else None
            if before is not None and not managed:
                raise ValueError(f"Unmanaged Skill collision: {key}")
            links.append({"key": key, "before": before, "after": str(target) if target else None})

    files: list[tuple[str, bytes | None, bytes | None]] = []
    next_state = dict(state)
    for host in selected_hosts:
        relative = HOST_MCP_CONFIGS[host]
        path = config_path(home, state_path, relative)
        raw = read_bytes_or_none(path)
        content = mcp_update(host, raw, state.get(host, {}), desired[host])
        if raw != content:
            files.append((relative, raw, content))
        next_state[host] = desired[host]
    if state != next_state and any(next_state.values()) or (state != next_state and state):
        files.append(("@state", read_bytes_or_none(state_path), dump_json(next_state)))
    return links, files


def user_sid() -> str:
    out = subprocess.check_output(["whoami.exe", "/user", "/fo", "csv", "/nh"], text=True)
    return next(csv.reader(out.strip().splitlines()))[1]


def restricted_base(base: Path) -> None:
    if base.exists():
        if junction_target(base):
            raise ValueError(f"State/backup directory is redirected: {base}")
        try:
            principals = subprocess.check_output(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-NonInteractive",
                    "-Command",
                    "$ErrorActionPreference='Stop'; "
                    "$a=[System.IO.Directory]::GetAccessControl($env:AGENT_OPS_BACKUPS); "
                    "if (!$a.AreAccessRulesProtected) { exit 1 }; "
                    "$a.GetAccessRules($true,$true,[System.Security.Principal.SecurityIdentifier]) "
                    "| ForEach-Object { $_.IdentityReference.Value }",
                ],
                env=dict(os.environ, AGENT_OPS_BACKUPS=str(base)),
                text=True,
                stderr=subprocess.DEVNULL,
            ).split()
        except subprocess.CalledProcessError as exc:
            raise ValueError(
                f"State/backup directory does not have protected user-only ACLs: {base}. "
                "Let sync.py create a fresh --state-dir or restrict its ACL to current user + SYSTEM."
            ) from exc
        allowed = {user_sid(), "S-1-5-18"}
        if set(principals) != allowed:
            raise ValueError(
                f"Backup directory grants access to unexpected principals ({sorted(set(principals))}): {base}"
            )
        return
    base.mkdir(parents=True, exist_ok=True)
    sid = user_sid()
    subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "$ErrorActionPreference='Stop'; "
            "$acl = New-Object System.Security.AccessControl.DirectorySecurity; "
            "$acl.SetAccessRuleProtection($true, $false); "
            "$inherit = [System.Security.AccessControl.InheritanceFlags]'ContainerInherit,ObjectInherit'; "
            "$prop = [System.Security.AccessControl.PropagationFlags]::None; "
            "$rights = [System.Security.AccessControl.FileSystemRights]::FullControl; "
            "$allow = [System.Security.AccessControl.AccessControlType]::Allow; "
            "foreach ($s in @($env:AGENT_OPS_SID, 'S-1-5-18')) { "
            "  $id = New-Object System.Security.Principal.SecurityIdentifier($s); "
            "  $acl.AddAccessRule((New-Object System.Security.AccessControl.FileSystemAccessRule($id, $rights, $inherit, $prop, $allow))); "
            "}; "
            "[System.IO.Directory]::SetAccessControl($env:AGENT_OPS_BACKUPS, $acl)",
        ],
        env=dict(os.environ, AGENT_OPS_BACKUPS=str(base), AGENT_OPS_SID=sid),
        check=True,
        stdout=subprocess.DEVNULL,
    )
    restricted_base(base)


def rollback(home: Path, state_path: Path, backup: Path, interrupted: bool = False) -> None:
    journal_path = backup / "journal.json"
    if not journal_path.is_file():
        raise ValueError(f"Backup journal not found: {journal_path}")
    try:
        journal = json.loads(journal_path.read_text(encoding="utf-8-sig"))
        if not isinstance(journal, dict):
            raise ValueError("Backup journal root must be a JSON object")
        journal_home = journal["home"]
        journal_links = journal["links"]
        journal_files = journal["files"]
    except (KeyError, json.JSONDecodeError) as exc:
        raise ValueError(f"Backup journal is malformed or incomplete: {journal_path}") from exc
    if journal_home != str(home):
        raise ValueError("Backup belongs to a different home directory")
    if journal.get("rolled_back") is True:
        return
    interrupted = interrupted or journal.get("committed") is False or bool(journal.get("rollback_started"))
    link_count = journal.get("started_links", len(journal_links))
    file_count = journal.get("started_files", len(journal_files))

    actions: list[tuple[Path, Path, bool]] = []
    for i, row in enumerate(journal_links[:link_count]):
        path = skill_path(home, row["key"])
        saved = backup / f"skill-{i}"
        before = row["before"]
        after = {"link": row["after"]} if row["after"] else None
        current = fingerprint(path)
        if current == before and not lexists(saved):
            continue
        if current != after and not (interrupted and current is None and lexists(saved)):
            raise ValueError(f"Skill drift prevents rollback: {row['key']}")
        if before is not None and fingerprint(saved) != before:
            raise ValueError(f"Skill backup differs: {row['key']}")
        actions.append((path, saved, after is not None and current == after))

    files: list[tuple[Path, bytes | None]] = []
    for i, row in enumerate(journal_files[:file_count]):
        path = config_path(home, state_path, row["key"])
        current = read_bytes_or_none(path)
        before = None if row["before"] is None else (backup / f"file-{i}").read_bytes()
        if before is not None and digest(before) != row["before"]:
            raise ValueError(f"Configuration backup differs: {row['key']}")
        if current == before:
            continue
        if (None if current is None else digest(current)) != row["after"]:
            raise ValueError(f"Configuration changed after sync: {row['key']}")
        files.append((path, before))

    journal["rollback_started"] = True
    atomic_write(journal_path, dump_json(journal))
    for path, saved, unlink in reversed(actions):
        if unlink:
            os.rmdir(path)  # NTFS Junction only; never recurses into target.
        if lexists(saved):
            saved.rename(path)
    for path, content in reversed(files):
        atomic_write(path, content)
    journal["rolled_back"] = True
    atomic_write(journal_path, dump_json(journal))


def apply(
    home: Path,
    state_path: Path,
    base: Path,
    links: list[dict],
    files: list[tuple[str, bytes | None, bytes | None]],
) -> str:
    backup_id = uuid4().hex
    backup = base / backup_id
    backup.mkdir()
    journal: dict = {
        "home": str(home),
        "links": links,
        "files": [],
        "started_links": 0,
        "started_files": 0,
        "committed": False,
    }
    for i, (key, before, after) in enumerate(files):
        if before is not None:
            (backup / f"file-{i}").write_bytes(before)
        journal["files"].append(
            {
                "key": key,
                "before": None if before is None else digest(before),
                "after": None if after is None else digest(after),
            }
        )
    journal_path = backup / "journal.json"
    atomic_write(journal_path, dump_json(journal))
    print(f"Backup: {backup}", flush=True)
    print(f"Backup-ID: {backup_id}", flush=True)
    try:
        for i, row in enumerate(links):
            path = skill_path(home, row["key"])
            path.parent.mkdir(parents=True, exist_ok=True)
            if fingerprint(path) != row["before"]:
                raise ValueError(f"Skill changed after planning: {row['key']}")
            journal["started_links"] = i + 1
            atomic_write(journal_path, dump_json(journal))
            if row["before"] is not None:
                path.rename(backup / f"skill-{i}")
            if row["after"]:
                make_junction(path, Path(row["after"]))
        for i, (key, before, after) in enumerate(files):
            path = config_path(home, state_path, key)
            if read_bytes_or_none(path) != before:
                raise ValueError(f"Configuration changed after planning: {key}")
            journal["started_files"] = i + 1
            atomic_write(journal_path, dump_json(journal))
            atomic_write(path, after)
        journal["committed"] = True
        atomic_write(journal_path, dump_json(journal))
        return backup_id
    except (Exception, KeyboardInterrupt) as apply_exc:
        try:
            rollback(home, state_path, backup, interrupted=True)
        except Exception as rb_exc:
            print(
                f"Auto-rollback failed after apply error ({apply_exc!r}): {rb_exc}. "
                f"Close any locking host process and run: rollback --backup {backup_id}",
                file=sys.stderr,
            )
            raise apply_exc from rb_exc
        raise


def show_plan(links: list[dict], files: list[tuple[str, bytes | None, bytes | None]]) -> None:
    for row in links:
        print(("link " if row["after"] else "remove ") + row["key"])
    for key, _, _ in files:
        print("update " + key)
    if not links and not files:
        print("No changes")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Ownership-safe transactional cross-host Skills & MCP sync.")
    parser.add_argument("action", choices=("plan", "apply", "rollback"))
    parser.add_argument("--home", type=Path, default=Path.home(), help="Target user home directory (default: Path.home())")
    parser.add_argument("--state-dir", type=Path, default=None, help="Backup & state directory (default: %%LOCALAPPDATA%%/AgentOpsKit)")
    parser.add_argument("--skills-dir", type=Path, action="append", default=None, help="Skill source directory (repeatable; default: <repo>/skills)")
    parser.add_argument("--mcp-config", type=Path, default=None, help="Shared MCP JSON file (default: <repo>/mcp.json if present)")
    parser.add_argument("--hosts", default="codex,claude", help="Comma-separated target hosts: codex,claude (default: codex,claude)")
    parser.add_argument("--init-roots", action="store_true", help="Create missing host skill directories before planning/applying")
    parser.add_argument("--backup", help="32-hex backup ID printed by apply, required for rollback")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    ensure_windows_runtime()
    args = parse_args(argv)
    home = args.home.resolve()
    selected_hosts = tuple(dict.fromkeys(h.strip() for h in args.hosts.split(",") if h.strip()))
    if not selected_hosts or any(h not in VALID_HOSTS for h in selected_hosts):
        raise ValueError(f"Invalid --hosts '{args.hosts}'. Supported: {', '.join(VALID_HOSTS)}")

    skills_dirs = [p.resolve() for p in args.skills_dir] if args.skills_dir else [REPO_ROOT / "skills"]
    if args.mcp_config is not None:
        if not args.mcp_config.is_file():
            raise ValueError(f"MCP config file not found: {args.mcp_config}")
        mcp_file: Path | None = args.mcp_config.resolve()
    else:
        default_mcp = REPO_ROOT / "mcp.json"
        mcp_file = default_mcp.resolve() if default_mcp.is_file() else None

    if args.state_dir is not None:
        base = args.state_dir.resolve()
    else:
        local_app_data = os.environ.get("LOCALAPPDATA")
        if not local_app_data:
            raise ValueError("LOCALAPPDATA is not set; pass --state-dir explicitly")
        base = Path(local_app_data) / "AgentOpsKit"

    state = config_path(home, base / "managed-mcp.json", "@state")

    if args.action == "plan":
        links, files = plan(
            skills_dirs,
            mcp_file,
            home,
            state,
            selected_hosts,
            init_roots=args.init_roots,
        )
        show_plan(links, files)
        return 0

    if home.drive.casefold() != base.drive.casefold():
        raise ValueError(
            f"--state-dir ({base}) must be on the same Windows drive volume as --home ({home}) "
            "to guarantee atomic backup renames."
        )
    restricted_base(base)
    lock = base / "write.lock"
    if junction_target(lock):
        raise ValueError(f"Write lock is redirected: {lock}")
    with lock.open("a+b") as handle:
        handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise RuntimeError(
                f"Another sync/rollback process currently holds write.lock ({lock}); retry after it finishes."
            ) from exc
        try:
            if args.action == "rollback":
                if not re.fullmatch(r"[0-9a-f]{32}", args.backup or ""):
                    raise ValueError("rollback requires a valid 32-hex --backup ID")
                rollback(home, state, base / args.backup)
                print("Restored", args.backup)
                return 0
            links, files = plan(
                skills_dirs,
                mcp_file,
                home,
                state,
                selected_hosts,
                init_roots=args.init_roots,
            )
            show_plan(links, files)
            if links or files:
                apply(home, state, base, links, files)
            return 0
        finally:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"Sync stopped: {exc}", file=sys.stderr)
        sys.exit(1)
