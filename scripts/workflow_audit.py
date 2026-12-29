#!/usr/bin/env python3
"""Workflow audit from Claude Code transcripts, in Markdown.

Measures WHERE context and round-trips go on a project and writes an .md report with
numbers only: the interpretation is added by the skill, reading `references/rubric.md`.

It starts from the item nobody sees while working: the context injected by attachments
(skill listing, deferred tools, agents, MCP instructions, reminders).

Transcripts are looked up in `<config>/projects/`, where <config> is the CLAUDE_CONFIG_DIR
environment variable if set, otherwise `~/.claude`.

Usage:
    python workflow_audit.py                         # list the available slugs
    python workflow_audit.py <slug-or-folder> [--project DIR] [--out FILE] [--top 15]

Without --out the report goes to stdout. With --out it goes to a file: a relative name ends
up in `<config>/workflow-audit/`, outside the measured project (see --in-project).

Exit: 0 report produced · 1 no records to measure · 2 wrong arguments ·
3 transcript format not recognized (no numbers produced).

The transcript format is internal to Claude Code and can change with every version:
this script was tested on 2.1.358. Standard library only.
"""

import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

# Changes when the meaning of an item changes: two reports with different numbers
# cannot be compared line by line.
REPORT_FORMAT = 2
TESTED_VERSION = "2.1.358"  # Claude Code version the record shape was checked on
KNOWN_TYPES = ("user", "assistant", "attachment", "system")

# A result shorter than this counts as "empty": the call cost a round-trip and brought
# back no information.
# EDITABLE: changing it makes the report not comparable with earlier ones.
EMPTY_RESULT_MAX_CHARS = 80

# "Empty" only makes sense for tools called to get information: a successful Edit or
# Write answers with one short line, and that is not a wasted trip.
EMPTY_TOOLS = ("Grep", "Glob", "Read", "Bash")

# Tools that fail with "has not been read yet" when the file was not read first.
WRITE_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")

# Weight in context: estimated as characters / 4. It tells how much room the injected text
# takes, not how much was spent. Real usage is in section 8, read from `message.usage`.
CHARS_PER_TOKEN = 4

# Start of the isMeta record that holds the body of a skill loaded into context.
SKILL_BODY_PREFIX = "Base directory for this skill:"

# Start of the user messages that were not written by a person.
COMMAND_PREFIXES = ("<command-name>", "<command-message>", "<local-command")
SYNTHETIC_PREFIXES = ("<task-notification",)

USAGE_FIELDS = (
    ("input_tokens", "Input"),
    ("cache_creation_input_tokens", "Cache write"),
    ("cache_read_input_tokens", "Cache read"),
    ("output_tokens", "Output"),
)

DEFAULT_TOP = 15


# --------------------------------------------------------------------------- paths

def config_dir() -> Path:
    """Configuration folder: honors CLAUDE_CONFIG_DIR (profiles other than ~/.claude)."""
    config = os.environ.get("CLAUDE_CONFIG_DIR")
    return Path(config) if config else Path.home() / ".claude"


def projects_dir() -> Path:
    return config_dir() / "projects"


def slug_of(path: Path) -> str:
    """Name of the transcript folder: every non-alphanumeric character becomes `-`.

    Beyond 200 characters Claude Code truncates and adds a hash: that case is not reproduced.
    """
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))


def is_orphaned(path: Path) -> bool:
    return ".orphaned-" in path.name


def main_files(folder: Path):
    return sorted(p for p in folder.glob("*.jsonl") if not is_orphaned(p))


def orphaned_files(folder: Path):
    return sorted(p for p in folder.glob("*.jsonl") if is_orphaned(p))


def subagent_files(folder: Path):
    """`<slug>/<sessionId>/subagents/agent-*.jsonl`, nested ones too."""
    found = folder.glob("*/subagents/**/agent-*.jsonl")
    return sorted(p for p in found if not is_orphaned(p))


def git_root(start: Path):
    for candidate in (start, *start.parents):
        if (candidate / ".git").exists():
            return candidate
    return None


# --------------------------------------------------------------------------- reading

def iter_records(files, problems):
    """Every line of every file. Malformed lines and unreadable files are skipped, but
    counted in `problems`: the report declares them instead of hiding them."""
    for path in files:
        try:
            handle = path.open(encoding="utf-8", errors="replace")
        except OSError:
            problems["unreadable_files"] += 1
            continue
        with handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    problems["malformed_lines"] += 1
                    continue
                if isinstance(record, dict):
                    yield record
                else:
                    problems["malformed_lines"] += 1


def text_of(value):
    """The content field is sometimes a string, sometimes a list of blocks, sometimes absent."""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return " ".join(
            str(part.get("text", "")) for part in value if isinstance(part, dict)
        )
    return ""


def size_of(value):
    """Weight in chars of content of unknown shape: dicts are weighed serialized."""
    text = text_of(value)
    if text:
        return len(text)
    return len(json.dumps(value)) if value is not None else 0


def short_path(path):
    """Folder/name: the name alone does not tell the many SKILL.md files apart."""
    parts = [p for p in re.split(r"[\\/]+", str(path)) if p]
    return "/".join(parts[-2:]) if len(parts) > 1 else str(path)


def chars_of(path: Path) -> int:
    """Characters, not bytes: a file with accents weighs less than its size says."""
    try:
        return len(path.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return 0


def skill_name_from_body(record, text):
    """Name of the loaded skill: from the `invokedSkill` field, otherwise from the first line."""
    invoked = record.get("invokedSkill")
    if isinstance(invoked, dict) and invoked.get("name"):
        return str(invoked["name"])
    first_line = text[len(SKILL_BODY_PREFIX):].split("\n", 1)[0].strip()
    parts = [p for p in re.split(r"[\\/]+", first_line) if p]
    return parts[-1] if parts else "?"


def classify_user_text(record, text):
    """'human' if a person wrote the message, otherwise the reason why not."""
    if record.get("isCompactSummary"):
        return "compact"
    stripped = text.lstrip()
    if stripped.startswith(COMMAND_PREFIXES):
        return "command"
    origin = record.get("origin")
    kind = origin.get("kind") if isinstance(origin, dict) else None
    if (kind and kind != "human") or stripped.startswith(SYNTHETIC_PREFIXES):
        return "synthetic"
    return "human"


def analyze(files, seen_uuids):
    """Count over a group of files. `seen_uuids` avoids counting the same record twice when
    a resumed or forked session copies its history into another file."""
    stats = {
        "files": len(files),
        "records": 0,
        "duplicates": 0,
        "sessions": set(),
        "user_turns": 0,
        "commands": 0,
        "synthetic_turns": 0,
        "compactions": 0,
        "attach_chars": Counter(),
        "attach_count": Counter(),
        "listed_skills": set(),
        "skill_listing_sizes": [],
        "skill_loads": Counter(),
        "skill_load_chars": Counter(),
        "skill_tool_calls": Counter(),
        "tools": Counter(),
        "empty_calls": Counter(),
        "reads": Counter(),
        "read_sessions": defaultdict(set),
        "read_ranges": Counter(),
        "not_read_errors": 0,
        "durations": [],
        "usage": Counter(),
        "requests": 0,
        # --- Format indicators: used by format_check, not by the report of the numbers.
        "problems": Counter(),
        "types": Counter(),
        "versions": Counter(),
        "assistant_records": 0,
        "assistant_with_blocks": 0,
        "tool_results": 0,
        "tool_results_matched": 0,
    }
    tool_by_id = {}
    seen_tool_use = set()
    seen_tool_result = set()
    seen_messages = set()

    for record in iter_records(files, stats["problems"]):
        uuid = record.get("uuid")
        if uuid:
            if uuid in seen_uuids:
                stats["duplicates"] += 1
                continue
            seen_uuids.add(uuid)
        stats["records"] += 1

        session = record.get("sessionId")
        if session:
            stats["sessions"].add(session)
        rtype = record.get("type")
        stats["types"][str(rtype)] += 1
        if record.get("version"):
            stats["versions"][str(record["version"])] += 1

        # --- Injected context: nobody asks for it, it arrives by itself.
        if rtype == "attachment":
            attachment = record.get("attachment")
            if isinstance(attachment, dict):
                name = str(attachment.get("type"))
                body = attachment.get("content")
                size = size_of(body) if body is not None else len(json.dumps(attachment))
                stats["attach_count"][name] += 1
                stats["attach_chars"][name] += size
                if name == "skill_listing":
                    stats["skill_listing_sizes"].append(size)
                    names = attachment.get("names")
                    if isinstance(names, list):
                        stats["listed_skills"].update(str(n) for n in names)
            continue

        if rtype == "system":
            subtype = record.get("subtype")
            if subtype == "turn_duration":
                value = record.get("durationMs")
                if isinstance(value, (int, float)):
                    stats["durations"].append(value)
            elif subtype == "compact_boundary":
                stats["compactions"] += 1
            continue

        # `api-request-*` records copy messages already counted: user and assistant only.
        if rtype not in ("user", "assistant"):
            continue
        message = record.get("message")
        if not isinstance(message, dict):
            if rtype == "assistant":
                stats["assistant_records"] += 1
            continue
        content = message.get("content")
        blocks = content if isinstance(content, list) else []

        if rtype == "user":
            if record.get("isMeta"):
                # --- Body of a skill loaded into context.
                texts = [content] if isinstance(content, str) else [
                    b.get("text", "") for b in blocks if isinstance(b, dict)
                ]
                for text in texts:
                    if isinstance(text, str) and text.startswith(SKILL_BODY_PREFIX):
                        name = skill_name_from_body(record, text)
                        stats["skill_loads"][name] += 1
                        stats["skill_load_chars"][name] += len(text)
            elif isinstance(content, str):
                kind = classify_user_text(record, content)
                if kind == "human":
                    stats["user_turns"] += 1
                elif kind == "command":
                    stats["commands"] += 1
                elif kind == "synthetic":
                    stats["synthetic_turns"] += 1

        if rtype == "assistant":
            stats["assistant_records"] += 1
            if isinstance(content, list):
                stats["assistant_with_blocks"] += 1
            # --- Real usage: one message is split into several records with the same id.
            usage = message.get("usage")
            if isinstance(usage, dict):
                key = message.get("id") or uuid or id(record)
                if key not in seen_messages:
                    seen_messages.add(key)
                    stats["requests"] += 1
                    for field, _label in USAGE_FIELDS:
                        value = usage.get(field)
                        if isinstance(value, (int, float)):
                            stats["usage"][field] += int(value)

        for block in blocks:
            if not isinstance(block, dict):
                continue
            btype = block.get("type")
            if btype == "tool_use" and rtype == "assistant":
                block_id = block.get("id")
                if block_id in seen_tool_use:
                    continue
                if block_id:
                    seen_tool_use.add(block_id)
                name = str(block.get("name", "?"))
                stats["tools"][name] += 1
                tool_by_id[block_id] = name
                payload = block.get("input") if isinstance(block.get("input"), dict) else {}
                if name == "Skill":
                    stats["skill_tool_calls"][str(payload.get("skill"))] += 1
                elif name == "Read":
                    target = payload.get("file_path")
                    if target:
                        target = str(target)
                        stats["reads"][target] += 1
                        stats["read_sessions"][target].add(session)
                        span = (session, target, payload.get("offset"), payload.get("limit"))
                        stats["read_ranges"][span] += 1
            elif btype == "tool_result" and rtype == "user":
                result_id = block.get("tool_use_id")
                if result_id in seen_tool_result:
                    continue
                if result_id:
                    seen_tool_result.add(result_id)
                name = tool_by_id.get(result_id)
                stats["tool_results"] += 1
                if name:
                    stats["tool_results_matched"] += 1
                text = text_of(block.get("content"))
                if (
                    block.get("is_error")
                    and name in WRITE_TOOLS
                    and "has not been read yet" in text
                ):
                    stats["not_read_errors"] += 1
                if name in EMPTY_TOOLS and len(text.strip()) <= EMPTY_RESULT_MAX_CHARS:
                    stats["empty_calls"][name] += 1

    return stats


def resolve_skill_names(counter, listed):
    """Bring names to the form used in the listing (`plugin:skill`): the loaded body and the
    `Skill` tool sometimes say just `skill`, and the same skill would end up on two rows."""
    by_leaf = defaultdict(set)
    for full in listed:
        by_leaf[full.rpartition(":")[2]].add(full)
    resolved = Counter()
    for name, value in counter.items():
        target = name
        if name not in listed:
            candidates = by_leaf.get(name.rpartition(":")[2], ())
            if len(candidates) == 1:
                target = next(iter(candidates))
        resolved[target] += value
    return resolved


# --------------------------------------------------------------------------- files on disk

def has_paths_filter(path: Path) -> bool:
    """A rule with `paths:` in the frontmatter loads only on matching files."""
    try:
        head = path.read_text(encoding="utf-8", errors="replace")[:2000]
    except OSError:
        return False
    match = re.match(r"^\ufeff?---\r?\n(.*?)\r?\n---", head, re.S)
    return bool(match and re.search(r"^paths\s*:", match.group(1), re.M))


def hot_path(project: Path):
    """Files read every session. Returns (label, chars, multiplied, note)."""
    rows = []

    def add(label, path, multiplied, note):
        if path.is_file():
            rows.append((label, chars_of(path), multiplied, note))

    always = "in context every session"
    add("CLAUDE.md", project / "CLAUDE.md", True, always)
    add(".claude/CLAUDE.md", project / ".claude" / "CLAUDE.md", True, always)
    add("CLAUDE.local.md", project / "CLAUDE.local.md", True, always)
    rules = project / ".claude" / "rules"
    if rules.is_dir():
        for rule in sorted(rules.rglob("*.md")):
            label = ".claude/rules/" + rule.relative_to(rules).as_posix()
            if has_paths_filter(rule):
                add(label, rule, False, "has `paths:`: loads only on matching files")
            else:
                add(label, rule, True, always)
    add("<config>/CLAUDE.md", config_dir() / "CLAUDE.md", True, "the user's CLAUDE.md: in context in every project")
    has_claude_md = any(
        (project / rel).is_file() for rel in ("CLAUDE.md", ".claude/CLAUDE.md", "CLAUDE.local.md")
    )
    if has_claude_md:
        add("AGENTS.md", project / "AGENTS.md", False, "not read by itself: there is a CLAUDE.md")
    else:
        add("AGENTS.md", project / "AGENTS.md", True, "read in place of the missing CLAUDE.md")
    for base in ("pmap", ".claude/pmap"):
        by_rule = "read every session by rule of the map"
        add(f"{base}/INDEX.md", project / base / "INDEX.md", True, by_rule)
        add(f"{base}/STATUS.md", project / base / "STATUS.md", True, by_rule)
        add(f"{base}/CHANGELOG.md", project / base / "CHANGELOG.md", False,
            "append-only: searched, not read in full")
    for rel in (".claude/settings.json", ".claude/settings.local.json"):
        add(rel, project / rel, False, "configuration: does not enter context")
    return rows


def memory_setting(project):
    """`autoMemoryDirectory` from user and local settings. The one written in the repository's
    `.claude/settings.json` is not honored by Claude Code, so it is skipped."""
    candidates = []
    if project:
        candidates.append(project / ".claude" / "settings.local.json")
    candidates.append(config_dir() / "settings.json")
    for path in candidates:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        value = data.get("autoMemoryDirectory") if isinstance(data, dict) else None
        if isinstance(value, str) and value.strip():
            return Path(value).expanduser(), path
    return None, None


def find_memory(folder: Path, project):
    """Memory folder and where it was deduced from, or (None, reason).

    Memory is per git repository, transcripts per working folder: when working from a
    subfolder the two slugs differ, and without --project there is no way to trace it back.
    """
    configured, source = memory_setting(project)
    if configured is not None:
        if configured.is_dir():
            return configured, f"`autoMemoryDirectory` in `{source.name}`"
        return None, f"`autoMemoryDirectory` points to a folder that does not exist (`{source.name}`)"
    beside = folder / "memory"
    if beside.is_dir():
        return beside, "next to the transcripts"
    if project:
        root = git_root(project.resolve())
        if root is not None:
            candidate = projects_dir() / slug_of(root) / "memory"
            if candidate.is_dir():
                return candidate, f"root of the git repository (`{slug_of(root)}`)"
        return None, "no `memory` folder, neither next to the transcripts nor for the project's git root"
    return None, (
        "no `memory` folder next to the transcripts. Memory is per git repository: "
        "if these transcripts come from a subfolder, run again with `--project <folder>`"
    )


def memory_weight(base: Path):
    index = base / "MEMORY.md"
    facts = sorted(p for p in base.glob("*.md") if p.name != "MEMORY.md")
    lines = 0
    if index.is_file():
        try:
            lines = len(index.read_text(encoding="utf-8", errors="replace").splitlines())
        except OSError:
            lines = 0
    return {
        "index_chars": chars_of(index) if index.is_file() else 0,
        "index_lines": lines,
        "facts": [(p.name, chars_of(p)) for p in facts],
    }


# --------------------------------------------------------------------------- report

def tokens(chars):
    return chars // CHARS_PER_TOKEN


def tool_table(add, stats, top):
    add("| Tool | Calls | Empty | % empty |")
    add("|---|---:|---:|---:|")
    for name, count in stats["tools"].most_common(top):
        if name in EMPTY_TOOLS:
            empty = stats["empty_calls"].get(name, 0)
            add(f"| `{name}` | {count} | {empty} | {empty / count:.0%} |")
        else:
            add(f"| `{name}` | {count} | - | - |")
    add("")


def usage_row(label, stats):
    cells = " | ".join(f"{stats['usage'].get(field, 0):,}" for field, _ in USAGE_FIELDS)
    return f"| {label} | {stats['requests']:,} | {cells} |"


def version_key(text):
    return tuple(int(part) for part in re.findall(r"\d+", text)[:3])


def format_check(main, sub):
    """The transcript format is internal to Claude Code and can change. This decides whether the
    numbers are reliable: `fatal` = no report, `warnings` = declared at the top."""
    fatal, warnings = [], []
    records = main["records"] + sub["records"]
    types = main["types"] + sub["types"]
    known = sum(types[name] for name in KNOWN_TYPES)
    assistants = main["assistant_records"] + sub["assistant_records"]
    with_blocks = main["assistant_with_blocks"] + sub["assistant_with_blocks"]
    tools = sum(main["tools"].values()) + sum(sub["tools"].values())
    results = main["tool_results"] + sub["tool_results"]
    matched = main["tool_results_matched"] + sub["tool_results_matched"]
    problems = main["problems"] + sub["problems"]
    versions = main["versions"] + sub["versions"]

    if records and known == 0:
        seen = ", ".join(f"`{name}`" for name, _ in types.most_common(5))
        fatal.append(
            f"{records:,} records read, but none of the expected types "
            f"({', '.join(KNOWN_TYPES)}). Types found: {seen}."
        )
    elif assistants == 0:
        fatal.append(
            f"{records:,} records read, but no model response (`assistant` record): "
            "there is no session to measure, or the records were renamed."
        )
    elif with_blocks == 0:
        fatal.append(
            f"{assistants:,} `assistant` records, but in none of them is `message.content` a list of "
            "blocks: tools, reads and skills cannot be counted."
        )

    if problems["malformed_lines"]:
        warnings.append(
            f"Lines not readable as JSON, skipped: {problems['malformed_lines']:,} "
            "(one per file is normal if the session was being written; many are not)."
        )
    if problems["unreadable_files"]:
        warnings.append(f"{problems['unreadable_files']:,} files could not be opened, skipped.")
    if assistants and main["requests"] + sub["requests"] == 0:
        warnings.append("No `usage` field in the `assistant` records: section 8 is not measured.")
    if tools and results == 0:
        warnings.append(
            f"{tools:,} tool calls but no results found: \"empty\" calls and read errors "
            "(section 3) are not measured."
        )
    elif results and matched < results / 2:
        warnings.append(
            f"Only {matched:,} results out of {results:,} link back to their call: "
            "\"empty\" calls and read errors (section 3) are underestimated."
        )
    if main["sessions"] and not main["attach_count"]:
        warnings.append(
            "No `attachment` records in the sessions: section 1 is empty because the data is "
            "missing, not because the injected context is zero."
        )
    elif main["attach_count"] and not main["skill_listing_sizes"]:
        warnings.append(
            "No `skill_listing` among the attachments: section 2 does not know which skills were "
            "listed (no skills installed, or the item was renamed)."
        )
    unknown = records - known
    if records and known and unknown > records / 2:
        seen = ", ".join(f"`{n}`" for n, _ in types.most_common(8) if n not in KNOWN_TYPES)
        warnings.append(f"{unknown:,} records out of {records:,} are of types this script does not read: {seen}.")
    newer = sorted((v for v in versions if version_key(v) > version_key(TESTED_VERSION)), key=version_key)
    if newer:
        warnings.append(
            f"Transcripts written by Claude Code up to {newer[-1]}; the script was tested "
            f"on {TESTED_VERSION}. If a section comes out empty or odd, suspect the format."
        )
    return fatal, warnings


def render(main, sub, n_orphaned, project, memory, memory_note, slug, top, warnings=()):
    lines = []
    add = lines.append
    sessions = len(main["sessions"]) or main["files"]
    n_sessions = max(sessions, 1)

    add(f"# Workflow audit - `{slug}`")
    add("")
    add("Measured numbers only. Interpretation and actions: `references/rubric.md`.")
    add(f"Report format: **v{REPORT_FORMAT}** (compare only with reports in the same format).")
    add("")
    add(
        f"- Sessions: **{sessions}** · turns written by the user: **{main['user_turns']}**"
        f" · slash commands: {main['commands']} · compactions: {main['compactions']}"
    )
    add(
        f"- Files read: {main['files']} from sessions, {sub['files']} from subagents (section 7)"
        f" · `*.orphaned-*` files excluded: {n_orphaned}"
        f" · repeated records skipped: {main['duplicates'] + sub['duplicates']}"
    )
    durations = main["durations"]
    if durations:
        add(
            f"- Turn duration: average **{sum(durations) / len(durations) / 1000:.0f} s**"
            f" over {len(durations)} measured turns"
        )
    if warnings:
        add("")
        add("**Format checks: read these before the numbers**")
        add("")
        for warning in warnings:
            add(f"- {warning}")
    add("")

    # --- The item nobody sees while working.
    add("## 1. Automatically injected context")
    add("")
    add("It arrives without anyone asking for it. Sorted by total, not by single item.")
    add('"Weight" = characters ÷ 4: an estimate of the room it takes in context, not of what it cost.')
    add("")
    add("| Item | Times | Total chars | Weight (~tokens) | Average chars | Per session |")
    add("|---|---:|---:|---:|---:|---:|")
    total_injected = 0
    for name, chars in main["attach_chars"].most_common():
        count = main["attach_count"][name]
        total_injected += chars
        add(
            f"| `{name}` | {count} | {chars:,} | {tokens(chars):,} |"
            f" {chars // count:,} | {tokens(chars // n_sessions):,} tok |"
        )
    add(
        f"| **TOTAL** | | **{total_injected:,}** | **{tokens(total_injected):,}** |"
        f" | **{tokens(total_injected // n_sessions):,} tok** |"
    )
    add("")

    # --- Skills: how much they weigh and who started them.
    add("## 2. Skills: cost versus use")
    add("")
    listed = main["listed_skills"] | sub["listed_skills"]
    sizes = main["skill_listing_sizes"]
    if sizes:
        add(
            f"The skill listing was injected **{len(sizes)} times**,"
            f" on average **{sum(sizes) // len(sizes):,} chars**"
            f" (weight ~{tokens(sum(sizes) // len(sizes)):,} tokens) each time."
            f" There are **{len(listed)}** skills in the listing."
        )
        add("")
    loads = resolve_skill_names(main["skill_loads"], listed)
    load_chars = resolve_skill_names(main["skill_load_chars"], listed)
    via_tool = resolve_skill_names(main["skill_tool_calls"], listed)
    if load_chars or via_tool:
        add("| Skill | Body (chars) | Loaded | Via `Skill` tool | By hand | Total chars | Weight (~tokens) |")
        add("|---|---:|---:|---:|---:|---:|---:|")
        names = [n for n, _ in load_chars.most_common()]
        names += sorted(n for n in via_tool if n not in load_chars)
        for name in names[:top]:
            count = loads.get(name, 0)
            chars = load_chars.get(name, 0)
            by_tool = via_tool.get(name, 0)
            by_hand = max(count - by_tool, 0)
            body = f"{chars // count:,}" if count else "-"
            add(
                f"| `{name}` | {body} | {count} | {by_tool} | {by_hand} |"
                f" {chars:,} | {tokens(chars):,} |"
            )
        add("")
        add(
            '"Via `Skill` tool" = the model started it. "By hand" = loads that do not go'
            " through the tool (a `/name` command typed by the user): loaded − via tool."
        )
        add("")
    used = set(loads) | set(via_tool)
    used |= set(resolve_skill_names(sub["skill_loads"], listed))
    used |= set(resolve_skill_names(sub["skill_tool_calls"], listed))
    never = sorted(n for n in listed if n not in used)
    if never:
        add(
            f"**Never used in this project: {len(never)} out of {len(listed)}.**"
            " They only weigh in the listing."
            " Grouped by plugin, because they are turned off by plugin, not by skill:"
        )
        add("")
        groups = defaultdict(list)
        for name in never:
            source, _, leaf = name.rpartition(":")
            groups[source or "(installed locally)"].append(leaf)
        add("| Plugin / origin | Skills never used | Names |")
        add("|---|---:|---|")
        for source, leaves in sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            add(f"| `{source}` | {len(leaves)} | {', '.join(sorted(leaves))} |")
        add("")

    # --- Wasted round-trips.
    add("## 3. Round-trips: calls that brought back no information")
    add("")
    tool_table(add, main, top)
    add(
        f"\"Empty\" is counted only for {', '.join(f'`{t}`' for t in EMPTY_TOOLS)}:"
        " the other tools give short answers even when they succeed."
    )
    add(
        f"`has not been read yet` errors: **{main['not_read_errors']}**"
        " (only failed results of a write tool: a change attempted before reading)."
    )
    add("")

    # --- Re-reads.
    add(f"## 4. Most re-read files (top {top})")
    add("")
    repeats_by_file = Counter()
    for (_session, path, _offset, _limit), count in main["read_ranges"].items():
        if count > 1:
            repeats_by_file[path] += count - 1
    add("| File | Reads | Sessions | Per session | Identical repeats |")
    add("|---|---:|---:|---:|---:|")
    for path, count in main["reads"].most_common(top):
        add(
            f"| `{short_path(path)}` | {count} | {len(main['read_sessions'][path])} |"
            f" {count / n_sessions:.1f} | {repeats_by_file.get(path, 0)} |"
        )
    add("")
    add(
        f"Identical repeated reads, all files: **{sum(repeats_by_file.values())}**"
        " (same session, same file, same range, from the second one on)."
    )
    add("Counts `Read` calls only: with `Grep` and `Edit` the number goes up and is not comparable.")
    add("")

    # --- Hot path.
    if project:
        rows = hot_path(project)
        add("## 5. Hot path: read every session")
        add("")
        if rows:
            add("| File | Chars | Weight (~tokens) | × sessions | Note |")
            add("|---|---:|---:|---:|---|")
            total = 0
            for label, size, multiplied, note in rows:
                if multiplied:
                    total += size
                    times = f"{tokens(size) * n_sessions:,} tok"
                else:
                    times = "-"
                add(f"| `{label}` | {size:,} | {tokens(size):,} | {times} | {note} |")
            add(
                f"| **TOTAL multiplied** | **{total:,}** | **{tokens(total):,}** |"
                f" **{tokens(total) * n_sessions:,} tok** | |"
            )
        else:
            add(f"None of the hot path files found in `{project}`.")
        add("")

    # --- Memory.
    add("## 6. Project memory")
    add("")
    if memory:
        add(f"Folder found: {memory_note}.")
        add(
            f"`MEMORY.md`: **{memory['index_chars']:,} chars**, {memory['index_lines']} lines"
            f" (weight ~{tokens(memory['index_chars']):,} tokens), in context every session"
            f" = {tokens(memory['index_chars']) * n_sessions:,} tokens over {n_sessions} sessions."
        )
        add("")
        if memory["facts"]:
            add(f"Facts in memory: **{len(memory['facts'])}**")
            add("")
            add("| File | Chars |")
            add("|---|---:|")
            for name, size in sorted(memory["facts"], key=lambda x: (-x[1], x[0])):
                add(f"| `{name}` | {size:,} |")
            add("")
    else:
        add(f"**Section skipped**: {memory_note}.")
        add("")

    # --- Subagents.
    add("## 7. Subagents (counted separately)")
    add("")
    if sub["files"]:
        injected = sum(sub["attach_chars"].values())
        add(
            f"- Files: **{sub['files']}** · tool calls: **{sum(sub['tools'].values())}**"
            f" · injected context: {injected:,} chars (weight ~{tokens(injected):,} tokens)"
        )
        add("")
        tool_table(add, sub, top)
    else:
        add("No subagent files in this folder.")
        add("")

    # --- Usage read from the transcript.
    add("## 8. Tokens counted by the API (read from the transcript)")
    add("")
    if main["requests"] + sub["requests"] == 0:
        add("**Not measured**: the records have no `usage` field. It does not mean zero tokens.")
        add("")
    else:
        add("| | Requests | " + " | ".join(label for _, label in USAGE_FIELDS) + " |")
        add("|---|---:|" + "---:|" * len(USAGE_FIELDS))
        add(usage_row("Sessions", main))
        add(usage_row("Subagents", sub))
        add("")
    add(
        "Sum of `message.usage`, counted once per request (records with the same id count as one)."
        ' "Cache read" is context re-read at every request: it grows with session length.'
        " Do not add it to the weights of sections 1, 2, 5 and 6, which say what enters context,"
        " not how many times it is re-read. No prices: they depend on model and plan."
    )
    add("")

    add("---")
    add("")
    add("**Limits**: the transcript format is internal to Claude Code and can change with every version.")
    add("Transcripts older than 30 days (`cleanupPeriodDays`) are gone: the report covers what is left.")
    add(f"Script tested on {TESTED_VERSION}: the format checks at the top say whether something is off.")
    add("`@import` lines in CLAUDE.md files are not followed.")
    add(f'"Empty" = result of at most {EMPTY_RESULT_MAX_CHARS} chars: a threshold, not a truth.')
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- command line

def positive_int(value):
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected an integer, not '{value}'")
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def resolve_target(target: str):
    """Slug, transcript folder, or project folder (traced back to its slug)."""
    folder = Path(target)
    looks_like_path = folder.is_absolute() or "/" in target or "\\" in target
    if not looks_like_path:
        by_slug = projects_dir() / target
        if by_slug.is_dir():
            return by_slug
    if folder.is_dir():
        if any(folder.glob("*.jsonl")):
            return folder
        guessed = projects_dir() / slug_of(folder.resolve())
        if guessed.is_dir():
            print(f"'{target}' is a project folder: using the transcripts of {guessed.name}", file=sys.stderr)
            return guessed
        return folder
    return None


def list_slugs():
    base = projects_dir()
    if not base.is_dir():
        print(f"No transcript folder at {base} (check CLAUDE_CONFIG_DIR)", file=sys.stderr)
        return 1
    print(f"Available slugs in {base}:\n")
    for folder in sorted(base.iterdir()):
        if folder.is_dir():
            print(f"  {len(main_files(folder)):>4} sessions  {folder.name}")
    return 0


def is_inside(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def output_path(out: str, in_project: bool, project, slug: str):
    """Where to write the report. Outside the measured project, unless explicitly requested:
    a report left in the repository dirties it and carries its path around."""
    path = Path(out).expanduser()
    if in_project:
        return path, None
    if not path.is_absolute():
        path = config_dir() / "workflow-audit" / path
    roots = [project] if project else []
    cwd = Path.cwd()
    if slug_of(cwd.resolve()) == slug:
        roots.append(cwd)
    for root in roots:
        if is_inside(path, root):
            return None, (
                f"--out would end up inside the measured project ({root}). "
                "Choose a path outside it, or add --in-project if you really want it there."
            )
    return path, None


def build_parser():
    parser = argparse.ArgumentParser(
        prog="workflow_audit.py",
        description=(
            "Measures from Claude Code transcripts where a project's context and round-trips go "
            "and writes a numbers-only Markdown report. Without arguments it lists the available slugs."
        ),
        epilog=(
            "Exit: 0 report produced, 1 no records to measure, 2 wrong arguments, "
            "3 transcript format not recognized. "
            "Transcripts are looked up in $CLAUDE_CONFIG_DIR/projects, otherwise in ~/.claude/projects."
        ),
    )
    parser.add_argument(
        "target", nargs="?",
        help="project slug, transcript folder, or project folder",
    )
    parser.add_argument(
        "--project", metavar="DIR",
        help="project folder: adds the hot path (section 5) and helps find the memory",
    )
    parser.add_argument(
        "--out", metavar="FILE",
        help="write the report to a file; a relative name ends up in <config>/workflow-audit/",
    )
    parser.add_argument(
        "--in-project", action="store_true",
        help="with --out: accept a path inside the measured project (relative to the current folder)",
    )
    parser.add_argument(
        "--top", metavar="N", type=positive_int, default=DEFAULT_TOP,
        help=f"rows per table (default {DEFAULT_TOP})",
    )
    return parser


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):  # Windows console: avoids UnicodeEncodeError
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.target:
        return list_slugs()

    folder = resolve_target(args.target)
    if folder is None:
        parser.error(f"folder not found: {args.target} (run without arguments to list the slugs)")

    project = Path(args.project) if args.project else None
    if project and not project.is_dir():
        parser.error(f"--project is not a folder: {project}")

    seen = set()
    main_stats = analyze(main_files(folder), seen)
    sub_stats = analyze(subagent_files(folder), seen)
    if main_stats["records"] + sub_stats["records"] == 0:
        print(
            f"No records to measure in {folder}: it is not a transcript folder, or it is empty. "
            "Run the script without arguments to see the available slugs.",
            file=sys.stderr,
        )
        return 1

    fatal, warnings = format_check(main_stats, sub_stats)
    if fatal:
        print(
            f"Transcript format not recognized in {folder}: no numbers produced.\n"
            + "".join(f"  - {reason}\n" for reason in fatal)
            + f"The format is internal to Claude Code and changes between versions; this script was "
            f"tested on {TESTED_VERSION}. Use /context and /skill-doctor for the current session.",
            file=sys.stderr,
        )
        return 3

    memory_dir, memory_note = find_memory(folder, project)
    memory = memory_weight(memory_dir) if memory_dir else None
    text = render(
        main_stats, sub_stats, len(orphaned_files(folder)),
        project, memory, memory_note, folder.name, args.top, warnings,
    )

    if not args.out:
        sys.stdout.write(text)
        return 0
    path, problem = output_path(args.out, args.in_project, project, folder.name)
    if problem:
        parser.error(problem)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print(f"Report written: {path}  ({len(text):,} chars)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
