# Step enforcer: merged research (2026-12-24)

Reports A to F, plus a new read of two engines. Nothing was run.

**Marks.** "A".."F" = which report says it. "[read now]" = I read the source for this merge, in parts. "[1 report]" = one report, not re-checked. "[unverified]" = no report checked it. A **mod** is a Claude Code plugin with code in it. **Fails open** = when the guard breaks, the action goes through.

**Headline.** No report found anything that does all eight requirements.

## The two engines read for this merge

| | pi-workflows (osolmaz) | claude-workflow (AxGord) |
|---|---|---|
| Licence | MIT, 377 stars, pushed 2026-10-08 | MIT, 7 stars, pushed 2026-12-24 |
| Size | `engine.ts` 1,941 lines, `store.ts` 5,191; all of `src` 2.2 MB, plus a separate server process and SQLite | `engine.ts` 6,317 lines, `queue.ts` 4,418; `src` and `hooks` 2.1 MB |
| Separation from host | Good. The engine files I checked import nothing from Pi; agent steps go through one interface (`AgentStepExecutor`) | Poor. The engine imports queue, worker pool, Codex, cost ledger and lesson-keeping code, and tracks Claude session and process ids |
| State | SQLite, owned by the server | One JSON file per session, written to a temp file, renamed, under a lock |
| Recommendation | **Pattern.** Reuse as a library is legally possible, but brings a database, a native module and a server. Whether a mod can load these is [unverified] | **Pattern.** Too entangled to lift. Using the whole plugin as it is remains possible |

**pi-workflows [read now].** The loop is simple: run a node, record it, save, follow the edge; a step maximum stops endless loops. Resume refuses if the definition's hash changed and reruns an interrupted step. The model's `workflow` tool cannot answer a protected human decision; that takes the typed `/workflow answer` command or the interactive view. Limits: any connected session client may submit a decision, so a model with a shell might [inference, untested]; an optional timeout default answers with no person. Normal agent steps share the person's session, as D says, but D missed that one built-in workflow starts separate read-only reviewer sessions (project docs).

**claude-workflow [read now].** An unlisted move is refused with the legal ones named, and a human wait is left only by the recorded route. But the model calls the `answer` tool; "only the user's own answer" is just its description (A, B). **Correction to B:** the definition copy taken at start is in memory only, so after a server restart the session runs whatever YAML is on disk (a source comment says so).

## 1. The ten most useful finds

**1. AWS AI-DLC** ([awslabs/aidlc-workflows](https://github.com/awslabs/aidlc-workflows), MIT-0). Take: approval needs a "a person typed something" record newer than the question; passed-review files are frozen; reviewers cannot read other work. Avoid: its size (one file of 30,000 lines); guards that fail open. C, D. But presence is not consent: open issue #4315 (C).

**2. Paper "Keeping LLM Agents on Procedure"** ([arXiv 2611.10884](https://arxiv.org/abs/2611.10884)). No code found. Take: state outside the context; gates on tool calls, on moves between steps **and** on ending the turn. Small-model result: 139 of 200 against 48; without the end-of-turn gate 6. Avoid: over-strict guards, which rejected good work. A, B, C agree.

**3. AxGord/claude-workflow** ([link](https://github.com/AxGord/claude-workflow), MIT). Take: the YAML state format; the `human:` wait state; per-state visit caps that restart after a human answer; usage-limit wake-up. Avoid: model-recorded answers; the size. A, B, C.

**4. sd0x-harness, `mods/agentctl`** ([link](https://github.com/sd0xdev/sd0x-harness), MIT). Take: evidence as a git fingerprint (commit, index, file hashes) around a check run by code, stale once anything changes; every guard denies on its own error; a written list of what it cannot stop. Avoid: it only gates, it does not drive. A shell command got past it in their own test. [1 report: A, design document, not the code]

**5. pi-workflows** ([link](https://github.com/osolmaz/pi-workflows), MIT). Take: typed steps; run, attempt and revision ids; source-hash check on resume; the separate human answer path. Avoid: timeout defaults; steps in the main chat. C, D.

**6. nicknisi/ideation** ([link](https://github.com/nicknisi/ideation), MIT). Take: resume from durable evidence (git commit trailers name finished units), not from a tool's cache; reviewers return a fixed verdict format; blocking findings force FAIL; three review rounds. Avoid: it falls back to prompt-driven steps when its engine is missing (C), and nothing forces the model to start it (A).

**7. s2005/skill_state** ([link](https://github.com/s2005/skill_state), MIT). The most readable mod of our shape: allows only the next action, keeps state, asks by dialog. Avoid: no deny-on-error, subagents not gated, compacts every turn. B, C.

**8. kiduki77/human-rights** ([link](https://github.com/kiduki77/human-rights), MIT). Take: an approval must quote the person's latest prompt, typed after the question, and is tied to hashes of plan and code. Avoid: its path guard matches shell text. [1 report: A]

**9. OpenCode's built-in `/goal`** ([anomalyco/opencode](https://github.com/anomalyco/opencode), `plugin/goal.ts`, MIT). Take: named pause reasons; a stall counter; a run started by an earlier process comes back **paused**; read the full history, since compaction can drop a marker or the person's "stop". Avoid: one goal, not a step graph; the judge sees the author's transcript. [1 report: D]

**10. bmad-loop** ([link](https://github.com/bmad-code-org/bmad-loop), MIT by its LICENSE file). Take: a plain program picks steps; "finished" comes only from a hook event or process exit, never from model prose; its failure history (below). Avoid: it drives terminal sessions, not the desktop app. A, B, C.

**Also worth a look:** yai333/autonomous-loop, a mod very close to our idea, **no licence, ideas only** (A); Archon, MIT, best pause design (A, B, C); statem, Apache-2.0, small graph-and-check format (C).

**Disagreement on statewright:** A and B read `hook.sh` (fails open); C read a mod, `connect.js`, with deny-on-error. The plugin's `hooks.json` loads the mod; whether `hook.sh` is still wired is open. The engine crate is Apache-2.0, the Claude Code plugin FSL-1.1-ALv2 (not open source in the usual sense), and there is a patent notice. It needs their remote service.

## 2. The parts our plugin needs

**Step definition file.** Best: pi-workflows (typed nodes; every choice needs a destination) and AxGord (YAML, visit caps). Check every field when loading and treat unknown as an error: Spec Kit once let a mistyped `on_reject` report a rejected gate as completed (B, C).

**Who decides the next step.** Code, from a table of (state, result) to state. Best small example: autonomous-loop's transition table, rewritten (A). A "set status" tool that checks only the status name lets the model jump to done (stagent: A, C).

**Starting an agent and taking its result.** The mod calls `$.agent.spawn` and receives the answer as a later turn-completed event (A, B, C; platform types). Example: autonomous-loop. Nothing spawns after the person presses Stop (B, C).

**Evidence per step.** The code, never the model, writes: agent id, step, round, hashes of exact inputs and outputs, hash of the instruction, model, verdict. Best model: in-toto's "this step's input must be exactly that step's output" (F), with agentctl's fingerprint. A result should quote something real, not "ok" (F).

**Stale results and round numbers.** Key every record by step and round, stored explicitly (F). A step stays current only while those hashes match (F). Refuse a late result from before a restart using a per-attempt token (Absurd, F). stagent's round number on every artefact is the Claude Code example (B, C; no licence).

**Blind reviewers.** The reviewer gets only the prompt and files the code gives it. KiroCrew gives a separate session the real diff and counts any review error or unreadable verdict as a failure (E). AI-DLC refuses reviewers other reads (C, D). The Workflow tool leaks the person's chat message into agents (#95369, #96640, both open; A, C). Whether a mod-spawned agent is clean is [unverified].

**Human question and proof of an answer.** Save the question first, then show the dialog. Accept only the dialog's return value or a typed command, never model-relayed text. Tie the answer to question id, round and artefact hash; re-ask if any changed (Terraform's stale-plan refusal, F; Archon, B, C). A dismissed, timed-out or "no response" result is no answer (A, B; #100189). Do not use MCP elicitation: the desktop app declines it unshown (B).

**Pause and restart.** State on disk, written by rename; on session start, show where the run stands and re-ask. A started step with no result is redone, never assumed done (A, F). Snapshot the definition **to disk** at start (AxGord's memory copy is the counter-example). Nothing runs while the app is closed (B, C).

**Usage limit.** A limit stop can look like a finished turn: bmad-loop read a wrap-up turn as completion (A). Do not charge the step an attempt (KiroCrew refunds on restart, E). The app continues by itself only while the session stays open, at most three times (B, [1 report]).

**Refusing actions out of turn.** A `tool.call` hook returns deny, with `.catch` denying too: a hook that throws or times out is otherwise skipped (A, B, C). A settings PreToolUse hook with `onFailure: "block"` is a second lock (B). Allow a short list during a step; matching forbidden shell text is bypassable and also blocks harmless commands (B, C). The refusal should name legal next steps (SkillCFI paper, B), but not the value that would pass (paper 2612.01151, A).

**Stopping an early finish.** A Stop hook blocks the turn's end with the pending step (AI-DLC lists the cases where stopping is allowed; C). It is overridden after 8 blocks in a row with no tool call (A, B, C) and ignores `onFailure`. So it reminds; the real lock is that hand-over refuses without all records.

**Crash behaviour.** A crashed hooks worker unloads the mod; in the desktop app it stays unloaded and nobody is told (#114008, open; A). An unreadable state or verdict means stop and tell the person. Never delete it and carry on (ralph-loop does: B, C).

**Proving the plugin is running.** Show a permanent "gate on, step N, round R" line (C), and have hand-over check the records independently (A, E). No find proves its own presence well. [open]

**Recorded skip on the owner's word.** A skip only through the dialog or a typed command, with reason, time and artefact hash, listed at hand-over (F: process-mining "required but not done"; electronic batch records, A). Without a legal way past, people or models find an illegal one (F). AxGord's `force` with a reason exists (B), but the model can call it [not checked].

**Display of progress.** AxGord and statewright draw a pane (B, C). Also notify outside it: AxGord's owner saw a wait a day late (B).

## 3. How it should not work, most frequent first

1. **Guards that fail open** (A to E): statewright with `jq` missing; bergant on a bad file; Cline on any hook error; most harnesses' defaults.
2. **The model records its own progress, approval or test results** (A to E): Task Master accepts typed test counts, so one false report skips a whole task; stagent; Spec Kit's resume answer.
3. **Prompt text as the only guard**, especially after compaction (A to E): claude-code #112404, #118075, #118875; superpowers #463 (both reviewers skipped).
4. **A stop hook treated as a lock** (A to E): capped at 5 to 8 in many harnesses. Reaching the cap must count as failure.
5. **Tool gates walked round** (A to E): shell heredocs, `tee`, `sed -i`; subagents or resumed sessions where hooks did not fire (Copilot, since closed).
6. **Reject and resume paths untested** (A, B, C, E, F): Archon re-asked approvals forever and once auto-resumed past a gate; Spec Kit kept an old rejection; Workflow resume restarts after compaction (#65796).
7. **Stale verdicts and approvals** carried onto changed text (A, C, E, F).
8. **"The turn ended" or "done" taken as step done** (A, B, C, E): KiroCrew marked blocked steps passed; ralph-loop's promise word.
9. **Over-building** (A, B, C): AxGord, bmad-loop, AI-DLC.
10. **Gates with no exit, or wrong blocking** (B, C, D, F): agent-tasks' approval nothing can record; opencode-swarm wedged 33 tasks; subagents blocked from their own tools.
11. **State held in memory or a live session** (A, B, C): Stepgate loses runs on restart.
12. **The step under review decides whether it is reviewed** (bmad-loop #1106, A).
13. **Silent waits; dialogs lost on app quit** (B, C).

## 4. What speaks against building our own

- **It cannot be made unbypassable.** The person can switch it off; a model with a shell can edit state files (B, C, D).
- **It can vanish silently** on the very platform we target (#114008) (A).
- **"Survives restart" is weaker than it sounds:** nothing moves until someone opens the app (B, C).
- **The ground moves.** The mod interface is young and version-gated (B, C); other hosts removed or froze features people built on (E).
- **Code proves who ran on what text, not that the work was good** (B). Gates stop actions; they do not create work (C).
- **The cost and size record is bad.** AI-DLC, bmad-loop and AxGord are very large. In the paper, easy tasks gained nothing at 1.33 times the cost, and the stronger model's gain was inconsistent. One user found each new misbehaviour needed a new rule (C).
- **Something close already exists.** AxGord is MIT, runs as a Claude Code plugin, and covers branches, loops, human waits, restart and limits. Its gaps are evidence by text version, model-recorded answers and no per-step tool gate. **Nobody installed it or anything else.** Trying it could show the need is smaller than a new engine. A Workflow script is the weaker alternative: no input mid-run, resume only in the same session (A, B, C).

A counterweight: F judges our core (transition table, JSON state file, hash check) to be a few hundred lines [F's own estimate, untested].

## 5. Open points only a test of ours can settle

1. Does an agent spawned by a mod see anything beyond what the mod gives it (chat, CLAUDE.md, memory)?
2. Does a dialog survive an app restart, and is re-asking clean?
3. What do spawned agents do at a usage limit or a permission prompt: stall, fail, or look finished?
4. Does `$.ui.ask` ever auto-answer on this desktop version?
5. Do `tool.call` hooks fire for every spawned and resumed agent here?
6. After a forced hooks-worker failure, what tells us the gate is gone? Does a settings hook still hold?
7. Can the model reach the state and store files by shell, and does a deny rule stop it without blocking normal work?
8. How often does a step get skipped with our own planning flow and model, with and without the gate?
9. Can the effort level of a spawned agent be set? AxGord says no [their claim].

Also open: whether an outside driver program is allowed on a subscription login (A, C: unclear). It does not affect a mod.

**Thinly covered:** Reddit and first-hand accounts of abandoned setups; behaviour trees and BPMN engines; most other harnesses' community plugins. No report met the brief's "three empty searches" stop rule, so more finds probably exist.
