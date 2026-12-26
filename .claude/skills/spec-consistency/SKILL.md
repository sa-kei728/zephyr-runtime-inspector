---
name: spec-consistency
description: Finds contradictions between the requirements, the overall specification, the feature specifications, the decisions, the tests, and the code. Use before you plan, specify, or build a feature or change its behaviour, before you change a requirement or a specification, and again before you report such work as done or open its pull request. Also when the user asks whether the documents agree or whether something is missing.
---

# Check that the specifications agree

A document stays wrong when a later feature changes what it says. A review after ten features found "only by default" for something that no setting can change, a feature marked `完了` for a requirement that no condition checks, and work left to F06 that F06 did not list. Each was visible when the feature was written.

Do part 1 before you write code, part 2 before you report, and part 3 every time.

## 1. Before you write

1. Read `docs/requirements.md` and `docs/architecture.md` completely, the specification of the feature, and each specification and decision that it links to.
2. List the facts that the change adds, changes, or removes: a name, a number, a limit, an environment, a "must", an "only", a "never".
3. Search all of `docs/` and the code for each fact, also with the other words for it. Read each place, not only the matching line.
4. Compare the pairs in the table below.
5. Write down each contradiction and settle it before you write code:
   - Wrong wording, with the same meaning: correct it in this change.
   - The meaning of a requirement or an acceptance condition would change: ask the user. Do not weaken a condition so that it fits the test or the code.
   - The code disagrees with its specification: tell the user which one you think is wrong, and why.
   - A decision no longer holds: add a new decision that names the old one. Do not edit the old reason.

| Compare | Ask |
|---|---|
| Requirement and feature | Does a condition check each part of each requirement in `対応する要求`? One requirement can have several parts |
| Requirement that holds for all features, such as REQ-002 and REQ-003 | Does it also hold for the new part, and does a condition say so? |
| Requirement or architecture, and code | Is each "only", "always", "never", "by default", and "all" true? Look for the exception |
| Feature and feature | When one leaves work to another ("F06で確かめる"), does the other list it in its scope, steps, and conditions? |
| Feature and decision | Does the text still follow the newest decision? |
| Condition and test | Does the test check what the condition says, in the environment that it names? |
| `未決事項`, `docs/STATUS.md` | Is a question still open that a later feature has answered? |
| Tables and diagrams of the architecture | Do the roles, environments, messages, states, failure cases (`異常な場合の動作`), and files include the new part? |
| Words | Is each term in `用語` of `docs/requirements.md`, and used with that meaning? |

Also look for what is **missing**. For each new behaviour, ask what happens when it is late, stops half-way, comes twice, is too large, or has the wrong version, and when the other side is not there.

## 2. Before you report

1. Compare the pairs again, now with the finished code. Read the code. Do not compare the documents only with each other.
2. Give each acceptance condition to a test that names it, such as `test_f07_3_...` or `F09-2` in the title. Name the requirements of each condition in the column `要求`. `scripts/check_docs.py` fails when a requirement of a feature has no condition, or when a finished feature has a condition that none of its tests names.
3. Run `python3 scripts/check_docs.py`. It checks numbers, names, and links. It cannot read what a sentence means, so `OK` does not replace step 1.

## 3. Record the result

Put this in the report, and in the pull request under the heading `仕様の整合`:

- Which requirements, specifications, and decisions you compared.
- Each contradiction and gap that you found, and what you did about it. If there was none, say so.
- What you did not compare or could not check.

A gap that stays open goes into `未決事項` of the feature, or into `docs/STATUS.md` when it belongs to no single feature.
