---
name: pstack-auto
description: Picks the pstack skill for a question or task, so the user does not have to type pstack commands. Use as the FIRST tool call, before any search or file read, even if you could answer directly. (1) Questions about code, such as how something works or is calculated, where new code belongs, why code is the way it is, or what a change could affect or break. (2) Tasks, such as building a feature, fixing a bug, refactoring, migrating, designing types or modules, reviewing a change before merge or release, comparing solutions, repeating the same work over many files or packages, or work left running while the user is away. Also before you report a number you measured. Skip only for edits of a few lines that need no investigation, looking up a single value, and requests that are not about code.
---

# Pick a pstack skill

Find the one row that fits best. If rows in both tables fit, use the second table. If none fits, do the task normally and do not mention pstack.

## Use without asking

| Situation | Skill |
|---|---|
| How something works across several files, or where new code belongs | `how` |
| Why the code is the way it is | `why` |
| What a change could break elsewhere | `blast-radius` |
| A number you measured and are about to report or act on | `benchmark-checklist` |
| A bug in one place that a cheap local test can reproduce | `tdd` |

Tell the user in one line which skill you are using. Your next tool call is to read its file, as described in [Start a skill](#start-a-skill). Do this before you read any code, even if the answer looks easy.

## Suggest and wait

These start several subagents and use many tokens.

| Situation | Skill |
|---|---|
| Work the user will review after being away, or a large migration | `figure-it-out` |
| Any other feature, bug fix, or refactoring that spans several files or needs careful verification | `poteto-mode` |
| Designing types or module boundaries before writing code | `architect` |
| Reviewing a risky change before merge or release | `interrogate` |
| Comparing several solutions to the same problem | `arena` |
| Running the same kind of work over dozens of independent targets | `swarm` |

Reply with the suggestion now, before you read any code. In one or two sentences, in the user's language, say what the skill adds and that it uses more tokens, and ask whether to use it. Then stop and wait.

- If the user agrees, start the skill.
- If the user declines, do the work normally, and do not suggest a skill again for the same task.
- If the user already said not to ask, or is about to leave, do not wait. Start the skill and say so.

## Start a skill

Read `~/.claude/plugins/marketplaces/pstack-jp/skills/<skill>/SKILL.md` with the `Read` tool and follow it. The `Skill` tool rejects most pstack skills. When the file names another pstack skill, read it from the same folder. If the file does not exist, pstack is not installed: say so in one line and do the task normally.
