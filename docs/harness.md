# Agent Harness

[日本語](ja/harness.md)

This repository declares [pstack-jp](https://github.com/sa-kei728/pstack-jp), the Japanese edition of pstack, as a Claude Code plugin. pstack is a set of 60 skills and 2 subagents for AI-assisted engineering. The skill names and commands are in English, and the instructions are in Japanese. No pstack files are copied into the repository.

You do not have to remember or type pstack commands. Ask for what you want in plain words, and Claude Code picks a skill when one fits. See [Use](#use).

## Install

Requires Claude Code 2.1.324 or later. Check with `claude --version` and update with `claude update`.

`.claude/settings.json` declares the plugin but does not download it. Run these once per clone, from the repository root:

```sh
claude plugin marketplace add sa-kei728/pstack-jp@749a6f2844726431f293a8abccbc5d7fb69c29c5 --scope project
claude plugin install pstack@pstack-jp --scope project
```

Then restart Claude Code. `claude plugin list` should show `pstack@pstack-jp` as enabled.

If you already added `pstack-jp` to your user settings without a pin, the first command fails because the sources differ. Skip it and run only the second one. You then get the version from your user settings, not the pinned one.

## Use

Describe the task as usual, in any language. The project skill [`pstack-auto`](../.claude/skills/pstack-auto/SKILL.md) tells Claude Code which pstack skill fits and whether to ask you first.

**Used without asking.** Claude says in one line which skill it is using.

| When you ask, for example | Skill |
|---|---|
| "How does login work?", "Where should this code go?" | `how` |
| "Why is it written this way?" | `why` |
| "What could break if I change this?" | `blast-radius` |
| "Is it faster now?" (when Claude reports a number it measured) | `benchmark-checklist` |
| "The total is wrong. Reproduce it with a test and fix it." | `tdd` |

**Suggested first.** These start several subagents and use many tokens, so Claude suggests one and waits for your answer.

| When you ask, for example | Skill |
|---|---|
| "Add this feature, with the UI and tests." | `poteto-mode` |
| "Think through the types and modules before coding." | `architect` |
| "Review this carefully before I merge." | `interrogate` |
| "Write several versions and pick the best." | `arena` |
| "Do the same fix in these 50 packages." | `swarm` |
| "Migrate everything to TypeScript." | `figure-it-out` |

- Answer "yes" to start the skill, or "no" to have the work done without it.
- If you say not to ask, or that you are about to leave, Claude starts the skill without waiting. For example: "Finish this by morning. I am going to bed."
- Small edits and simple lookups, such as reading one setting, do not use pstack.
- This is an instruction to the model, not a fixed rule, so Claude can miss a case or pick another skill. You can always name the skill yourself, for example "use `interrogate`".
- To change what is automatic and what is suggested, move rows between the two tables in `.claude/skills/pstack-auto/SKILL.md`.
- `.claude/settings.json` allows Claude to read the pstack files without a permission prompt. It takes effect after you trust the folder in Claude Code.

You can also type the commands:

| Command | Purpose |
|---|---|
| `/pstack:poteto-help` | Ask which skill fits your task |
| `/pstack:poteto-mode` | Work on a non-trivial task with the full pstack workflow |
| `/pstack:setup-pstack` | Choose which model each role uses |

- pstack can run several subagents for one task, which uses more tokens than the plain agent.
- `setup-pstack` writes to `~/.claude/rules/pstack-models.md`. That file is personal, applies to all your projects, and is not shared through this repository.
- Some skills depend on Cursor features and do not fully work in Claude Code.

## Update

pstack is pinned to a commit so that its instructions do not change without review. The current pin is `749a6f2`, which is based on pstack 0.15.51.

1. Review the changes in [pstack-jp](https://github.com/sa-kei728/pstack-jp/commits/main) and choose a commit.
2. Run the following with the full 40-character SHA. The first command also updates the pin in `.claude/settings.json`.

   ```sh
   claude plugin marketplace add sa-kei728/pstack-jp@<commit-sha> --scope project
   claude plugin update pstack@pstack-jp --scope project
   ```

3. Update the SHA and the pstack version in this document and its translation, then commit.

Claude Code keeps one copy of a marketplace per user. If several repositories on your computer pin different commits, the last one you added is used for later installs and updates.

## Remove

```sh
claude plugin uninstall pstack@pstack-jp --scope project
claude plugin marketplace remove pstack-jp --scope project
```

Delete `.claude/skills/pstack-auto/` and the `permissions` entry for `pstack-jp` in `.claude/settings.json`. Check that `.claude/settings.json` no longer mentions `pstack-jp`. Then delete this document, its translation, and the links to them.

## Why pstack-jp

The original pstack is published in English in [cursor/plugins](https://github.com/cursor/plugins). [backnotprop/pstack](https://github.com/backnotprop/pstack) mirrors it and makes it work in more agents, and pstack-jp translates that mirror into Japanese. pstack-jp takes in the mirror's changes every week, but the pin above keeps them out of this repository until you update it.

To use the English original instead, follow [Remove](#remove) up to the check of `.claude/settings.json`, then add `cursor/plugins` and install `pstack@cursor-plugins` in the same way. Automatic use works only with pstack-jp, because `pstack-auto` reads its files. Do not enable both, because they share the name `pstack`.

pstack is available under the MIT License.
