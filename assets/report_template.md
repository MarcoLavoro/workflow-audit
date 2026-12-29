<!-- Write the report in the user's language: translate headings and labels too. Delete this line. -->
# Workflow audit: <PROJECT NAME>

**Date**: <YYYY-MM-DD> · **Sessions measured**: <N> · **Report format**: v2 ·
**Full numbers**: `<attached-file>.md`

**Format checks**: <copied from the top of the numbers file, or "none">

## Starting number

> To be cited at the next measurement, otherwise no comparison is possible. Compare only with
> reports in the same format.

| Item | Now |
|---|---:|
| Injected context per session (estimated weight) | **<N> tokens** |
| Injected context over the period (estimated weight) | **<N> tokens** |
| Skills in the listing / never used | **<N> / <N>** |
| Identical repeated reads | **<N>** |
| Hot path, total multiplied | **<N> tokens** |
| Cache read per request (section 8, counted by the API) | **<N> tokens** |

## Actions, ranked by tokens saved

> Every action carries its number. The saving is a **forecast**: only measuring again confirms it.

### 1. <action>: estimated ~<N> tokens/session

- **Measured**: <the number from the report, with the section it comes from>
- **Why**: <what is wrong, in one sentence; the principle code only if `workflow-principles` is installed, e.g. P8 fixed startup cost>
- **How**: <concrete steps>
- **Risk**: <what is lost, or "none">

### 2. <action>: estimated ~<N> tokens/session

<same>

### 3. <action>: estimated ~<N> tokens/session

<same>

## Seen and left alone

> As useful as the list above: it says this was looked at and discarded, not forgotten.

| Item | Number | Why no action |
|---|---:|---|
| <item> | <N> | <volume too low / not actionable / the remedy costs more than the problem> |

## Project memory

- Files: **<N>** · `MEMORY.md`: **<N> chars**, <N> lines (or: not measured, <reason given by the script>)
- <one line for each problematic file, with what to do about it>
- Healthy: <list of the files that are fine>

## Hot path

| File | Chars | Over threshold? | Remedy |
|---|---:|---|---|
| `<file>` | <N> | <yes/no> | <what> |

**Prose versus hooks**: <which CLAUDE.md rules should be hooks because they really have to
hold, and which can stay prose because they only help understanding>

## Subagents

<files, calls, injected context from section 7; "none" if the section is missing>

## Overlaps counted only once

> State which savings add up and which don't, otherwise the total is inflated.

<e.g. "actions 1 and 2 act on the same plugin: the combined saving is ~N tokens, not the sum">

## What to measure again

```bash
python "<folder of the workflow-audit skill>/scripts/workflow_audit.py" <slug> --project <folder> --out AUDIT-<date>.md
```

The file goes to `<config>/workflow-audit/`, next to the earlier reports. Compare the **TOTAL**
row of section 1 and, in section 8, the numbers **per request**. Every ~20 sessions.

---

**Limits of this report**: "weights" are estimates at ~4 chars per token; only section 8 is read
from the API. It covers the transcripts still on disk (normally the last 30 days), in a format
internal to Claude Code that can change. The rubric's thresholds are calibrated on one sample,
not truths. A forecast saving is not a measured saving. <other limits specific to this case>
