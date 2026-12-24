# Step enforcer (working name)

**Status: parked as its own project. Nothing of the real engine is built.** This folder holds the research,
a throwaway test plugin and these design notes.

## Problem

A skill is only text in the context. Nothing makes its steps run. Steps get skipped, most of all after a
compaction: an invoked skill gets its first 5,000 tokens back, but its stage files are not put back. We have
seen it ourselves: a planning run skipped four steps although the skill had been started properly.

## Goal

A process definition that code walks like a flowchart, with eight needs:

1. Code, not the model, decides which step is next. No step is skipped silently.
2. Branches and loops: a review fails, the work goes back, it is reviewed again.
3. Stops for a human's answer, which may come hours later, then goes on from there.
4. Survives context compaction, an app restart and a usage-limit stop.
5. Steps are done by AI agents with judgment; reviewers are separate agents that do not see the author's
   reasoning.
6. The chat the human talks to stays small.
7. Works from the Claude Code desktop app on Linux with a subscription login.
8. Code can check the evidence for each step: which agent did it, on which exact version of the text.

## What was tested

All on Claude Code 2.1.354, desktop app, Linux.

**The Workflow tool:**

- Its agents can message the main chat; the main chat cannot message them.
- A script can loop on an answer file.
- A script can end on a question and be relaunched with the answer; finished steps come from saved results.
- A trivial agent costs about 64,000 tokens to start.
- Not tested: relaunch after closing the app.

**A plugin with code** ([`prototype/`](prototype/)):

- Code started each next step by itself, 0.1 to 0.8 seconds after the last step or answer.
- A question dialog with choices and free text reached the next step.
- An action out of turn was refused while the question was open and allowed once the flow was finished.
- A check that crashed still refused.
- The app was closed with the question open and opened again: the place was kept and `continue` asked again.
- In the desktop app the dialog cannot be dismissed without an answer.
- A step agent without the global notes costs about 1,300 tokens or less to start.
- Not tested: a check that runs into the time limit in the live app, closing the app while an agent runs, a
  usage limit, and the app unloading the plugin.

## Direction

- A plugin of our own.
- A small engine in plain TypeScript with thin adapters: Claude Code first, and the Pi harness if it stays
  cheap.
- One SQLite database for decisions and step records. An agent looks them up by query instead of reading a
  long text ledger. A replaced decision is marked as such. A readable copy is written out. A plugin cannot
  load a database module, so the database is reached through a small helper program.
- Results are taken only from agent-finished events, never from the model's own claim.
- Approvals come only from the dialog or a typed command.
- Every check refuses on its own error.
- A separate settings hook refuses when the plugin is not running.
- Every record carries a round number and content hashes.
- An "ask me later" choice.
- A recorded way to skip a step on the owner's word.
- Few interruptions.

## First use

The planning skill's build-question loop. Until the engine exists, an agent runs the planning skill, not the
session the owner talks to.

## Rejected

- AWS AI-DLC as a base: the main model drives it and does most of the work in the main chat.
- Reusing the pi-workflows or claude-workflow engine: one brings a database module and a server a plugin
  cannot load as they are; the other is too entangled to lift.
- Code from autonomous-loop or stagent: neither has a licence.
- A Workflow script as the main solution: the model has to relaunch it, and it takes no input mid-run.

## What is here

- [`research/BRIEF.md`](research/BRIEF.md): the brief the researchers got.
- [`research/MERGED.md`](research/MERGED.md): the merged findings. Start here.
- `research/report-A.md` to `report-F.md`: the separate reports.
- [`research/ai-dlc-study.md`](research/ai-dlc-study.md) and
  [`research/pi-workflows-study.md`](research/pi-workflows-study.md): two closer looks.
- [`prototype/`](prototype/): the test plugin.

The research is a snapshot from 2026-12-24. It was read, not run, and its claims about other projects are
only as good as its marks say. It was written before the plugin test, so some questions it calls open are
answered above.
