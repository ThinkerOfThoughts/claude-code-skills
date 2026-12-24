# Report B: code that holds an agent to the steps of a flowchart

Research date: 2026-12-24. Nothing was cloned or run. Source and docs were read through the web and the GitHub API. Stars, licences and dates are as GitHub returned them on the research date. "Read" names the files I opened. Anything marked **unverified** comes from a README claim, a search summary or an issue author's claim that I did not check.

## 0. Summary

- No project found does all eight requirements. The closest whole system is **AxGord/claude-workflow** (MIT). It covers branches, loops, human waits, restart and usage limits. It does not bind evidence to exact text versions (none seen), and its model can record the human's answer itself.
- The three hardest parts each have a usable example: the tool-call gate (skill_state, stagent, SkillCFI), freshness and version evidence (stagent epoch, jannotix digests, wfgate revisions), and the human wait (AxGord `human:`, Spec Kit `gate`).
- The most important platform facts for our design are in section 2. Several go against the current idea.

## 1. Finds, most useful first

### 1.1 AxGord/claude-workflow. STARTING POINT and EXAMPLE
<https://github.com/AxGord/claude-workflow>. MIT. 7 stars, 0 open issues, about 720 commits, pushed 2026-12-24, created 2026-02-26.

- **What:** a Claude Code plugin. Workflows are YAML state machines run by an MCP server, with a mod that draws a pane, a dashboard, a task queue and hooks.
- **Read:** README, `hooks/hooks.json`, the tool-gate, subagent-stop, turn and limit-stop hooks, `src/human-wait.ts` (top), `src/engine.ts` (`answer` and human-wait lines only; the file is about 263 KB), `src/tools.ts` (`answer` tool), `docs/workflow-yaml.md` (human section), parts of `docs/concepts.md`, `action-states.md`, a dispatch research note.
- **Enforcement:** mixed. The engine refuses a move that the current state does not allow. The model chooses among the allowed moves. `exec` and `fetch` states route on exit code or HTTP result with no model. `force` with a reason exists. It gates workflow moves, not the agent's ordinary tool calls (I saw gates for queue and trust writes, not a per-step tool allowlist).
- **Loops:** `max_visits` with `on_exhausted`, `max_transitions` (default 50). After a human answers, the other states' visit counts restart, so a "fix" round keeps its full allowance.
- **Human stop:** `human: {question, show, answer_key, passes, stop, resume}`. The wait is written to the session file and frees its worker slot. Moving out without an answer, or by a route other than the recorded one, is refused. **Hole:** the `answer` tool is called by the model in the main chat. "Call it only with the user's own answer" is only text in the tool description.
- **Resume:** state saved atomically (temp file, rename, lock). Workflow definitions are copied at start, so editing a YAML file does not change a running task. After restart, `claude --resume` picks sessions up. A hook after `/compact` prints the active position. A usage-limit hook parses the reset time and wakes workers. Abandoned after 7 suspended days by default.
- **Evidence:** values the model reports into context; token counts taken from transcripts. No content digests seen (unverified across the whole engine).
- **Bypass:** any agent holding a session id can call `transition` and write context; their docs say a call with no caller id is not judged.
- **Take:** the `human:` state design and its refusals, definition snapshot at start, visit caps and their reset rule, usage-limit wake, and their own notes: module variables die on reload, nothing runs while the owning session is closed, only the main chat can resume an agent the user stopped, and a pane alone did not notify the owner (a wait was noticed a day late).
- **Avoid:** the size (a huge engine file, about 700 KB changelog, 31 bundled skills, needs Node 22).

### 1.2 s2005/skill_state. EXAMPLE (our mod shape)
<https://github.com/s2005/skill_state>. MIT. 0 stars, created and pushed 2026-09-26.

- **Read:** `plugin/hooks/register.ts`, `lib/gate.ts`.
- **Enforcement:** code. A real function-hook mod. Every non-exempt tool call must be deeply equal to the one action the current state allows, else it returns `deny`. State is schema-checked, kept in `$.state` and copied to `$.store` by session id. A `$.ui.ask` wizard asks the user.
- **Weak points:** the gate applies only to the main loop (calls with an `agentId` pass). I saw no `.catch` on the tool-call hook, so a throwing hook lets the call through (documented behaviour, section 2). It compacts the transcript every turn, which is heavy.
- **Take:** the deny, state mirror and ask code shape.

### 1.3 Research: executable state machines outside the model. EXAMPLE and evidence that it works
- **arXiv 2611.10884**, "Keeping LLM Agents on Procedure" (first 100k characters read). A daemon keeps state on disk; a tool-call gate, a transition guard (shell checks, optional model review) and a stop gate. On a 200-account benchmark, Haiku 4.5 with the machine got 139.2 faithful and correct against 48.4 for the best baseline. The Sonnet 4.6 gain was inconsistent. Without the stop gate the score was 5.7. Easy coding tasks gained nothing and cost 1.33x. Over-strict guards hurt. Code availability unclear.
- **arXiv 2611.24185**, SkillCFI (first 100k read). Compiles skill text into a flow graph that a plain checker verifies, then gates each call. A refusal lists the legal next steps (recovery from refusal rose from 21% to 65%). Blocked 240 of 240 known-vocabulary violations; a plain allowlist let 80 of 80 through. Only steps visible at the tool boundary can be enforced, content quality is not guaranteed, and none of 53 public skills compiled as written.
- **Take:** legal-next-steps in every refusal; a stop gate is essential; expect to rewrite the skill into an explicit form.

### 1.4 jie-worldstatelabs/stagent. EXAMPLE (freshness proof)
<https://github.com/jie-worldstatelabs/stagent>. No licence, so no code reuse. 25 stars, 2 open, pushed 2026-05-15.

- **Read:** stop hook (parts), agent guard, README, parts of ARCHITECTURE.
- **Enforcement:** mixed. Each stage must produce an artifact carrying the current `epoch` number and a non-empty result, or the Stop hook blocks. The epoch rises on every move, so an old artifact cannot satisfy a new visit. A second subagent launch for the same stage and epoch is denied. `max_epoch` 20 escalates. Stages are marked interruptible or not.
- **Bypass:** the model writes the artifacts itself. The default cloud mode stores artifacts on the vendor's server.
- **Take the idea:** an epoch per visit, and a launch ledger.

### 1.5 jannotix/claude-code-cycle-plugin. EXAMPLE (review evidence)
<https://github.com/jannotix/claude-code-cycle-plugin>. FSL-1.1-MIT. 0 stars, pushed 2026-09-19.

- **Read:** README, built `gates.js`, licence. The guard hook was not read.
- Roles: architect, executor, two isolated reviewers, and an arbiter that judges against the original request. The candidate is frozen byte for byte with digests before the gates; delivery re-checks the digests; records are hash-chained and signed; a missing gate counts as failed; five repair rounds at most. Enforcement claims beyond `gates.js` are README-level (unverified).
- **Take:** freeze, digest, re-check at hand-over; missing means failed.

### 1.6 yashok111/wfgate. EXAMPLE (which version did each reviewer read)
<https://github.com/yashok111/wfgate>. MIT, 0 stars, pushed 2026-11-20. README only (unverified). The review workspace is a git repo; it records the revision each reviewer read, checks that findings are closed per round, and has a preflight hook on Workflow calls. Directly relevant to requirement 8.

### 1.7 github/spec-kit workflow engine. EXAMPLE (gate step) and lesson
<https://github.com/github/spec-kit>. MIT. About 156,800 stars, 231 open, pushed 2026-12-22.

- **Read:** workflows README, part of `steps/gate/__init__.py`.
- A gate prompts in a terminal and returns PAUSED otherwise; `specify workflow resume` continues. Their code now validates the `on_reject` value because an unknown or mis-cased value made a rejected gate report COMPLETED and walk past the review. Control characters are stripped from options.
- **Take:** validate every definition field at load; unknown means error, never pass.

### 1.8 statewright/statewright. EXAMPLE, licence risk
<https://github.com/statewright/statewright>. 512 stars, pushed 2026-11-25. Engine Apache-2.0, gateway FSL-1.1-ALv2, plus a patent pledge on a provisional patent that does not cover multi-team commercial use (`PATENTS.md`).

- **Read:** `plugins/claude-code/hook.sh`, `crates/engine/src/guard.rs`, README parts.
- Per-state allowed tools enforced by PreToolUse deny; approval gates; guards compare values the model itself sends. If the gateway is unreachable it says it is running without enforcement and drops the cache (fails open). Needs their service and an API key.
- **Take:** ideas only.

### 1.9 Chaarangan/Stepgate. EXAMPLE (gates that check real results)
<https://github.com/Chaarangan/Stepgate>. Apache-2.0. 14 stars, 19 open, pushed 2026-12-23.

- **Read:** README, `server/src/engine/runs.ts`, `docs/how-it-works.md` and `docs/connect.md` parts.
- The agent sees only the current step; gates are JSON Schema, JSONLogic, HTTP check or human approval; the server makes the API calls itself, so evidence is real responses; hash-chained ledger with verify. **Runs live in memory**, so nothing survives a restart. Human approval uses MCP elicitation, which **their docs say the desktop app declines without showing it**.
- **Take:** gate types and ledger. Do not use elicitation.

### 1.10 bmad-code-org/bmad-loop. EXAMPLE (program drives the agent)
<https://github.com/bmad-code-org/bmad-loop>. MIT per its LICENSE text. 214 stars, 50 open, pushed 2026-12-15.

- **Read:** README, `gates.py` (notification parts). The 788 KB engine was not read.
- A plain Python program with no model in the control loop starts a fresh session per step in tmux. Completion comes only from a Stop hook or session death, never from model prose. It checks status, baseline commit, non-empty diff and runs verify commands; fresh-context review with bounded rounds; environment faults do not use up attempts; desktop notification plus an ATTENTION file.
- **Take:** completion signals, fault classing, notification. **Avoid:** it drives terminals, not the desktop app.

### 1.11 obra/superpowers. EXAMPLE (small ledger scripts) and lesson
<https://github.com/obra/superpowers>. MIT. About 343,000 stars.

- **Read:** `hooks.json`, `task-done`, `review-package`, `resuming.md`.
- Only a SessionStart hook (also on compact); steps are prompt text. `task-done` appends the completion line only if the test command passes. `review-package` builds the reviewer's input from recorded base and head commits and refuses an empty or wrong range. The model runs these scripts and could write the ledger by hand.
- Issue #463 (closed): the controller skipped both reviewer subagents and confirmed itself despite "never skip" text. Issue #1120: the two-stage review loop spiralled on trivial tasks. (Issue bodies as read earlier; fixes unverified.)
- **Take:** code builds the reviewer's package; code writes the completion line.

### 1.12 UnBergant/bergant-workflow. How it should not work
<https://github.com/UnBergant/bergant-workflow>. MIT, 5 stars, pushed 2026-12-11. **Read** the hooks and `lib-state.sh`. A Stop hook checks step order over a state file **that the model writes**. It allows the second stop whenever `stop_hook_active` is true, allows on a malformed state file, and does not gate Bash. One good idea: which steps need the user is defined in the hook, so the model cannot downgrade a gate.

### 1.13 Other sources read, narrower value
| Project | Licence, stars, pushed | Enforcement and point |
|---|---|---|
| gierdo/pi-workflow-executor | MIT, 0, 2026-12-01 | Read README, gate runner. YAML, SQLite, optimistic revision check, exit-code gates, approve/reject/chat, loop thrash guard. Evidence strings self-reported. |
| dioptx/weft | MIT, 31, 2026-12-19 | Read guard engine. Regex deny-list of other steps' commands; fails closed on guard error but exits 0 on bad input JSON; model-writable approval file. |
| IgnatRozhkoTR/governed-workflow | Apache-2.0, 9, 2026-12-09 | Read three hooks. Approval only in a separate admin panel (good). Bash writes matched by regex (bypassable). Forces compaction by tmux keystrokes. |
| coleam00/Archon | MIT, about 24,200, 2026-12-23 | Read approval-node guide, resume snapshot (start). Resume from an event log; a changed question drops the old answer and asks again (take). Approval gates were replaced by wait nodes in a breaking change. Closed #1549: a re-run silently resumed a failed run with old arguments. |
| microsoft/conductor | MIT, 533, 2026-12-18 | Docs grep. YAML, deterministic routing, human gate with timeout, checkpoints, at-least-once recovery. Likely API billing (unverified). |
| anthropics ralph-loop plugin | official | Read `stop-hook.sh`. State in a project file the model can edit; it deletes the state and lets the session stop on corrupt input; isolates by session id, but an empty stored id falls through. |
| snarktank/ralph | MIT | Read `ralph.sh`. A shell loop around `claude --print`; done when the model prints a promise word. Not enforcement. |
| keshrath/agent-tasks | MIT, 26, 2026-11-28 | README lines. Stage gates on artifacts and comments. Its `require_approval` setting has no way to record an approval, so a stage using it can never be left (lesson: test every gate's exit). |
| AshminPy/groundwork | no standard licence, 1 | PR text only; source not located (unverified). Claims review evidence tied to current code and `approve` refused inside a Claude session. |

### 1.14 Seen by metadata or search only (all unverified)
barkain/claude-code-workflow-orchestration, LocTran12310/egd (refuses stale proofs), rct-labs/gated-flow (git-enforced acceptance), caphtech/state_gate, agentic-swe, ruvnet/ruflo, nicknisi ideation (the path I guessed for its source did not list), 10x-Team (README says hard gates; no hook code checked), ai-bouncer, pi-foreman, sttvk/workflow-gates, fabro-sh/fabro (has human-in-the-loop and checkpoint docs, not opened), dagu (GPL-3.0), Backlog.md, beads, gastown, task-master, gsd-core, cc-sdd, feature-dev (secondary sources say it is prompt text only).

### 1.15 Other harnesses (search summaries, unverified)
- **OpenCode:** a `tool.execute.before` plugin hook that throws blocks the call (one repo's probe), while another report says exceptions are ignored; MCP calls may not be covered; the plugin API changed in 2.0.
- **Goose:** recipe order is requested in the prompt; retry checks run shell commands.
- **Roo Code** subtasks: issues report a subtask not returning to its parent, mode lost after interruption, and finished subtasks re-run on resume.
- **Kiro:** quick mode skips approval gates by design; reports of hooks not blocking subagent tools.
- **Pi:** several workflow packages with checkpoint dialogs; none read.

### 1.16 Other fields: what to borrow
- **in-toto / SLSA:** a layout lists steps and who may sign each; each step leaves a signed record of input and output hashes; a verifier checks order and hashes. This maps directly to requirement 8 (skill steps = layout, step evidence = record). Search summary level.
- **Durable engines** (Temporal, DBOS, Restate, Inngest): a human wait is a durable record plus an event that resumes the run; nothing has to stay running. Vendor-blog level. They need a service and drive API-based agents, so borrow the pattern only.
- **LangGraph:** resuming after an interrupt re-runs the whole node from the top, so side effects repeat (docs/issues, search level). Make each step safe to run twice.
- **Clinical decision support:** alerts are overridden 49 to 96% of the time (search level). Keep hard stops few and meaningful; require a written reason for an override.

## 2. Platform facts that shape the design

From the official docs unless marked otherwise.

**Mods (our plugin idea)**
- `tool.call` sees subagent and MCP calls too; returning `deny` without `next` refuses.
- **A hook that throws or times out before `next` is skipped, so the call goes through**, unless a `.catch` returns `deny`. A `.catch` that itself times out is skipped too. Own-time limit is 40 s (v2.1.339+), `.catch` 15 s.
- `$.ui.ask` time does not count against the limit. It rejects when dismissed and in `claude -p`.
- `$.state` ends with the session or `/clear`, `/resume`, `/branch`. `$.store` is a JSON file under `~/.claude/plugins/store/` (4 MiB, purged after `cleanupPeriodDays` with no read or write). The model can reach that file with Bash unless the mod denies it. `$.fs.write` is not atomic.
- `$.agent.spawn` returns once the agent starts; its answer arrives as `turn.complete`. Nothing is spawned after the user pressed Stop or past a host limit.
- Mods work in the desktop Code tab from v2.1.286, not in WSL; hooks are not copied to SSH hosts. Some refusals depend on turn and budget limits.
- AxGord's notes (their claim): effort cannot be set on a plugin spawn; a user-stopped agent cannot be messaged.

**Settings hooks (a backstop)**
- A crashing or timed-out PreToolUse hook does not block unless `onFailure: "block"` (v2.1.295+). `onFailure` has no effect on Stop or SubagentStop.
- **A Stop hook is overridden after 8 blocks in a row**; the count resets when Claude calls a tool. So a stop gate delays, it cannot hold.
- Plugin and settings hooks fire inside subagents.

**Questions and waiting**
- `AskUserQuestion` waits for ever by default (`askUserQuestionTimeout: "never"`). A user reports 200 s auto-answers despite that setting on 2.1.274 to 2.1.283 (anthropics/claude-code #100189, closed not planned; unverified). **Code should treat an answer that says "no response" as no answer.**
- MCP elicitation is declined unshown in the desktop app (#89858, open).
- A usage-limit stop continues by itself only while the session stays open, and stops after three automatic continuations. After a long computer sleep the user must press Enter.

**Workflow scripts (our fallback)**
- "No mid-run user input"; the script has no file or shell access; `Date.now` and random are disabled.
- Resume works only within the same session; a fresh session starts over. A run does not continue by itself after exit.
- Issues: #65796 (open) resume restarts after auto-compaction; #95076 (closed as fixed) resume re-ran every agent; #80249 (closed, not planned) background workflow dies at session boundary; #103207 usage-limit resume wakes all agents at once.

**Skills and compaction**
- #118075 (open, 2026-12-17): re-attached skills were treated as background after compaction and most review steps were skipped. #119541 (open): a 7-step process did only step one afterwards. Both are user reports.

## 3. How it should not work

1. **The model records its own progress or approval.** bergant (state file), stagent (artifacts), statewright (guard values), superpowers (ledger), AxGord (`answer` tool). Code must take results from the agent events and the human's click directly.
2. **Gates that fail open.** Unreachable server (statewright), malformed file or second stop (bergant), corrupt state deletes the loop (ralph), unknown `on_reject` (spec-kit), bad input JSON (weft), uncaught hook error (mods default).
3. **Prompt text as the guard.** superpowers #463, claude-code #118075 and #119541.
4. **A stop gate treated as a lock.** It is capped at 8, and without one the paper's results collapse. Use it as a reminder; gate the actions.
5. **State in memory or tied to a live session.** Stepgate loses runs; Workflow resume is same-session and has had restart bugs.
6. **Silent waits.** AxGord's owner saw a wait a day late. Notify outside the pane.
7. **Resume that silently re-runs or silently reuses.** LangGraph re-runs the node; Archon once resumed with stale arguments. Show what will resume and ask.
8. **Gates with no way out** (agent-tasks approval) and **no way to stop looping** (superpowers #1120). Every gate needs a tested exit and a round cap with escalation.
9. **Over-building.** AxGord and bmad-loop have grown very large; the paper found over-strict guards hurt and easy tasks gained nothing.
10. **Blocking by pattern-matching shell commands** (governed-workflow, weft, bergant). It is bypassable. During a step, allow a short list instead.

## 4. Against our current idea (plugin mod), and what follows

- The gate fails open by default; every gate needs `.catch`, and even that can time out. Back it with a PreToolUse hook using `onFailure: "block"`.
- Nothing runs while the app or session is closed. Waiting hours is fine only because state is on disk; continuation needs a person to open the session.
- The mod API is young and version-gated. Keep the flowchart engine a plain module with no mod calls, so the mod is a thin adapter.
- The model can reach the state files by shell. Deny writes to them, and check a hash chain on load. This catches honest slips and tampering after the fact, not a determined model.
- Code cannot judge whether an agent's work is good, only that the right agent ran, on which text, and returned which verdict.
- Against the Workflow fallback: it is weaker still (no mid-run input, same-session resume).

**Suggested shape (mine, not found anywhere as a whole):** a YAML or JSON flowchart checked strictly at load and snapshotted at start; state on disk outside the project, written atomically; the mod spawns each step's agent and takes its verdict from the completion event; per visit an epoch plus a digest of the exact text reviewed; refusals name the legal next steps; human questions recorded with a key and the digest of their inputs, re-asked if inputs change, plus a desktop notification; round caps with escalation.

## 5. Coverage

- **Covered well:** Claude Code plugins, mods and hook packs with enforcement; standalone drivers; the official docs on mods, hooks and Workflows.
- **Covered thinly:** other harnesses (search summaries only, no source read); papers (two read in part, others only seen in search); durable engines, LangGraph, Temporal; forums and HN (through search summaries); attestation and clinical systems.
- **Not covered:** statecharts and behaviour trees, BPMN engines, CI approval systems, build systems, electronic batch records and interlocks, proof-carrying code; Codex CLI, Gemini CLI, Cursor, Windsurf, Copilot, Aider, Cline, Kilo, OpenHands, Amp, Crush, Factory, Qwen Code; source of ruflo, ideation, 10x-Team, agentic-swe, state_gate, feature-dev. I did not reach "three searches with nothing new" in the thin and uncovered areas.
