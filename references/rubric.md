# Rubric: from the number to the action

Every item in the report has a threshold and a remedy. Thresholds are **calibrations, not
truths**: they help rank the actions, they don't promote them on their own. No action is
proposed without the number that justifies it.

**The criterion that rules everything: size × frequency.** A 13,000-char skill body is not a
problem; 13,000 × 119 loads is. Always sort by the product, never by the single cost.

**Where the thresholds come from.** From a single project of the author's: 94 sessions measured
up to December 2026, where injected context alone weighed an estimated ~1.26 million tokens,
more than half of it for the skill listing. It is one case, not an average: in the report,
declare them as calibrations.

**Codes P1-P12** point to the principles of the `workflow-principles` skill
(`../workflow-principles/references/principles.md`, if installed next to this one). If it isn't
there, you don't need it: every row below spells out the remedy, the code is only a pointer.

Sections have the same numbers as those in the report produced by the script.

---

## 1. Automatically injected context

This is the item that usually dominates, and the only one you don't see while working: nobody
asks for it, it arrives every session. Read the **Per session** column, because that is the
multiplier.

| Item | Threshold | Remedy |
|---|---|---|
| `skill_listing` | > 2,000 tok/session | Too many visible skills. They are turned off **by plugin**, not by skill: the "never used" table is already grouped that way. It is almost always the remedy with the best return for the effort. See the note on the cap below. |
| `deferred_tools_delta` | > 1,500 tok/session | Too many MCP servers connected. Each server brings its own tool list. Disconnect the ones you don't use on this project. |
| `agent_listing_delta` | > 1,000 tok/session | Too many subagents defined by plugins. It drops by itself when you turn off the plugins above. |
| `mcp_instructions_delta` | > 800 tok/session | The MCP servers' instructions. Same remedy: disconnect. |
| `hook_additional_context` | > 800 tok/session | The rules injected by your hooks. If they are long, they are doing the job of prose: cut to the useful minimum and make deterministic what has to hold (P1: an automatic check instead of a rule to remember). |
| `task_reminder` | none | System noise, weighs little. Not actionable: propose nothing. |
| `edited_text_file` | > 1,500 tok/session | You are making manual changes in the editor that come back into context. Not a defect, just background information. |

**The cap on the skill listing.** Claude Code itself limits the listing to a fraction of the
window (`skillListingBudgetFraction`, 1% unless you change it: ~2,000 tokens on a 200k window,
and each description is cut at 1,536 characters). So beyond that point **you don't pay more: you
lose descriptions**, starting from the least invoked skills, which stop triggering by
themselves. A `skill_listing` stuck near the cap with many skills listed reads like this: the
problem is not the cost, it's the lost triggers. `/skill-doctor` shows it skill by skill.

**Trap**: don't add this item to the savings of point 2 as if they were independent. Turning
off a plugin lowers `skill_listing`, `agent_listing_delta` and `mcp_instructions_delta`
together. Count the saving once.

## 2. Skills: cost versus use

Three columns say how a skill got into context. **Loaded** = how many times the body arrived.
**Via `Skill` tool** = the model started it. **By hand** = the difference: the user typed it as
a `/name` command.

| Situation | How to read it | Remedy |
|---|---|---|
| Many "never used" skills | they only weigh in the listing | Turn off whole plugins. The names column is there to check you aren't throwing away something you need. |
| Large body × many loads | the product is the real cost | If the body is only needed the **first** time (setup, discovery, bootstrap) → split it into a `-setup` skill invoked by hand (P8: reduce to the minimum what loads every session). On the author's project this was worth an estimated ~400,000 tokens. |
| "Via `Skill` tool" high, "By hand" 0 | the model starts it | Not a defect: the `description` is working. It becomes one only if it starts on tasks that aren't its own → narrow the `description`, and add a negative eval. |
| "By hand" high, "Via `Skill` tool" 0 | you always call it yourself | If it **should** start by itself, the `description` lacks the words you actually use. If it is meant to be launched on purpose (setup, release), that's fine. |
| Listed but never loaded | you pay for the line and don't use it | If it has nothing to do with the project: turn it off. If it should and never starts, the problem is the `description`. |

After a compaction Claude Code re-attaches the latest version of each invoked skill (up to
5,000 tokens each, 25,000 in all): a big skill keeps weighing after its job is done.

## 3. Wasted round-trips

| Number | Threshold | Remedy |
|---|---|---|
| `% empty` on a tool | > 30% with significant volume | That tool is not the right source for that data. Fix the authoritative source and demote the handy tool to simple confirmation (P3: a single source of truth). Careful: a `Grep` that finds nothing is legitimate work: look at the volume before concluding. For tools other than `Grep`, `Glob`, `Read`, `Bash` the column is `-`: a short answer there is normal. |
| `has not been read yet` | > 0.5 per session | Changes attempted before reading. All avoidable, all paid round-trips. Make it deterministic, don't write it in prose. In recent versions the number tends to zero by itself: inside the working folder, an edit without a read has been seen to go through (the author's observation, not documentation). Zero doesn't mean discipline. |
| Average turn duration | > 90 s | Look at re-reads and empty calls together: that is usually where the time is, not in the model. |

## 4. Most re-read files

| Number | Threshold | Remedy |
|---|---|---|
| Per session | > 2 | Candidate for the hot path, or for splitting. Large, re-read file → a small **hot** part always in context and an **on-demand** one (P6: layered context). |
| Identical repeats | > 0 with volume | Same file, same range, same session: defensive re-reading, context paid for twice. Read before changing, only once (P9). Reads of the same file at different ranges **don't** count: they are different pages. After a compaction a re-read is legitimate: check how many compactions there were. |

Counts `Read` calls only. Counting `Grep` and `Edit` too gives a higher, non-comparable value:
always state which criterion you are using.

## 5. Hot path

Only the rows with a value in the "× sessions" column are in context every session: the
**TOTAL multiplied** row adds those up.

| File | Threshold | Remedy |
|---|---|---|
| `CLAUDE.md` (also `.claude/CLAUDE.md`, `CLAUDE.local.md`, the user's own) | ~4,000 chars; the documentation suggests 200 lines per file | It is prose: a request, not a guarantee, and the longer it is the less it is followed. The part that must *hold* goes into a hook; the rest is context paid for every session. |
| `.claude/rules/*.md` without `paths:` | like `CLAUDE.md` | Always loaded. If it concerns only certain files, add `paths:`: it enters context only when needed. |
| `pmap/INDEX.md` | ~4,000 chars | The tightest: it is read every session. Over → housekeeping, prune the "START HERE" row (`DA QUI` in Italian maps). |
| `pmap/STATUS.md` | ~26,000 chars | Volatile dashboard, it can be rich. Over → move closed blocks to the CHANGELOG, leaving a pointer. |
| `pmap/CHANGELOG.md` | ~20,000 chars | Not multiplied: **don't prune it and don't read it in full**, append at the top and `Grep`. Over → 2 tiers with `CHANGELOG.archive.md`. If it shows up among the most re-read files (section 4), somebody is reading it in full. |
| `AGENTS.md` | like `CLAUDE.md` | Claude Code reads it by itself only when there is no `CLAUDE.md`: the script multiplies it only in that case. |
| `settings*.json` | none | Doesn't enter context: it is listed to say it's there. Look at the hooks it contains, not at the weight. |

The `pmap/` rows exist only in projects with the map (`project-mapper` or
`unity-project-mapper` skill). `@import` lines inside a `CLAUDE.md` are not followed: the real
weight can be higher.

## 6. Project memory

| Situation | Remedy |
|---|---|
| `MEMORY.md` over ~4,000 chars | It is in context every session: same threshold as `INDEX.md`. Prune the lines, not the facts. Claude Code's hard limit: it loads the first 200 lines or 25 KB, the rest never arrives. |
| A memory file contains project **state** | State duplicates the knowledge base, drifts and ages silently (P12). Move it to the map, or to the status file you use, and leave in memory only the fact with its reason. |
| A memory file contains bulky technical references | They belong in the project's documentation, not in memory. |
| A fact the repo already records (structure, git, CLAUDE.md) | Doesn't belong in memory. Delete it. |
| "Section skipped" | The script didn't find the folder and says why. Don't write "memory empty": write "not measured", with the reason. |

## 7. Subagents

Counted separately, never added to the sessions: they have their own window.

| Number | How to read it | Remedy |
|---|---|---|
| Many files, few calls each | small delegations | Every subagent starts from scratch and reloads its context: under a handful of calls it is better to do them inline. |
| High injected context | the skill listing reaches them too | Same remedy as section 1: it applies to every subagent launched. |
| High `% empty` | searching in the dark | The assigned task was vague: the brief must name the files to start from. |

## 8. Tokens counted by the API

The only section with numbers that are **read**, not estimated. It serves two purposes, and
billing is not one of them.

| Number | How to read it |
|---|---|
| "Cache read" much higher than everything else | Normal: it is the context re-read at every request. It grows with session length: shorter sessions, or `/clear` between one task and the next, lower it. |
| "Cache write" high compared with requests | Every new session, and every resume after a long break, rewrites the base: many short sessions raise it. |
| Measuring again | Compare **per request** or per session, not the total: the total grows with the work done. |

Don't add these numbers to the "weights" of the other sections: they measure different things
(how many times the context was re-read, versus what is in it). No prices: they depend on model
and plan.

---

## How to write the report

1. **Sort by tokens saved**, not by perceived severity. The first action on the list must be
   the one worth the most tokens, even if it is the most trivial.
2. **Every action carries its number.** "Turn off the plugins you don't use" is not an action;
   "turn off 9 plugins for 98 never-used skills = ~4,900 tokens/session" is.
3. **Tell measured from estimated.** The saving of a remedy is a *forecast*: write it as such.
   The value of the skill is the **delta**, and the delta shows only by measuring again.
4. **Write the starting number** at the top of the report, so a later comparison is possible.
   Write the report format too (v2): numbers from different formats can't be compared.
5. **Don't touch product code.** This is an audit of the method, not of the software.
6. **Pass on the format checks.** If the numbers file has them at the top, they go in the report
   before the actions: they say which sections are not reliable. No action is built on an
   unreliable section. If the script exits with code 3 there is no report: say so.

## What not to do

- Don't propose a remedy without the number: it becomes a preference disguised as a measurement.
- Don't add up overlapping savings (see the trap at point 1).
- Don't turn a threshold into a verdict: they are calibrated on one sample, say so.
- Don't propose a ban you already know will have to be bypassed: it trains the habit of
  bypassing and also weakens the gates that must hold. If needed, the right form is an
  informative counter, not a block.
