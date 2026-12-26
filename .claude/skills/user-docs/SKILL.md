---
name: user-docs
description: Keeps the README and the documents for users short, complete, and true. Use before you change README.md, docs/board.md, docs/host.md, their translations, the pictures in docs/images, or the diagrams in docs/architecture.md. Also use when a change adds, removes, or changes something that users do or see, such as a command, an option, a CONFIG_ZRI_ setting, a screen, a supported board or operating system, or a source file or protocol that the diagrams show.
---

# Documents for users

The README grew into one long text once, because each feature added a paragraph to it. Put each fact in the one place below.

| Document | What it has | What it does not have |
|---|---|---|
| `README.md` | What the project is, a picture, Quick Start, the two sides in short, supported environments, links | Options, special cases, how a feature works |
| `docs/board.md` | Everything done on the side of the firmware: the module, `CONFIG_` settings, boards, network | Commands of the Host |
| `docs/host.md` | Everything done on the computer that looks at it: installing, the dashboard, commands, history, API | Settings of the firmware. Link to `docs/board.md` instead |
| `docs/architecture.md` | The software of each side by OSI layer, in Japanese | Instructions for users |

The translations are `README.ja.md`, `docs/ja/board.md`, and `docs/ja/host.md`. Change them in the same change, with the same sections, commands, and pictures.

## README

Keep these sections, in this order. A new feature gets one row in a table, not a paragraph.

1. What it is, and its status in one short paragraph.
2. A picture of the running tool.
3. **Quick Start**: the shortest way from an installed Zephyr to the dashboard, without hardware. Say for each terminal whether it is the board side or the host side.
4. **What it does**: one row for each feature, with where to look.
5. **Two sides**: what to do on the board side, and what on the host side.
6. **Supported environments**.
7. Development, documentation, license.

## Quick Start

- Run every command as it is written, in a new folder, before you report. Copy the commands out of the README. Do not run what you remember.
- It downloads a release, so it must work with the newest published one, not only with `main`.

## Pictures

- Take them with `npm run screenshots`, as `web/README.md` says, from the demo of `target/app`. Do not edit them by hand. Take them again when a screen changes.
- Look at every picture before you use it. It must not show a user name, a home folder, or an address of a real network.
- A picture of a simulator must show the banner that says so, or the text next to it must say so.
- When the tool runs on a real board, add a photo of it. Ask the user for the photo. Look for serial numbers, MAC addresses, labels, and faces in it. Until then, do not suggest that such a photo exists.
- Give each picture an alternative text that says what it shows.
- Show the output of a command as text, copied from a real run.

## Supported environments

- Use three words: **tested** (a test or a person ran it), **builds only**, and **not tested**. Reading the source or a manual is not a test.
- Say what does not work in each environment, such as threads on `native_sim`.
- Take versions from the workflows in `.github/workflows/`, `web/package.json`, and `docs/decisions.md`, not from memory.

## Diagrams by OSI layer

`docs/architecture.md` has one diagram for the Host and one for the Target.

- Each source file of `host/zri/` and `target/src/` belongs to a layer or to "outside the layers". When you add, remove, or split a file, or change a protocol, change the diagram and its table.
- Check each file and arrow against `import` and `#include`, and each protocol against the code.
- Layers 1 to 4 are not code of this project. Say who provides them in each environment.
- GitHub draws the diagrams with Mermaid, but with other widths than Mermaid does elsewhere. After the push, look at every diagram on GitHub: words must not break, and GitHub's buttons in the lower right corner must not cover a box.

## Before you report

1. `python3 scripts/check_docs.py`
2. Compare each document with its translation: sections, commands, tables, pictures.
3. Look for the facts that you moved: each must still be in exactly one document.
4. Say what you did not run.
