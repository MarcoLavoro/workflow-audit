<p align="center"><img src=".github/banner.svg" alt="workflow-audit: Measures where the tokens go in your sessions" width="100%"></p>

<p align="right"><b>English</b> · <a href="README.it.md">Italiano</a></p>

# workflow-audit

**Find out where the tokens go in your Claude Code sessions.** A script reads the sessions saved on your computer and measures; Claude turns the numbers into actions, ranked by savings. It audits how you work, not your code.

## The rule

No advice without the number behind it. Without numbers you get generic recommendations, and those change nothing.

## What it measures

| Item | The question it answers |
|---|---|
| Injected context | How heavy is each session before it even starts? |
| Skills | Which ones do you load often, and which never? |
| Wasted calls | How many searches found nothing? |
| Re-read files | Which files does Claude keep opening? |
| Hot path | What do `CLAUDE.md` and the other always-read files cost? |
| Memory | What is carried along, and how much does it weigh? |
| Subagents and API tokens | What did the API actually count? |

An excerpt from a report, on 12 **test sessions with fake data**:

| Skill | Body (chars) | Loaded | Via `Skill` tool | By hand | Weight (~tokens) |
|---|---:|---:|---:|---:|---:|
| `big-setup` | 12,000 | 12 | 12 | 0 | 36,000 |
| `house-style` | 300 | 3 | 0 | 3 | 225 |

> **Never used in this project: 38 out of 40.** They only weigh in the listing.

Always read a number as **size × frequency**: a big skill loaded once is not a problem, one loaded every session is.

## How it works

```mermaid
flowchart LR
    A[Measure] --> B[Read memory and rules]
    B --> C[Compare with thresholds]
    C --> D[Report with actions]
    D --> E[You decide what to change]
    E --> F[Measure again]
    F --> A
```

The skill **applies nothing by itself**: turning off a plugin or a skill is your call.

## Installation

The commands are the same on Windows (PowerShell), macOS and Linux:

```bash
git clone https://github.com/MarcoLavoro/workflow-audit "$HOME/.claude/skills/workflow-audit"
```

Then open a new Claude Code session. To have it in one project only, use `.claude/skills/` inside the project instead of `$HOME/.claude/skills/`.

To update it: `git -C "$HOME/.claude/skills/workflow-audit" pull`. The folder must keep the name `workflow-audit`.

> [!NOTE]
> The skill's instructions are in English; Claude answers in the language you write in. The phrases below have not been tested one by one: the tests used other requests, in Italian ([see the results](#tests)).

## How to use it

Type `/workflow-audit`, or:

- "do a retro on how I work"
- "I'm using too many tokens"
- "I have too many skills"
- "which files do I keep re-reading?"

For a quick answer the numbers are enough. If you ask what to change, Claude writes the full report.

The script also works on its own:

```bash
# list the projects
python "$HOME/.claude/skills/workflow-audit/scripts/workflow_audit.py"

# measure one project
python "$HOME/.claude/skills/workflow-audit/scripts/workflow_audit.py" <project>
```

## Tests

**The script**, on 12 made-up sessions with known numbers: every count was right (26,784 tokens in total, 2,232 per session, 38 skills out of 40 never used). Given a log format it doesn't know, it stops and gives no numbers.

**The report**, written by Claude from data that had already been measured:

| What Claude did | Without the skill | With the skill |
|---|---|---|
| Wrote down the starting number, to compare against later | 0 out of 3 | **3 out of 3** |
| Found the main waste and proposed what to do | 3 out of 3 | 3 out of 3 |
| Stopped before changing anything | 3 out of 3 | 3 out of 3 |

So the actions proposed were much the same. What the skill adds is the starting number, which tells you afterwards whether the fix worked.

**Does it start by itself?** 3 times out of 3 when asked for an audit, 0 out of 3 when asked only to put some costs in order.

**What it costs:** about 20–30% more per request.

> [!NOTE]
> These tests are small on purpose, so as not to burn tokens: 3 runs with the skill and 3 without for each case, with Sonnet, on made-up projects and requests in Italian. They are a hint, not proof. The scores came from an automatic judge and were then checked against the answers and the files. Claude had no terminal in these runs, so the script was tested separately. Run on 29 December 2026 with Claude Code 2.1.358 on Windows.

## What's inside

| File | What it's for |
|---|---|
| [`SKILL.md`](SKILL.md) | The procedure |
| [`scripts/workflow_audit.py`](scripts/workflow_audit.py) | Measures and writes the numbers |
| [`references/rubric.md`](references/rubric.md) | From number to threshold, from threshold to action |
| [`assets/report_template.md`](assets/report_template.md) | The report template |

## Requirements and limits

- Python 3, standard library only. The script runs on your computer and sends nothing over the network.
- The script's output is in English; the report Claude writes follows your language.
- You need at least ten sessions or so. Claude Code deletes the ones older than 30 days, unless you change the setting.
- The session format is internal to Claude Code and may change. The script was tested on version 2.1.358: if it doesn't recognize the format it stops, instead of giving wrong numbers.
- Weights are estimates (characters ÷ 4) and the thresholds come from a single project of the author's.
- Tested on Windows, not yet on macOS or Linux.

## The other skills

| Skill | What it does |
|---|---|
| [`cleanup-discipline`](https://github.com/MarcoLavoro/cleanup-discipline) | End-of-task cleanup and a secret check on commits |
| [`precision`](https://github.com/MarcoLavoro/precision) | A source for every fact, no "it works" without running it |
| [`project-mapper`](https://github.com/MarcoLavoro/project-mapper) | Uses and updates the map of a project |
| [`project-mapper-setup`](https://github.com/MarcoLavoro/project-mapper-setup) | Creates the map of a project |
| [`unity-project-mapper`](https://github.com/MarcoLavoro/unity-project-mapper) | Uses and updates the map of a Unity project |
| [`unity-project-mapper-setup`](https://github.com/MarcoLavoro/unity-project-mapper-setup) | Creates the map of a Unity project |
| [`doc-distiller`](https://github.com/MarcoLavoro/doc-distiller) | From PDF, Word, Excel and images to specs with their sources |
| [`workflow-principles`](https://github.com/MarcoLavoro/workflow-principles) | Twelve rules for setting up your work |

## License

Copyright (c) 2026 MarcoLavoro. [PolyForm Strict 1.0.0](LICENSE.md): you may use the skill for noncommercial purposes. You may not redistribute it, modify it or create derivative works.
