#!/usr/bin/env python3
"""Audit del flusso di lavoro dai transcript di Claude Code, in formato Markdown.

Misura DOVE se ne vanno contesto e round-trip su un progetto e scrive un referto .md
con i soli numeri: l'interpretazione la aggiunge la skill leggendo `references/rubric.md`.

Parte dalla voce che lavorando non si vede: il contesto iniettato dagli attachment
(elenco skill, tool differiti, agent, istruzioni MCP, reminder).

I transcript si cercano in `<config>/projects/`, dove <config> e' la variabile
d'ambiente CLAUDE_CONFIG_DIR se impostata, altrimenti `~/.claude`.

Uso:
    python workflow_audit.py                         # elenca gli slug disponibili
    python workflow_audit.py <slug-o-cartella> [--project DIR] [--out FILE] [--top 15]

Senza --out il referto va su stdout. Con --out va su file: un nome relativo finisce in
`<config>/workflow-audit/`, fuori dal progetto misurato (vedi --in-project).

Uscita: 0 referto prodotto · 1 nessun record da misurare · 2 argomenti sbagliati ·
3 formato dei transcript non riconosciuto (nessun numero prodotto).

Il formato dei transcript e' interno a Claude Code e puo' cambiare a ogni versione:
questo script e' stato provato sulla 2.1.358. Solo libreria standard.
"""

import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

# Cambia quando cambia il significato di una voce: due referti con numero diverso
# non si confrontano riga per riga.
REPORT_FORMAT = 2
TESTED_VERSION = "2.1.358"  # versione di Claude Code su cui la forma dei record e' stata controllata
KNOWN_TYPES = ("user", "assistant", "attachment", "system")

# Un risultato piu' corto di questo e' trattato come "a vuoto": la chiamata e' costata
# un round-trip e non ha portato informazione.
# MODIFICABILE: cambiarla rende il referto non confrontabile con quelli precedenti.
EMPTY_RESULT_MAX_CHARS = 80

# "A vuoto" ha senso solo per i tool che si chiamano per ottenere informazione: un Edit
# o un Write riusciti rispondono con una riga corta, e non sono un giro perso.
EMPTY_TOOLS = ("Grep", "Glob", "Read", "Bash")

# Tool che falliscono con "has not been read yet" quando il file non e' stato letto prima.
WRITE_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")

# Peso in contesto: stima in caratteri / 4. Dice quanto occupa cio' che viene iniettato,
# non quanto e' stato speso. Il consumo vero e' nella sezione 8, letto da `message.usage`.
CHARS_PER_TOKEN = 4

# Inizio del record isMeta che contiene il corpo di una skill caricata in contesto.
SKILL_BODY_PREFIX = "Base directory for this skill:"

# Inizio dei messaggi utente che non sono stati scritti da una persona.
COMMAND_PREFIXES = ("<command-name>", "<command-message>", "<local-command")
SYNTHETIC_PREFIXES = ("<task-notification",)

USAGE_FIELDS = (
    ("input_tokens", "Input"),
    ("cache_creation_input_tokens", "Scrittura cache"),
    ("cache_read_input_tokens", "Lettura cache"),
    ("output_tokens", "Output"),
)

DEFAULT_TOP = 15


# --------------------------------------------------------------------------- percorsi

def config_dir() -> Path:
    """Cartella di configurazione: rispetta CLAUDE_CONFIG_DIR (profili diversi da ~/.claude)."""
    config = os.environ.get("CLAUDE_CONFIG_DIR")
    return Path(config) if config else Path.home() / ".claude"


def projects_dir() -> Path:
    return config_dir() / "projects"


def slug_of(path: Path) -> str:
    """Nome della cartella dei transcript: ogni carattere non alfanumerico diventa `-`.

    Oltre i 200 caratteri Claude Code tronca e aggiunge un hash: quel caso non e' riprodotto.
    """
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))


def is_orphaned(path: Path) -> bool:
    return ".orphaned-" in path.name


def main_files(folder: Path):
    return sorted(p for p in folder.glob("*.jsonl") if not is_orphaned(p))


def orphaned_files(folder: Path):
    return sorted(p for p in folder.glob("*.jsonl") if is_orphaned(p))


def subagent_files(folder: Path):
    """`<slug>/<sessionId>/subagents/agent-*.jsonl`, anche annidati."""
    found = folder.glob("*/subagents/**/agent-*.jsonl")
    return sorted(p for p in found if not is_orphaned(p))


def git_root(start: Path):
    for candidate in (start, *start.parents):
        if (candidate / ".git").exists():
            return candidate
    return None


# --------------------------------------------------------------------------- lettura

def iter_records(files, problems):
    """Ogni riga di ogni file. Le righe malformate e i file illeggibili si saltano, ma si
    contano in `problems`: il referto li dichiara invece di tacerli."""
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
    """Il campo content a volte e' stringa, a volte lista di blocchi, a volte assente."""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return " ".join(
            str(part.get("text", "")) for part in value if isinstance(part, dict)
        )
    return ""


def size_of(value):
    """Peso in char di un contenuto di forma ignota: i dict si pesano serializzati."""
    text = text_of(value)
    if text:
        return len(text)
    return len(json.dumps(value)) if value is not None else 0


def short_path(path):
    """Cartella/nome: il solo nome non distingue i tanti SKILL.md fra loro."""
    parts = [p for p in re.split(r"[\\/]+", str(path)) if p]
    return "/".join(parts[-2:]) if len(parts) > 1 else str(path)


def chars_of(path: Path) -> int:
    """Caratteri, non byte: un file con accenti pesa meno di quanto dice la sua dimensione."""
    try:
        return len(path.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return 0


def skill_name_from_body(record, text):
    """Nome della skill caricata: dal campo `invokedSkill`, altrimenti dalla prima riga."""
    invoked = record.get("invokedSkill")
    if isinstance(invoked, dict) and invoked.get("name"):
        return str(invoked["name"])
    first_line = text[len(SKILL_BODY_PREFIX):].split("\n", 1)[0].strip()
    parts = [p for p in re.split(r"[\\/]+", first_line) if p]
    return parts[-1] if parts else "?"


def classify_user_text(record, text):
    """'human' se il messaggio l'ha scritto una persona, altrimenti il motivo."""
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
    """Conta su un gruppo di file. `seen_uuids` evita di contare due volte lo stesso record
    quando una sessione ripresa o biforcata ne ricopia la storia in un altro file."""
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
        # --- Spie sul formato: servono a format_check, non al referto dei numeri.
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

        # --- Contesto iniettato: nessuno lo chiede, arriva da solo.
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

        # I record `api-request-*` ricopiano i messaggi gia' contati: solo user e assistant.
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
                # --- Corpo di una skill caricata in contesto.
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
            # --- Consumo vero: un messaggio e' spezzato in piu' record con lo stesso id.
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
    """Porta i nomi alla forma dell'elenco (`plugin:skill`): il corpo caricato e il tool
    `Skill` a volte dicono solo `skill`, e senza questo la stessa skill starebbe su due righe."""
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


# --------------------------------------------------------------------------- file su disco

def has_paths_filter(path: Path) -> bool:
    """Una regola con `paths:` nel frontmatter si carica solo sui file che corrispondono."""
    try:
        head = path.read_text(encoding="utf-8", errors="replace")[:2000]
    except OSError:
        return False
    match = re.match(r"^\ufeff?---\r?\n(.*?)\r?\n---", head, re.S)
    return bool(match and re.search(r"^paths\s*:", match.group(1), re.M))


def hot_path(project: Path):
    """File letti a ogni sessione. Ritorna (etichetta, char, moltiplicato, nota)."""
    rows = []

    def add(label, path, multiplied, note):
        if path.is_file():
            rows.append((label, chars_of(path), multiplied, note))

    always = "in contesto a ogni sessione"
    add("CLAUDE.md", project / "CLAUDE.md", True, always)
    add(".claude/CLAUDE.md", project / ".claude" / "CLAUDE.md", True, always)
    add("CLAUDE.local.md", project / "CLAUDE.local.md", True, always)
    rules = project / ".claude" / "rules"
    if rules.is_dir():
        for rule in sorted(rules.rglob("*.md")):
            label = ".claude/rules/" + rule.relative_to(rules).as_posix()
            if has_paths_filter(rule):
                add(label, rule, False, "ha `paths:`: si carica solo sui file che corrispondono")
            else:
                add(label, rule, True, always)
    add("<config>/CLAUDE.md", config_dir() / "CLAUDE.md", True, "CLAUDE.md dell'utente: in contesto in ogni progetto")
    has_claude_md = any(
        (project / rel).is_file() for rel in ("CLAUDE.md", ".claude/CLAUDE.md", "CLAUDE.local.md")
    )
    if has_claude_md:
        add("AGENTS.md", project / "AGENTS.md", False, "non letto da solo: c'è un CLAUDE.md")
    else:
        add("AGENTS.md", project / "AGENTS.md", True, "letto al posto del CLAUDE.md che manca")
    for base in ("pmap", ".claude/pmap"):
        by_rule = "letto a ogni sessione per regola della mappa"
        add(f"{base}/INDEX.md", project / base / "INDEX.md", True, by_rule)
        add(f"{base}/STATUS.md", project / base / "STATUS.md", True, by_rule)
        add(f"{base}/CHANGELOG.md", project / base / "CHANGELOG.md", False,
            "append-only: si cerca, non si legge intero")
    for rel in (".claude/settings.json", ".claude/settings.local.json"):
        add(rel, project / rel, False, "configurazione: non entra in contesto")
    return rows


def memory_setting(project):
    """`autoMemoryDirectory` dalle impostazioni utente e locali. Quello scritto nel
    `.claude/settings.json` del repository non viene onorato da Claude Code, quindi si salta."""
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
    """Cartella della memoria e da dove la si e' dedotta, oppure (None, motivo).

    La memoria e' per repository git, i transcript per cartella di lavoro: lavorando da una
    sottocartella i due slug non coincidono, e senza --project non c'e' modo di risalire.
    """
    configured, source = memory_setting(project)
    if configured is not None:
        if configured.is_dir():
            return configured, f"`autoMemoryDirectory` in `{source.name}`"
        return None, f"`autoMemoryDirectory` punta a una cartella che non esiste (`{source.name}`)"
    beside = folder / "memory"
    if beside.is_dir():
        return beside, "accanto ai transcript"
    if project:
        root = git_root(project.resolve())
        if root is not None:
            candidate = projects_dir() / slug_of(root) / "memory"
            if candidate.is_dir():
                return candidate, f"radice del repository git (`{slug_of(root)}`)"
        return None, "nessuna cartella `memory` né accanto ai transcript né per la radice git del progetto"
    return None, (
        "nessuna cartella `memory` accanto ai transcript. La memoria è per repository git: "
        "se questi transcript vengono da una sottocartella, ripeti con `--project <cartella>`"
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


# --------------------------------------------------------------------------- referto

def tokens(chars):
    return chars // CHARS_PER_TOKEN


def tool_table(add, stats, top):
    add("| Tool | Chiamate | A vuoto | % a vuoto |")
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
    """Il formato dei transcript e' interno a Claude Code e puo' cambiare. Qui si decide se i
    numeri sono affidabili: `fatal` = non produrre il referto, `warnings` = dichiararlo in testa."""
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
            f"{records:,} record letti, ma nessuno dei tipi attesi "
            f"({', '.join(KNOWN_TYPES)}). Tipi trovati: {seen}."
        )
    elif assistants == 0:
        fatal.append(
            f"{records:,} record letti, ma nessuna risposta del modello (record `assistant`): "
            "non c'è una sessione da misurare, oppure i record hanno cambiato nome."
        )
    elif with_blocks == 0:
        fatal.append(
            f"{assistants:,} record `assistant`, ma in nessuno `message.content` è una lista di "
            "blocchi: tool, letture e skill non si possono contare."
        )

    if problems["malformed_lines"]:
        warnings.append(
            f"Righe non leggibili come JSON, saltate: {problems['malformed_lines']:,} "
            "(una per file è normale se la sessione era in scrittura; molte no)."
        )
    if problems["unreadable_files"]:
        warnings.append(f"{problems['unreadable_files']:,} file non apribili, saltati.")
    if assistants and main["requests"] + sub["requests"] == 0:
        warnings.append("Nessun campo `usage` nei record `assistant`: la sezione 8 non è misurata.")
    if tools and results == 0:
        warnings.append(
            f"{tools:,} chiamate a tool ma nessun risultato trovato: «a vuoto» ed errori di "
            "lettura (sezione 3) non sono misurati."
        )
    elif results and matched < results / 2:
        warnings.append(
            f"Solo {matched:,} risultati su {results:,} si collegano alla loro chiamata: "
            "«a vuoto» ed errori di lettura (sezione 3) sono sottostimati."
        )
    if main["sessions"] and not main["attach_count"]:
        warnings.append(
            "Nessun record `attachment` nelle sessioni: la sezione 1 è vuota perché il dato "
            "manca, non perché il contesto iniettato sia zero."
        )
    elif main["attach_count"] and not main["skill_listing_sizes"]:
        warnings.append(
            "Nessun `skill_listing` tra gli attachment: la sezione 2 non sa quali skill erano "
            "in elenco (nessuna skill installata, oppure la voce ha cambiato nome)."
        )
    unknown = records - known
    if records and known and unknown > records / 2:
        seen = ", ".join(f"`{n}`" for n, _ in types.most_common(8) if n not in KNOWN_TYPES)
        warnings.append(f"{unknown:,} record su {records:,} sono di tipi non letti da questo script: {seen}.")
    newer = sorted((v for v in versions if version_key(v) > version_key(TESTED_VERSION)), key=version_key)
    if newer:
        warnings.append(
            f"Transcript scritti da Claude Code fino alla {newer[-1]}; lo script è stato provato "
            f"sulla {TESTED_VERSION}. Se una sezione esce vuota o strana, sospetta il formato."
        )
    return fatal, warnings


def render(main, sub, n_orphaned, project, memory, memory_note, slug, top, warnings=()):
    lines = []
    add = lines.append
    sessions = len(main["sessions"]) or main["files"]
    n_sessions = max(sessions, 1)

    add(f"# Audit del flusso di lavoro - `{slug}`")
    add("")
    add("Solo numeri misurati. Interpretazione e azioni: `references/rubric.md`.")
    add(f"Formato del referto: **v{REPORT_FORMAT}** (si confronta solo con referti dello stesso formato).")
    add("")
    add(
        f"- Sessioni: **{sessions}** · turni scritti dall'utente: **{main['user_turns']}**"
        f" · comandi slash: {main['commands']} · compattazioni: {main['compactions']}"
    )
    add(
        f"- File letti: {main['files']} di sessione, {sub['files']} di sottoagenti (sezione 7)"
        f" · file `*.orphaned-*` esclusi: {n_orphaned}"
        f" · record ripetuti saltati: {main['duplicates'] + sub['duplicates']}"
    )
    durations = main["durations"]
    if durations:
        add(
            f"- Durata turno: media **{sum(durations) / len(durations) / 1000:.0f} s**"
            f" su {len(durations)} turni misurati"
        )
    if warnings:
        add("")
        add("**Controlli sul formato: da leggere prima dei numeri**")
        add("")
        for warning in warnings:
            add(f"- {warning}")
    add("")

    # --- La voce che lavorando non si vede.
    add("## 1. Contesto iniettato automaticamente")
    add("")
    add("Arriva senza che nessuno lo chieda. Ordinato per totale, non per singolo.")
    add("«Peso» = caratteri ÷ 4: stima di quanto occupa in contesto, non di quanto è costato.")
    add("")
    add("| Voce | Volte | Char totali | Peso (~token) | Char medio | Per sessione |")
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
        f"| **TOTALE** | | **{total_injected:,}** | **{tokens(total_injected):,}** |"
        f" | **{tokens(total_injected // n_sessions):,} tok** |"
    )
    add("")

    # --- Skill: quanto pesano e chi le ha fatte partire.
    add("## 2. Skill: costo contro uso")
    add("")
    listed = main["listed_skills"] | sub["listed_skills"]
    sizes = main["skill_listing_sizes"]
    if sizes:
        add(
            f"L'elenco delle skill è stato iniettato **{len(sizes)} volte**,"
            f" in media **{sum(sizes) // len(sizes):,} char**"
            f" (peso ~{tokens(sum(sizes) // len(sizes)):,} token) a volta."
            f" Sono **{len(listed)}** skill nell'elenco."
        )
        add("")
    loads = resolve_skill_names(main["skill_loads"], listed)
    load_chars = resolve_skill_names(main["skill_load_chars"], listed)
    via_tool = resolve_skill_names(main["skill_tool_calls"], listed)
    if load_chars or via_tool:
        add("| Skill | Corpo (char) | Caricata | Via tool `Skill` | A mano | Char totali | Peso (~token) |")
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
            "«Via tool `Skill`» = l'ha fatta partire il modello. «A mano» = caricamenti che non"
            " passano dal tool (comando `/nome` scritto dall'utente): caricata − via tool."
        )
        add("")
    used = set(loads) | set(via_tool)
    used |= set(resolve_skill_names(sub["skill_loads"], listed))
    used |= set(resolve_skill_names(sub["skill_tool_calls"], listed))
    never = sorted(n for n in listed if n not in used)
    if never:
        add(
            f"**Mai usate su questo progetto: {len(never)} su {len(listed)}.**"
            " Pesano solo nell'elenco."
            " Raggruppate per plugin, perché si disattivano per plugin, non per skill:"
        )
        add("")
        groups = defaultdict(list)
        for name in never:
            source, _, leaf = name.rpartition(":")
            groups[source or "(installate localmente)"].append(leaf)
        add("| Plugin / origine | Skill mai usate | Nomi |")
        add("|---|---:|---|")
        for source, leaves in sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            add(f"| `{source}` | {len(leaves)} | {', '.join(sorted(leaves))} |")
        add("")

    # --- Round-trip persi.
    add("## 3. Round-trip: chiamate che non hanno portato informazione")
    add("")
    tool_table(add, main, top)
    add(
        f"«A vuoto» si conta solo per {', '.join(f'`{t}`' for t in EMPTY_TOOLS)}:"
        " gli altri tool rispondono corto anche quando riescono."
    )
    add(
        f"Errori `has not been read yet`: **{main['not_read_errors']}**"
        " (solo risultati in errore di un tool di scrittura: una modifica tentata prima della lettura)."
    )
    add("")

    # --- Riletture.
    add(f"## 4. File più riletti (primi {top})")
    add("")
    repeats_by_file = Counter()
    for (_session, path, _offset, _limit), count in main["read_ranges"].items():
        if count > 1:
            repeats_by_file[path] += count - 1
    add("| File | Letture | Sessioni | Per sessione | Ripetute identiche |")
    add("|---|---:|---:|---:|---:|")
    for path, count in main["reads"].most_common(top):
        add(
            f"| `{short_path(path)}` | {count} | {len(main['read_sessions'][path])} |"
            f" {count / n_sessions:.1f} | {repeats_by_file.get(path, 0)} |"
        )
    add("")
    add(
        f"Letture ripetute identiche, tutti i file: **{sum(repeats_by_file.values())}**"
        " (stessa sessione, stesso file, stesso intervallo, dalla seconda in poi)."
    )
    add("Conta le sole chiamate `Read`: con `Grep` ed `Edit` il numero sale e non è confrontabile.")
    add("")

    # --- Percorso caldo.
    if project:
        rows = hot_path(project)
        add("## 5. Percorso caldo: letto a ogni sessione")
        add("")
        if rows:
            add("| File | Char | Peso (~token) | × sessioni | Nota |")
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
                f"| **TOTALE moltiplicato** | **{total:,}** | **{tokens(total):,}** |"
                f" **{tokens(total) * n_sessions:,} tok** | |"
            )
        else:
            add(f"Nessuno dei file del percorso caldo trovato in `{project}`.")
        add("")

    # --- Memoria.
    add("## 6. Memoria di progetto")
    add("")
    if memory:
        add(f"Cartella trovata: {memory_note}.")
        add(
            f"`MEMORY.md`: **{memory['index_chars']:,} char**, {memory['index_lines']} righe"
            f" (peso ~{tokens(memory['index_chars']):,} token), in contesto a ogni sessione"
            f" = {tokens(memory['index_chars']) * n_sessions:,} token su {n_sessions} sessioni."
        )
        add("")
        if memory["facts"]:
            add(f"Fatti in memoria: **{len(memory['facts'])}**")
            add("")
            add("| File | Char |")
            add("|---|---:|")
            for name, size in sorted(memory["facts"], key=lambda x: (-x[1], x[0])):
                add(f"| `{name}` | {size:,} |")
            add("")
    else:
        add(f"**Sezione saltata**: {memory_note}.")
        add("")

    # --- Sottoagenti.
    add("## 7. Sottoagenti (contati a parte)")
    add("")
    if sub["files"]:
        injected = sum(sub["attach_chars"].values())
        add(
            f"- File: **{sub['files']}** · chiamate a tool: **{sum(sub['tools'].values())}**"
            f" · contesto iniettato: {injected:,} char (peso ~{tokens(injected):,} token)"
        )
        add("")
        tool_table(add, sub, top)
    else:
        add("Nessun file di sottoagente in questa cartella.")
        add("")

    # --- Consumo letto dal transcript.
    add("## 8. Token contati dall'API (letti dal transcript)")
    add("")
    if main["requests"] + sub["requests"] == 0:
        add("**Non misurata**: nei record non c'è il campo `usage`. Non vuol dire zero token.")
        add("")
    else:
        add("| | Richieste | " + " | ".join(label for _, label in USAGE_FIELDS) + " |")
        add("|---|---:|" + "---:|" * len(USAGE_FIELDS))
        add(usage_row("Sessioni", main))
        add(usage_row("Sottoagenti", sub))
        add("")
    add(
        "Somma di `message.usage`, un conteggio per richiesta (i record con lo stesso id valgono uno)."
        " «Lettura cache» è contesto riletto a ogni richiesta: cresce con la lunghezza della sessione."
        " Non si somma ai pesi delle sezioni 1, 2, 5 e 6, che dicono cosa entra in contesto,"
        " non quante volte viene riletto. Nessun prezzo: dipende dal modello e dal piano."
    )
    add("")

    add("---")
    add("")
    add("**Limiti**: il formato dei transcript è interno a Claude Code e può cambiare a ogni versione.")
    add("I transcript più vecchi di 30 giorni (`cleanupPeriodDays`) non ci sono più: il referto copre ciò che resta.")
    add(f"Script provato sulla {TESTED_VERSION}: i controlli sul formato in testa dicono se qualcosa non torna.")
    add("Gli `@import` dei CLAUDE.md non sono seguiti.")
    add(f"«A vuoto» = risultato sotto {EMPTY_RESULT_MAX_CHARS} char: è una soglia, non una verità.")
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- riga di comando

def positive_int(value):
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"serve un numero intero, non «{value}»")
    if number < 1:
        raise argparse.ArgumentTypeError("deve essere almeno 1")
    return number


def resolve_target(target: str):
    """Slug, cartella di transcript, oppure cartella di progetto (si risale al suo slug)."""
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
            print(f"«{target}» è una cartella di progetto: uso i transcript di {guessed.name}", file=sys.stderr)
            return guessed
        return folder
    return None


def list_slugs():
    base = projects_dir()
    if not base.is_dir():
        print(f"Nessuna cartella dei transcript in {base} (controlla CLAUDE_CONFIG_DIR)", file=sys.stderr)
        return 1
    print(f"Slug disponibili in {base}:\n")
    for folder in sorted(base.iterdir()):
        if folder.is_dir():
            print(f"  {len(main_files(folder)):>4} sessioni  {folder.name}")
    return 0


def is_inside(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def output_path(out: str, in_project: bool, project, slug: str):
    """Dove scrivere il referto. Fuori dal progetto misurato, salvo richiesta esplicita:
    un referto lasciato nel repository lo sporca e ne porta in giro il percorso."""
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
                f"--out finirebbe dentro il progetto misurato ({root}). "
                "Scegli un percorso esterno, oppure aggiungi --in-project se lo vuoi proprio lì."
            )
    return path, None


def build_parser():
    parser = argparse.ArgumentParser(
        prog="workflow_audit.py",
        description=(
            "Misura dai transcript di Claude Code dove vanno contesto e round-trip di un progetto "
            "e scrive un referto Markdown di soli numeri. Senza argomenti elenca gli slug disponibili."
        ),
        epilog=(
            "Uscita: 0 referto prodotto, 1 nessun record da misurare, 2 argomenti sbagliati, "
            "3 formato dei transcript non riconosciuto. "
            "I transcript si cercano in $CLAUDE_CONFIG_DIR/projects, altrimenti in ~/.claude/projects."
        ),
    )
    parser.add_argument(
        "target", nargs="?",
        help="slug del progetto, cartella dei transcript, oppure cartella del progetto",
    )
    parser.add_argument(
        "--project", metavar="DIR",
        help="cartella del progetto: aggiunge il percorso caldo (sezione 5) e aiuta a trovare la memoria",
    )
    parser.add_argument(
        "--out", metavar="FILE",
        help="scrive il referto su file; un nome relativo finisce in <config>/workflow-audit/",
    )
    parser.add_argument(
        "--in-project", action="store_true",
        help="con --out: accetta un percorso dentro il progetto misurato (relativo alla cartella corrente)",
    )
    parser.add_argument(
        "--top", metavar="N", type=positive_int, default=DEFAULT_TOP,
        help=f"righe per tabella (default {DEFAULT_TOP})",
    )
    return parser


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):  # console Windows: evita UnicodeEncodeError
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.target:
        return list_slugs()

    folder = resolve_target(args.target)
    if folder is None:
        parser.error(f"cartella non trovata: {args.target} (senza argomenti elenco gli slug)")

    project = Path(args.project) if args.project else None
    if project and not project.is_dir():
        parser.error(f"--project non è una cartella: {project}")

    seen = set()
    main_stats = analyze(main_files(folder), seen)
    sub_stats = analyze(subagent_files(folder), seen)
    if main_stats["records"] + sub_stats["records"] == 0:
        print(
            f"Nessun record da misurare in {folder}: non è una cartella di transcript, oppure è vuota. "
            "Lancia lo script senza argomenti per vedere gli slug disponibili.",
            file=sys.stderr,
        )
        return 1

    fatal, warnings = format_check(main_stats, sub_stats)
    if fatal:
        print(
            f"Formato dei transcript non riconosciuto in {folder}: nessun numero prodotto.\n"
            + "".join(f"  - {reason}\n" for reason in fatal)
            + f"Il formato è interno a Claude Code e cambia tra le versioni; questo script è stato "
            f"provato sulla {TESTED_VERSION}. Usa /context e /skill-doctor per la sessione in corso.",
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
    print(f"Referto scritto: {path}  ({len(text):,} char)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
