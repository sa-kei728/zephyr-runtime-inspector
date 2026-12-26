---
name: hardware-parts
description: Checks that a list of hardware is complete, fits together, and can be bought. Use before you recommend, compare, or list anything to buy or wire up, such as boards, instruments, cables, resistors, or debug probes, and before you say that a parts list is enough or write wiring steps. Also when the user asks whether a part fits, is in stock, or needs soldering.
---

# Check hardware parts

A missing or wrong part costs the user a second order, shipping, and days of waiting. Do every step before you give the list, not after the user asks.

## 1. Build it on paper

Write the whole setup as a chain, from one end to the other. Include power, data, and ground:

`PC USB port - cable - board connector - board pin - wire - resistor - instrument pin - instrument connector - cable - PC USB port`

For **every joint** in the chain, write down both sides and check that they join:

| Check | Example of a miss |
|---|---|
| Shape and gender: plug, socket, pin, bare lead | A male-female wire cannot hold a resistor and reach a pin header |
| What holds loose parts, without soldering unless the user agreed to it | A resistor in the list, but no breadboard |
| Size: pitch, rows, and free holes that remain; pin or lead thickness against the range that the holes take | A 20-row module on a 17-row breadboard |
| Voltage and direction on both sides, also when only one side has power | A 5 V output on a 3.3 V input |
| Exact pin: connector number, pin number, and row, and whether the board uses that pin for something else | Only "D2", on a header with two rows |
| Cable: both ends, length, and data lines, not only power | A charge-only USB cable |
| Number of free ports on the PC and the router | Two USB devices, one free port |

A part that is in no joint is not needed. A joint without a part is a missing part.

## 2. Read the original documents

- Read the manual, the drawing, and the photo of the product. Shops often host them on the product page, and they also turn up in a search for the document number. Do not stop at the first dead link.
- When documents use different words for the same part, such as "header" and "receptacle", look at a photo or a drawing.
- Look up what is **in the box** of each product. Do not ask the user to buy it again.
- Do not take a fact from a search summary. Open the page that it cites.

## 3. Check the software of an instrument

- Its limits, against the measurement that the project needs: sample rate, length of a recording, number of channels.
- Its open and recently closed issues. Search for wrong timing, lost samples, and the user's operating system.
- That a released file contains the fix. A merged fix is not always in the file to download. Name the exact file.

## 4. Check that it can be bought

On the product page, on the same day: price with tax, stock, limit per person, and shipping. Say so when a page could not be read. Give an alternative for each part that is sold out or low in stock.

## 5. Report

- For each part: name, product number, link, price, stock, how many, and which joint it is for.
- Separate the parts that are needed, those that are only recommended, and those that the user may already have.
- The total with shipping.
- The wiring as a table with exact pins on both sides.
- For each fact, whether you read it in a document or inferred it. List what stays unknown and how the user can check it.
- If an earlier list was wrong, say what changed and why. Then correct every place that holds the old list: the specification, the issue, and `docs/STATUS.md`.
