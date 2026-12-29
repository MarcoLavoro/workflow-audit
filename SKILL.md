---
name: workflow-audit
description: >-
  Audits HOW you work on a project, not its code: measures from Claude Code transcripts where tokens and round-trips go (context injected every session, skill listing, empty calls, re-read files, memory, hot path) and writes an .md report with actions ranked by tokens saved. Use it for "do a retro", "I'm using too many tokens", "session startup costs too much", "I have too many skills", "is this skill worth its cost", «fai una retro», «consumo troppi token», «ho troppe skill», «quali file rileggo», and to measure before/after an optimization. NOT for the project's code (→ cleanup-discipline) nor for mapping its architecture (→ project-mapper).
---

# Workflow audit

An audit of the method. It produces an `.md` file with the actions, each with its number next to it.

> **The rule that makes this skill useful**: no action is proposed without the number that
> justifies it. Without numbers you get generic recommendations, and those change nothing.

**Language**: reply and write the final report in the user's language. The script's output is
in English: translate the labels, never the numbers.

## What it adds to the built-in tools

When Claude Code's own commands are enough, use those: `/context` says what fills the window
**now**; `/skill-doctor` how much each skill weighs and which ones stay listed without ever
starting; `/insights` tells how you work, not the tokens.

This skill covers the rest: **a whole project over all the sessions still on disk**, crossing
transcripts, memory and hot path; it also counts deferred tools, MCP instructions, empty calls
and re-read files; and it leaves **a file**, so a before/after comparison is possible.

## Procedure

### Step 1 - Measure

```bash
# no arguments: list the slugs and their sessions
python "${CLAUDE_SKILL_DIR}/scripts/workflow_audit.py"

# quick retro: numbers on stdout, no file
python "${CLAUDE_SKILL_DIR}/scripts/workflow_audit.py" <slug>

# full audit: the report of the numbers goes to a file
python "${CLAUDE_SKILL_DIR}/scripts/workflow_audit.py" <slug> --project <project-folder> --out AUDIT.md
```

`${CLAUDE_SKILL_DIR}` is this skill's folder: the script is not in the project, so a relative
path would not find it. Where `python` doesn't exist it is called `python3`.

- **Slug**: the project path with every non-alphanumeric character turned into `-`
  (`C:\demo\shop` → `C--demo-shop`), under `~/.claude/projects/` or `$CLAUDE_CONFIG_DIR/projects/`.
  Don't guess it: list them.
- **`--project`** adds the hot path (`CLAUDE.md`, `.claude/rules/`, `pmap/`) and helps find
  the memory. Without it that section is skipped and the rest works.
- **`--out`** with a relative name writes to `<config>/workflow-audit/`: inside the project
  the report would end up in the path it measures. `--in-project` if you really want it there.
- **Exit 1** = no records. **Exit 3** = transcript format not recognized, no numbers: report
  the message and point to `/context` and `/skill-doctor`, don't estimate by eye.

It takes **at least ten sessions or so** for the numbers to mean something. Below that, noise
beats signal: say so, instead of producing a report that looks solid.

**Quick retro or full audit?** "Do a retro", "where does the context go", "did the change
work?" → Step 1 on stdout is enough: report the counts (not impressions) and stop there. The
report with the actions (Steps 2-4) is for when the user asks what to change.
Always read a number as **size × frequency**: a 13,000-char skill body loaded once is
irrelevant, loaded 119 times it weighs ~400,000 tokens.

### Step 2 - Read the other two sources

You read these two yourself, because they take judgment:

- **Memory**: section 6 of the report gives the folder (or says why it wasn't found). Open the
  files, don't just look at sizes: look for project state disguised as fact, bulky technical
  references, facts the repo already records.
- **The hot path** (`CLAUDE.md`, rules, hooks in `settings*.json`, `pmap/INDEX.md`): look at
  **what it says**, not how much it weighs. Does this rule trigger by itself, or is it prose
  somebody has to remember to apply?

### Step 3 - Diagnose

Read `references/rubric.md`: every item in the report has a threshold and a remedy. Sort by
**tokens saved**, not by perceived severity. Two traps make a report wrong: **overlapping
savings** (one plugin turned off lowers several items at once: count it once) and
**percentages without volume** (75% empty over 4 calls is not a problem).

### Step 4 - Write the report

Start from `assets/report_template.md`. The numbers file from Step 1 is the attachment: cite
it, don't retype it, and save the report next to it, not in the project. The **starting
number** goes at the top, otherwise a later comparison is impossible.

### Step 5 - Measure again

The value is in the **delta**: after the changes, same command and compare the TOTAL row
(`TOTALE` in reports made by the earlier Italian version). Every ~20 sessions.

## Boundaries

- **Not a code audit**: no quality, bugs or architecture (→ `cleanup-discipline`,
  `project-mapper`, if installed).
- **It doesn't touch the project and doesn't apply the changes.** Turning off plugins,
  disconnecting MCP servers and splitting skills are the user's decisions, and some of them
  change the environment of every project.

## With the other skills of the system

It works on its own. The rubric cites principles P1-P12 of `workflow-principles`: if installed
next to this one, the text is in `../workflow-principles/references/principles.md`; if not,
every item of the rubric still spells out the remedy.

## Limits

- The transcript format is **internal** to Claude Code and can change with every version
  (script tested on 2.1.358). If the report starts with "format checks", pass them on before
  the numbers: they say which sections are not reliable.
- Transcripts older than 30 days are deleted (`cleanupPeriodDays`): the report covers what is left.
- "Weight" = characters ÷ 4, an estimate of what enters context. Tokens counted by the API are
  in section 8.
- Subagents are counted separately (section 7), never added to the sessions.
- Report **format v2**: user turns, empty calls and read errors can't be compared with v1 reports.
- Thresholds = calibrated on one sample; savings = a **forecast**: only measuring again confirms it.

## Files in this skill

- `scripts/workflow_audit.py`: measures and writes the report of the numbers
- `references/rubric.md`: open it at Step 3, number → threshold → remedy
- `assets/report_template.md`: open it at Step 4, structure of the final report
