---
name: plan-ledger
description: A recording-and-gating discipline for human-led design conversations — every decision in a spec carries provenance (the owner's own words, or a tagged proposal awaiting confirmation), direction-carrying choices are confirmed as full sentences, mechanism-class forks are always posed, the spec is checked against the project's design invariants, and nothing hands off to a build until a cold contradiction pass and a cold drift check have completed the review order. Use whenever planning or specifying a change with a human owner (before guarded-change builds it). Sibling of guarded-change (build), dragonfly (diagnose), data-distiller (distill).
---

# Plan Ledger

Purpose: **a spec may contain only decisions the owner actually made, in the owner's meaning, checked
against the project's standing design invariants.** The founding failures: an agent recommendation became
the spec default and inverted the owner's design; a sub-decision (a hardcoded constant) slid in as narration
under an approved direction; a pre-existing code shape was inherited as architecture with no ruling at all;
and a transcript-only audit passed all three because the owner's standing principles were never a
checkable input. A fourth: the explanation an owner ruling rested on was not recorded, a premise stated in
passing inside a proposal counted as confirmed, and a drift check that saw only the owner's quotes passed
both. A fifth: the owner described how a mechanism worked, as a question; the planner answered it as a question and corrected the owner from a draft line the owner had not written, and the description stayed in a log line as a question and never became a statement or a decision, so the spec was built on the draft's version. This file is the **router**; the procedures and prompts live in `stages/`.
`METHODOLOGY.md` is the reference (why, the config contract, what a run produces).

## Inputs

- **The design conversation** with the owner (this skill runs in the session the owner talks to).
- **A project config** (Layer 2): `plan-ledger.*.md` in or near the working dir. It names the
  `invariants_path`, the `ledger_dir`, `inherited_stores`, `adjacent_goals`, and the build hand-off. If
  none exists, help author it against `METHODOLOGY.md`; do not invent project specifics.
- **The invariants doc** at `invariants_path` (template: `stages/invariants-template.md`). If missing,
  seed it from the owner's recorded rulings, mark every line "for owner review", and get it reviewed
  before the exit gate.
- **Cascade mode** (optional): if this run is in cascade mode (see "Cascade mode" below for how it is chosen), also read that section; otherwise ignore it.

## Cold-start / resume

The ledger is the state; the session is not. You, the planner, do not read the ledger whole: it can grow very large, and agents search it as needed. On invocation, or after any compaction, have an agent search it for its header lines (`mode:` among them), its last Decisions log entry and everything still open or awaiting something, in any section (a targeted read does for the header lines), and continue from those open items. The `mode:` line says which mode the run uses (see "Cascade mode" for an invocation that names the other mode). Throughout the run, in both modes, when you need something the ledger recorded earlier, and always before you answer a builder or ask the owner anything, an agent first searches the whole ledger for it. Every such search is done by an ordinary read-only agent, its model stated with a reason: it gets `stages/common.md`, your question and the ledger's path, and returns as its findings the matching lines quoted with their section (a Changelog line marked superseded), or what it searched for and that it found none. If the ledger is stale relative to the conversation, reconcile from the transcript by quotation, never from memory, finding the ledger's lines the same way.

## Loop

Create `<ledger_dir>/<slug>-LEDGER.md` from `stages/ledger-template.md`. Rotate its Secret token on every
material update. Stage numbers are canonical (ledger, METHODOLOGY, decisions log inside the ledger).

| # | Stage — purpose | Read |
|---|---|---|
| **0** | Setup: config, invariants doc, ledger created, `status: ACTIVE` | `stages/stage-0.md` |
| **1** | Capture: every decision as a full sentence with a provenance tag; every owner statement in the owner's words | `stages/stage-1.md` |
| **2** | Forks: mechanism-class choices are posed, never narrated | `stages/stage-2.md` |
| **3** | Sheet: the decision sheet is pasted in chat verbatim and approved by version | `stages/stage-3.md` |
| **4** | Spec: derived from the approved sheet; current design only; changelog separate | `stages/stage-4.md` |
| **5** | Cold contradiction pass on sheet + spec + invariants | `stages/stage-5.md` (+ `stages/common.md`, `stages/role-contradiction.md`; routes: `stages/review-order.md`) |
| **6** | Exit gate: cold drift check, then hand-off to the build | `stages/stage-6.md` (+ `stages/common.md`, `stages/role-drift.md`; routes: `stages/review-order.md`) |
| **7** | During build: teammate questions route back through the ledger | `stages/stage-7.md` |
| **8** | Close: as-built line, ledger `status: CLOSED` | `stages/stage-8.md` |

## The six rules the router enforces on every turn

1. **Provenance or it is not a decision.** Every ledger line carries one tag: `[OWNER <ts> "quote"]`
   (owner's own words; use the owner's name from config), `[PROPOSED:<who> | CONFIRMED <ts> "quote"]`,
   `[PROPOSED:<who> | UNCONFIRMED]`, `[INHERITED:<where> | UNEXAMINED]`, `[DERIVED]` (a pure
   mechanical consequence of a confirmed line, named), or, in cascade mode, `[DERIVED: equivalent rewrite of <what>]`. Nothing hands off while any mechanism-class line
   is UNCONFIRMED or INHERITED. An agent's recommendation, a research report's framing, a teammate's
   self-resolution, and an existing table in the code are all PROPOSED or INHERITED, never OWNER. An OWNER or
   CONFIRMED line whose meaning depends on what the planner said also records it (`rests on`,
   `stages/stage-1.md`).
2. **Direction-carrying decisions are confirmed as a sentence.** If the decision contains an ordering,
   a default, a fallback, a which-first or a which-wins, read it back on its own line in the form
   "X runs first; Y runs only when <condition>" and record the owner's confirmation of that sentence.
   A label ("fallback", "option 4", "b") never confirms a direction.
3. **Unposed forks are forbidden.** Any mechanism-class choice inside an approved direction is posed
   (stage 2), even when you have a preferred answer, and named plainly by mechanism ("a hardcoded
   constant of -9.25 pinned to this model"), never by virtue ("a trustworthy floor"). The class list is in
   `stages/stage-2.md`. A "good to go" on a proposal confirms only the mechanism claims put on their own lines
   (`stages/stage-2.md`); a premise in the prose around them is not confirmed.
4. **The sheet is what the owner approves; the spec is derived from it.** The sheet is pasted in chat
   verbatim (files are not reliably opened); approval is recorded against a sheet version. Anything in
   the spec that is not on the approved sheet is a fork under rule 3. The spec holds the current design
   only; superseded text moves to the ledger changelog.
5. **Invariants are checked, not remembered.** Every sheet and spec carries an invariants table (one row
   per invariant: holds / violates / n.a., with the line that proves it). Cold passes receive the
   invariants doc and the `adjacent_goals` as inputs and report per invariant.
6. **Owner statements are recorded, never corrected.** What the owner says about how a mechanism works, typed or in their own AskUserQuestion answer (a description, a half-remembered
   one, a question that carries one; for an answer, the selected option or the typed text, never the
   assistant's question or the options it wrote that were not selected) is logged in the ledger's
   Owner statements section in their words with its transcript time: a statement, not a decision, and no
   read-back is asked. A draft line that disagrees with it is not the owner's: say in one line where it came
   from, never correct the owner from it, log the disagreement, and surface it when the topic wraps up
   (`stages/stage-1.md`). The drift check compares the spec with every statement, searching the owner's
   messages from the transcripts as well as the ledger (`stages/role-drift.md`, `stages/stage-6.md`).

## Owner-facing output

Owner questions get their own message, answer first, data not summary. Relay and status traffic with
sibling lanes goes in the ledger's Coordination log, never in owner-facing messages. Questions to the
owner go through AskUserQuestion, one question per call, options written as full sentences with the
current default stated and a "none of these" option. In cascade mode, a question or batch put to the owner is reviewed before it is posted, as `stages/review-order.md` ("Text put to the owner") says.

## Stop-for-human

Stop and ask when: a mechanism-class fork is open (stage 2); the sheet needs approval (stage 3); the
contradiction pass or the drift check returns a finding that `stages/review-order.md` sends to the owner
(stages 5 and 6; a finding that an owner line has no answered message is fixed
by adding the message, `stages/stage-6.md`); the invariants doc is missing or unreviewed; config is
missing; a logged disagreement with an owner statement is open when its topic wraps up (stage 1) or the drift check finds one (stage 6); or a teammate's build question changes a mechanism class (stage 7). In cascade mode, work on a topic also stops at its picture post until the owner confirms or corrects it (`stages/cascade-method.md` "The picture check"). Refuse to resolve any of
these by inference, including "the owner would obviously want X".

## Cascade mode

This mode is called **cascade**; the ordinary mode is **normal**. The mode is chosen per request: invoking the skill as `/plan-ledger cascade` turns cascade mode on for that ledger, and `/plan-ledger normal` turns it off for that ledger. A new ledger takes the mode the invocation names, else the config's `cascade.enabled` (absent means normal), and records it in its `mode:` line. An existing ledger keeps the mode on its `mode:` line (a ledger with no `mode:` line takes the config default and gets the line); an invocation naming the other mode for an existing ledger stops, and you tell the owner rather than switch silently. Cascade mode needs the config's `cascade` block; if it is missing, stop and tell the owner the config needs one.

Skip the rest of this section in normal mode; plan-ledger then behaves exactly as described above (the answered-messages file of stages 1 and 6 reads `cascade.owner_transcripts` and the first-use Extract step in either mode).

Purpose: a few owner rules, stated once in a principles sheet, settle most fine-grained decisions. The planner derives each design line from a rule and cites it (that records where the line came from), a cold agent checks each line (`stages/review-order.md`), three cold judges settle the non-obvious ones by majority, and only what the rules cannot settle goes to the owner, in one batch per level; each planning topic starts with the picture check, and a builder question gets none (`stages/cascade-method.md` "The picture check"). The principles are a test an answer must pass, never a justification for the answer, and a cited rule never makes the answer pass. Definitions and procedures: `stages/cascade-method.md`.

Cold-start in this mode: the resume search of "Cold-start / resume" also returns the Cascade block's `principles sheet:` and `levels` lines; read that principles sheet in full, and resume from Open forks, the open items of the Cascade block and the open Owner questions, never by reading the ledger whole.

| plan-ledger stage | reads |
|---|---|
| 0 setup; first use builds the principles sheet | `stages/cascade-first-use.md` (sheet template: `stages/principles-sheet-template.md`) |
| 1 capture, 2 forks | `stages/cascade-method.md`, `stages/cascade-levels.md` |
| 3 sheet approval | `stages/cascade-levels.md` (the owner batch) |
| 5, 6 cold passes | the principles sheet (required), `stages/role-review-cascade.md`, with the clause on text put to the owner in those stages |
| 7 build questions | `stages/cascade-build.md` |
| the level loop (draft, trio, compliance check, red-team, batch) | `stages/cascade-levels.md` |

How the rules above read in this mode: a `[RULE:…]` line is derived, never an OWNER line; in rule 3 "posed" means put through `stages/cascade-method.md` "Order of work", and a fork reaches the owner only when the gap rule or the always-to-owner list sends it there; in rule 4 the owner approves the principles sheet once and each level's batch, and derived lines the owner is not asked about stand on the owner's approval of the rules and count as `stages/review-order.md` says ("What a full review returns"), and are shown in the batch for objection; in rule 5 "checked" extends to the principles: the Cascade block carries a Principles check table beside the invariants table (`stages/ledger-template.md`, "Principles check"), and a cold pass reports as `stages/review-order.md` says ("What a full review returns"); the stop-for-human on a mechanism-class fork or build question applies only to what the gap rule or the always-to-owner list sends to the owner (on a planning topic the picture check is a route beside them), except that rule 6 reads the same in this mode: a surfaced owner-statement disagreement is a contact of its own at the topic's wrap-up, never held for a level's batch; the batch is pasted text in a turn with no question call, which is the exception to the one-question-per-call sentence and to stage 2's "never bundle forks".

Dispatch: cascade agents read `stages/common.md`, `stages/cascade-common.md` and their role file (`stages/role-*.md` for the sift, trio, compliance check and level red-team); the trio judge, compliance checker and level red-team also read `stages/cascade-method.md`. The stage-5 and stage-6 agents read `stages/common.md`, their role file, `stages/role-review-cascade.md` and `stages/cascade-method.md`, not `stages/cascade-common.md`.

## Self-check

The skill's own files are prompts (position-sensitive); non-trivial edits take the guarded-change loop, and what comes before it depends on the kind of change. A change to the skill's text that only writes down a rule the owner has already stated in their own words goes straight to guarded-change with no ledger; anything else is planned in normal mode first; cascade mode is never run on the skill itself; Planning judges which kind a change is. Every proposed patch to the skill states which error the owner caught, with its date, the patch would have caught, and which existing rule it removes or replaces, or that it removes none and why; a patch naming no such error is not built.
Standing criteria: installed copy == repo copy (`diff`); SKILL ↔ METHODOLOGY ↔ stage files consistent
on every shared rule; `stages/common.md` is included verbatim by every dispatched agent and role files
never restate a common rule.
In cascade mode `stages/cascade-common.md` is added for the cascade roles; `stages/common.md` still goes to every dispatched agent.
