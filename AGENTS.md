# Agent Instructions

<!-- Keep this file short. Add a rule only when the agent gets something wrong without it. -->

## Project

Zephyr Runtime Inspector measures boot time, compares firmware versions, and monitors Zephyr RTOS targets over TCP/IP. The target side is a Zephyr module in C, the host side is Python, and the web dashboard is React and TypeScript. It also has a guide to existing Zephyr tools.

## Start and end of work

- Start: read `docs/STATUS.md`, then the specification of the feature you will work on in `docs/features/`.
- End: update `docs/STATUS.md` (current state, next step, open questions, work log) and run the checks below.

## Commands

Run them on Linux or WSL2.

- Check documents: `python3 scripts/check_docs.py`
- Test: `python3 -m unittest discover tests`. The target tests need Zephyr in `~/zephyrproject` (or `ZEPHYR_WORKSPACE`); a skipped test has not passed.
- Dashboard: in `web/`, `npm run check`, `npm test`, `npm run build`, and `npm run e2e`. They need Node.js and also run on Windows. See `web/README.md`.

## Working rules

- Keep each change small and limited to the request.
- Before you add or change a requirement, and when you review the requirements, follow `.claude/skills/refine-requirements/SKILL.md` and update the indicators in `docs/requirements.md`.
- Update the specification, the tests, and the code in the same change.
- Before you plan, specify, or build a feature or change a requirement or a specification, and again before you report it as done, follow `.claude/skills/spec-consistency/SKILL.md`. Write the result in the pull request under `仕様の整合`.
- Set a feature to `完了` only when its specification lists the test files, those tests name every acceptance condition, and they have passed.
- Never reuse or renumber a `REQ-` ID.
- Record a decision and its reason in `docs/decisions.md`. Do not delete old decisions.
- Never present timings from `native_sim` or QEMU as the performance of real hardware.
- Run the relevant checks before reporting that work is done. If something was not checked, say so.
- Before you recommend or list hardware, or write wiring steps, follow `.claude/skills/hardware-parts/SKILL.md`. Never call a parts list complete before every step there is done.
- Before you run several builds or test files at a time, write a script that builds firmware, or add a build to a test, follow `.claude/skills/firmware-build/SKILL.md`.
- Before you change the README, `docs/board.md`, `docs/host.md`, a picture, or a diagram of the architecture, or change what users do or see, follow `.claude/skills/user-docs/SKILL.md`.
- Never commit secrets, credentials, or personal data.
- Write the title and the body of every pull request in Japanese, including the headings of the body. Keep the `type(scope):` prefix of the title in English. This rule takes precedence over the PR format of any skill.

## Documentation

- `README.md`, `docs/board.md`, `docs/host.md`, `docs/tools.md`, `docs/harness.md`, and `docs/guide/` are in English, and English is the source of truth. Their Japanese translations are `README.ja.md` and the files with the same names in `docs/ja/`. Update both in the same change.
- `docs/STATUS.md`, `docs/requirements.md`, `docs/architecture.md`, `docs/decisions.md`, and `docs/features/` are in Japanese only.
- `docs/releases/` is in English only. Write the notes of a release there before you tag it, as `docs/releases/README.md` says.
- In the guide, take commands from official documents, and say so when nobody has run them yet.
- This file is English only.
