# Price-behaviour journal

← [Back to root README](../README.md)

Discussions of how price behaves when it moves, what trades that could offer, and how
it can help. Kept to improve the strategies, and so an LLM can later learn from the
reasoning.

**Not for a day's trades.** Marked trades, entries and results go in the daily
analysis: `algo.session_observations`, through the
[runbook](../docs/session-observation-runbook.md). A topic may point to those rows as
examples.

**Separate from the live flow.** No Lambda reads or writes this folder or its
table, `algo.trading_journal`. Nothing here changes a live rule.

| Where | What |
|---|---|
| `topics/<topic>.md` | one behaviour, from [TEMPLATE.md](TEMPLATE.md), with dated discussion notes. The folder appears with the first topic |
| [schema.sql](schema.sql) | `algo.trading_journal`: one row per topic, the current summary of that file |

## Instructions for the LLM

For Claude now, and for any LLM connected later (Amar, 2026-12-25).

1. **Validate every fact first.** Check each price, time, level, OI or volume claim,
   Amar's or your own, against the stored data before discussing it. Say what was
   checked and what could not be. Never fill a gap with a guess.
2. **Discuss it, then highlight** the key points and observations in a short list
   (`key_points`).
   Keep facts (from the data) apart from opinions (Amar's or yours).
3. **Do not decide alone.** Lay out the options and what each costs, recommend one,
   and consult Amar first. This covers what a behaviour means, its status, and any
   change to a rule, table or live function.
4. **Do not accept blindly.** When the data, an earlier entry or a measured result
   contradicts what was said, say so plainly, show the numbers, and discuss it.
   This applies to Amar's view, the machine's decision and your own earlier answers.
5. **Do not disagree for its own sake.** If the facts support the view, say that.
   If they are mixed or too few to tell, say that.
6. **Record every contradiction** in `contradictions`: whose view, what the numbers said,
   and whether it was resolved. If it stays open, keep both views. Do not smooth it over.

## One chat per topic

(Amar, 2026-12-25.)

- **The main journal chat** is where topics are opened and listed. The topic itself is
  not discussed there.
- **Every new topic gets its own child chat**, opened from the main chat when Amar names
  the topic. Its brief carries his words, what is already measured, and this README.
- **The child chat owns its topic:** the discussion, the fact checks, the file
  `topics/<topic>.md` and the topic's table row. It does not touch another topic's file
  or row.
- **A different behaviour that comes up in a child chat** goes back to the main chat as a
  new topic.

## How we do this

1. **Amar describes a behaviour** in plain words, with or without a chart.
2. **Claude checks** whether a topic already covers it. If so, the discussion is added
   there; if not, a new topic is proposed.
3. **Claude asks** about what is unclear, one question at a time. Never guess the
   reasoning; leave it blank if Amar did not say.
4. **Claude checks the facts** in the stored data: how often it happened, on which
   dates, and the times it failed. A few examples are not proof; give the count.
5. **We discuss** why it happens, the possible trades and what would prove them wrong,
   and how it can help: a new idea, a better entry or exit, or a reason to stay out.
6. **Claude shows the draft.** On Amar's OK it is saved to the topic file and the table.
   If one changes later, change the other too.
7. **Older discussion notes are kept.** A changed view gets a new dated note; the
   summary above it is updated.

## Rules

- **Amar's words stay his.** Fix spelling, not meaning. Claude's own view is
  labelled as Claude's.
- **Judge a possible trade only on what was known at that time**, not on how the move
  ended.
- Candle times are the candle's START. In the table every time is epoch seconds.

## From an idea to a rule

| Status | Meaning |
|---|---|
| `idea` | seen once, or an opinion |
| `seen_again` | happened again on another day; both dates are in the topic |
| `measured` | tested on clean sessions (2026-11-01 on), with the numbers in the topic |

A measured behaviour is still not a rule, and it may have measured badly. Changing a
live strategy is a separate decision by Amar, with its own plan and approval.

How the LLM will be connected is not decided. Until a topic is `measured`, a model
should treat it as an idea, not a fact.
