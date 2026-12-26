---
name: refine-requirements
description: Finds gaps, vague wording, and contradictions in requirements and specifications, and scores them with nine indicators that are the same in every project. Use when you write the first requirements of a project, when you add or change a requirement, after a few features are finished, before a release, and when the user asks whether requirements are complete, clear, or good enough. It also applies when the user asks for a requirements review or for requirements engineering methods.
---

# Refine requirements

A gap in the requirements is cheap to close before the code exists. Follow the steps in order, then report the nine indicators. The indicators are counted in the same way in every project, so that results can be compared over time and between projects.

If the project has no requirements document yet, create `docs/requirements.md` with the form in step 2. Write in the language of the project's specifications.

## 1. Read what exists

Read the requirements, the specifications, the decisions, the tests, and the code that they describe. Run the product once. Note what it does that no requirement asks for, and what a requirement asks for that it does not do.

## 2. Write each requirement in one form

| ID | Requirement | Reason | Priority | Covered by |
|---|---|---|---|---|
| REQ-001 | When the server does not answer, the client stops after 10 s and says why | A lost connection is not reported, so a job would hang | Must | F01 |

- **One demand in one row.** If one half can be met without the other, make two rows. A list of the same kind, such as three supported systems, is one demand.
- **Say when it holds:** always, "when ...", "while ...", "if ... goes wrong". These are the patterns of EARS.
- **Pass or fail without an opinion.** Write a number or a behaviour that somebody can observe, not "fast", "few", or "easy".
- **A number without a measurement is provisional.** Mark it, and say where it will be measured and decided. Do not leave it out, and do not present it as measured.
- **Give the reason.** A row without a reason is a wish or a solution. Ask for the problem behind it.
- **Never reuse an ID.** Withdraw a requirement and keep its row. Split an old row when you next change it.
- Existing behaviour that somebody relies on also needs a requirement. Without one, a later change can remove it.

## 3. Look for gaps from four sides

Each side finds gaps that the others miss.

1. **Goals and people.** For each goal and each kind of user, go through the first use, the daily use, the failure, and the update. Where does somebody get stuck?
2. **Quality characteristics** of ISO/IEC 25010:2023: functional suitability, performance efficiency, compatibility, interaction capability, reliability, security, maintainability, flexibility, safety. For each one, name a requirement, or write why there is none.
3. **What goes wrong.** Make a table with a row for each interface (network, API, file, user input, other processes) and these columns: absent, late, stops half-way, twice, too large, wrong content or version, wrong party. For each cell, name a requirement or a condition, or write why it does not matter. Draw the states of a connection or a job where the order of events matters.
4. **Environment.** Which operating systems, versions, devices, and networks are supported, and which are not? Write both.

## 4. Look for contradictions

If the project has a skill for this, such as `spec-consistency`, follow it. If not, compare these pairs, and read the code instead of trusting the documents:

- requirement and acceptance condition: does a condition check every part?
- requirement and code: is each "only", "always", "never", and "by default" true?
- feature and feature: when one leaves work to another, does the other list it?
- condition and test: does the test check what the condition says?
- open questions and later work: is the question already answered?

## 5. Count the nine indicators

Count only requirements that are not withdrawn. Write the count, not only a percentage. Write "not counted" when you did not count it. Never estimate.

| No. | Indicator | How to count | Target |
|---|---|---|---|
| 1 | Reasons | requirements with a reason / all | all |
| 2 | One demand | requirements with one demand / all | all new ones; the number of old ones does not grow |
| 3 | Pass or fail | requirements that can be judged without an opinion / all | all with the highest priority |
| 4 | Conditions | requirements of finished features where acceptance conditions check every part / all of those | all |
| 5 | Tests | conditions of finished features that a passing test names / all of those | all |
| 6 | Provisional numbers | provisional numbers that name where they will be decided / all provisional numbers | all |
| 7 | Quality characteristics | characteristics with a requirement, or a written reason for none / 9 | 9 of 9 |
| 8 | What goes wrong | cells of the table in step 3 with an answer / all cells | all |
| 9 | Open contradictions | contradictions found and not yet settled | 0 |

- An indicator shows where to look. It does not prove that the requirements are right. Do not change a requirement only to improve a number.
- Indicators 1, 5, and the IDs can be checked by a script. Add such a check to the tests of the project when the same miss happens twice.
- Indicators 2, 3, 4, 7, and 8 need judgement. List the IDs that failed, so that somebody else can disagree.

## 6. Decide and record

- Ask the user before you change what a requirement means, choose between goals, or drop something. Propose a value and its reason instead of an open question.
- Sort the gaps: close now, plan as a feature, or leave out on purpose. Write the third kind down with its reason.
- Keep the newest indicators with their date in the requirements document. Give the previous values in the report.
- Report the contradictions, the gaps by priority, the indicators, the provisional numbers, and what you did not check.
