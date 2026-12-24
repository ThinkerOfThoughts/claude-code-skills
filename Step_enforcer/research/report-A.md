# Step enforcer research: report A

Researcher A, 2026-12-24. Repo figures (stars / open issues / last push / licence) are from the GitHub API that day; "open issues" includes open PRs.

**How to read the marks**
- [read] = I opened the enforcing source or design doc and name the file.
- [doc] = official docs or the project's own docs/README only. **The claim about behaviour is unverified.**
- [unverified] = search summary, title, or my inference.
- Nothing was installed or run. No behaviour below was tested by me.

## 0. Bottom line

- Nothing found does the whole job for this setup. The closest in shape: **yai333/autonomous-loop** (a mod; 0 stars, no licence), **bmad-loop** (code orchestrator, MIT), **sd0x agentctl** (mod; evidence and gating, MIT), **Archon** (pause/resume/loop, MIT, but a separate app).
- The strongest pattern across finds: the model never owns the "what next" call; **code checks evidence and moves the state itself**. Designs where the model calls a "set status" tool that only checks the status name exists (stagent) or where code only denies tools (statewright, agentctl) leave routes round.
- Two risks to the current idea (mod that drives): **mods fail open** (crash, unload, disabled: nothing refuses), and **the Workflow fallback cannot take input mid-run and resumes only within one session**.

## 1. The platform itself (read first; it decides the design)

### Mods (function hooks) [read: bundled plugin-authoring types `claude-code.d.ts`, `reference.md`; build 2.1.354]
- Gives: `tool.call` hook can return `{deny}`; `$.agent.spawn` starts a subagent (answer arrives on its `turn.complete`); `$.agent.register` defines agent types with restricted tools; `agent.report` shows a subagent's final text; `$.ui.ask` raises the AskUserQuestion dialog (2 to 4 options plus free text); `$.store` persists JSON across sessions; `$.state` is per session; `session.start`, `session.compact`, classic-event hooks.
- Fits needs 1, 2, 3, 5, 6, 8: code can start each step's agent itself, so the main chat model need not orchestrate at all. A spawned agent gets only the prompt the code writes (reviewer blindness is then in code). The code holds the exact text it sent and received, so it can hash it (evidence).
- Gaps and traps:
  - A hook that throws or overruns is **skipped and the chain goes on**, unless it has a `.catch` that denies. Write every guard with `.catch`.
  - A hooks worker that fails its heartbeat unloads the mod. Issue anthropics/claude-code#114008 (open, 2026-12-04): **in the desktop app the mod then stays unloaded and nobody is told** (reporter: 24 times in six weeks) [read issue].
  - `$.ui.ask` rejects when dismissed and in `-p`. A pending dialog is in-process, so persist the pending question in `$.store` and re-ask on `session.start` [inference; not tested whether a dialog survives an app restart].
  - `agent.report` is not raised for Workflow `agent()` agents.
  - Other plugins' hooks may bypass a mod's hook (debug lines "bypassed by") [read types, mechanism not traced].

### Hooks (classic) [doc: code.claude.com/docs/en/hooks, large parts]
- PreToolUse can deny. Fail-open by default; `onFailure: "block"` (v2.1.295+) helps, **but has no effect on Stop or SubagentStop**.
- Stop hook: capped at 8 consecutive blocks by default (`CLAUDE_CODE_STOP_HOOK_BLOCK_CAP`), does not fire on user interrupt; StopFailure output is ignored; SessionStart cannot block. So a Stop hook is a nudge, not a lock.
- #87972: Stop hook not fired after a stream stall [unverified, title/summary].

### Workflow tool [doc: code.claude.com/docs/en/workflows, full]
- Code-driven, loops and branches in the script, separate agents. **No mid-run user input.** Resume only inside the same session (saved results live under the session directory; a new session starts over). Relaunch is a model's Workflow call, so "ask, end, relaunch with answer" depends on the model doing the relaunch correctly. 16 concurrent, 1000 agent calls; waits on usage limits with caveats (desktop app kept open, limited number of waits).
- Open problems [read issue titles/bodies]: #95369 harness injects the user's chat message into every workflow subagent (**breaks reviewer blindness**); #65796 resume restarts from phase 1 after auto-compaction; #119255 a second resume re-runs cached agents; #103316 replayed calls count toward the 1000 cap; #115072 and #115362 ask for a mid-run human input primitive.

### AskUserQuestion [doc: tools-reference]
- Stays open until answered by default; an optional `askUserQuestionTimeout` closes it and tells the model to proceed. #100189: auto-continued at 200 s despite "never" because of an env var. **Treat "no answer / timed out" as not an answer.**

### Skills and compaction [read issues]
- #118075 skills lose force after compaction; #94564 skill not re-attached after manual /compact; #112404 a mandatory reviewer subagent skipped in about 7 runs after compaction. Prompt-only step lists do not survive long runs.

### Subscription login and outside drivers [doc]
- Agent SDK overview: third-party developers may not offer claude.ai login or rate limits unless approved. Legal page: subscription OAuth is for ordinary use of Claude Code and native apps; developers building products should use API keys. **A personal script driving your own Claude Code is not clearly ruled in or out by what I read**; a plugin running inside the desktop app is clearly ordinary use. Check the terms before building an SDK driver.

## 2. Finds, most useful first

### 2.1 yai333/autonomous-loop — closest to the current idea
https://github.com/yai333/autonomous-loop · 0★ · 0 issues · 2026-09-26 · **no licence (ideas only, do not copy code)** · describes itself as demo source
- Mod. Takes tickets through code → evaluate → review → human approval.
- Enforced by: **code**. [read parts: `hooks/index.ts` wiring of `$.agent.spawn`, `$.ui.ask`, `$.store`, `$.clock`, `turn.complete`; `hooks/state.ts` transition table; greps of `hooks/workflow.ts`]
- Loops: RETRY back to coding, review FAIL back to coding, EXHAUSTED to blocked at max attempts. Reviewer is a separate agent. Human: `awaiting_approval` and `waiting_for_human` states. Resume: per-ticket snapshot in `$.store`, loaded on next run; re-creates a missing worktree. Headless waits forever at a human gate [doc].
- Take: a pure transition table (state, event → state) as its own module; save after every transition; a cycle cap; skip one malformed saved record instead of blocking all.
- Get round it: the main model can still do work outside the loop (it is a runner, not a lock) [inference]. Crash of the mod: the run just stops; resumes from the snapshot.

### 2.2 sd0xdev/sd0x-harness, `mods/agentctl` — best evidence and fail-closed design
https://github.com/sd0xdev/sd0x-harness · 197★ · 7 · 2026-12-17 · MIT
- Mod plus shell hooks. It **gates and verifies; it does not drive steps.**
- Enforced by: mixed. [read: `docs/features/agent-control-plane-mod/2-tech-spec.md`, hooks listing]
- Take: deny-list at `tool.call` with `.catch` that denies; **evidence = git fingerprint (HEAD, index, status, content hashes) taken around a declared check command, marked stale the moment the tree changes**; checkpoint in store; a written list of what it cannot stop.
- Get round it (their own disclosure): if the host skips the hook (mod disabled, worker crash) nothing refuses; edit limits bind edit tools only, and in their own test run Claude wrote a refused file with a Bash heredoc. Their "needs-user" path is only verified on the terminal; **desktop was not verified, so it denies**.

### 2.3 bmad-code-org/bmad-loop — most mature "code drives, fresh agent per step"
https://github.com/bmad-code-org/bmad-loop · 214★ · 50 · 2026-12-15 · MIT (LICENSE file; API says NOASSERTION) · early beta
- Python orchestrator, no model in the control loop; fresh CLI sessions in tmux. [doc + tree + issues; `gates.py` skimmed]
- Loops with a max; review in a separate session; CRITICAL pauses for a human; `state.json` + `journal.jsonl`; checks a config digest on resume.
- Take: journal plus state; verify the definition did not change under a paused run.
- Avoid (issues read): #1109 a usage-limit "wrap-up" turn was read as a finished session; #1106 the review trigger was a flag written by the step being reviewed, so a skipped step meant zero review, silently; #1105 skill and harness disagreed on blocking vs background subagents, giving a false HALT that overwrote a finished status; #1111, #1110 related.
- Fit: needs tmux and a terminal, so not need 7 as is.

### 2.4 coleam00/Archon — best pause/resume/loop vocabulary
https://github.com/coleam00/Archon · 24,194★ · 241 · 2026-12-23 · MIT
- Separate app (CLI, web, chat) running YAML workflows over coding agents. [doc: `guides/approval-nodes.md`; **engine source not read**; how it uses a subscription login not checked]
- `wait: attention` node pauses durably; typed forms (message, approval, select, multi-select); an answer that is not a declared option is refused; loop nodes with a completion condition.
- Take: the answer schema and refusal of undeclared options.
- Avoid (closed issues): #1741 chat approvals re-asked forever; #2714 rework after a rejected gate was unreachable; #1429 auto-resume bypassed an approval gate. **Test reject paths and resume paths, not only approve.**

### 2.5 nicknisi/ideation — plan → approve → Workflow execute
https://github.com/nicknisi/ideation · 20★ · 4 · 2026-10-19 · MIT
- [read: `skills/autopilot/SKILL.md`, `workflows/execute-contract.mjs`, `scripts/verify.mjs`]
- Mixed: inside the Workflow the order scout → build → review ⇄ fix → commit is code; the decision to start the Workflow and the human failure gate are prompt-driven.
- Resume: **git commit trailers (`Ideation-Unit:`) mark completed units**, so a new session skips them. Acceptance checks from plan data split into commands and "judgment" checks.
- Take: resume from durable artefacts rather than the Workflow cache (answers its same-session limit). Get round: the model may simply not call the Workflow.

### 2.6 HyunjunJeon/claude-workflow-mods — mandatory DAG with verified nodes
https://github.com/HyunjunJeon/claude-workflow-mods · 12★ · 0 · 2026-11-09 · **no licence**
- Mod; docs in Korean. [doc: `docs/reference.md`; **source not read**]
- Main chat is denied all but read-only tools, so work must go into DAG nodes; every node must declare checks (command exit code, file contains, last line); evidence file per attempt; `/dag approve|reject`; after compaction or /clear a restore block is rebuilt from the original user requests and checkpoints (not from summaries). Lints "vacuous" checks.
- Take: require a check on every step and lint checks that cannot fail; rebuild context from originals, never re-summarise a summary.
- Avoid: heavy; the DAG is written by the model, so the model still decides the steps. Much wider than needed here.

### 2.7 AxGord/claude-workflow — YAML state machines over MCP
https://github.com/AxGord/claude-workflow · 7★ · 0 · 2026-12-24 · MIT
- [read parts: `src/engine.ts`, `human-wait.ts`, hooks]. Mixed: engine in code, model calls it.
- `exec` states routed by exit code; `human:` wait states with recorded answer routes; queue; resume picked up via UserPromptSubmit/Stop; usage-limit handling.
- Take: action states the engine runs itself; the definition format. Get round: the `answer` tool is called from the main chat, so the model can supply the "human" answer; hooks mostly let the call pass on failure.

### 2.8 kiduki77/human-rights — answers a model cannot invent
https://github.com/kiduki77/human-rights · 4★ · 0 · 2026-12-04 · MIT
- [read: `runtime/human.py`, `hooks/approval_guard.py`, `prompt_capture.py`, `session_start.py`]
- **An approval must quote the human's latest captured prompt, typed after the decision point; it is bound to hashes of the plan and code and is void when they change.** Hash-chained events.
- Take exactly this for needs 3 and 8. Get round: path guard is regex on Bash/Write (scripts, `cd` then relative path) [inference]; fails open on bad hook input.

### 2.9 statewright/statewright — per-state tool allow-lists
https://github.com/statewright/statewright · 512★ · 0 · 2026-11-25 · split: engine Apache-2.0, plugins FSL-1.1-ALv2, plus PATENTS.md
- [read: `plugins/claude-code/hook.sh`]. PreToolUse denies tools not allowed in the current state; asks a **remote gateway** (API key); approvals decided in a browser.
- Gets round/fails: no cached state = no enforcement; missing `jq` = exits 0; some tools always allowed. README reports small-model gains [doc]. HN thread had licence and patent objections.
- Take: the idea only. Do not depend on it.

### 2.10 jie-worldstatelabs/stagent — a skill as a stage machine
https://github.com/jie-worldstatelabs/stagent · 25★ · 2 · 2026-05-15 · **no licence**
- [read: `hooks/hooks.json`, `stop-hook.sh`, `agent-guard.sh`, `scripts/update-status.sh`, `workflow.json`]
- Good format: stages with interruptible flag, inline or subagent+model, transitions by result (review FAIL → executing), required inputs, max epoch then escalate; artifacts stamped with epoch and result.
- **Hole (read in code): `update-status.sh` never checks that the new status is the declared transition for the artifact's result; terminal statuses skip checks.** The model can jump to complete. Keyed by session; a corrupt state file is deleted and exit allowed.

### 2.11 Chaarangan/Stepgate — one step revealed at a time (MCP)
https://github.com/Chaarangan/Stepgate · 14★ · 19 (mostly bots) · 2026-12-23 · Apache-2.0
- [read: `docs/how-it-works.md`, `server/src/engine/runs.ts`, `ledger.ts`]
- Gates: schema, predicate, HTTP, human approval via MCP elicitation. The server makes the API calls itself, so evidence is first-hand. Hash-chained ledger.
- **Runs live in memory; idle 30 minutes abandons them; restart loses them.** Unfit for hours-long waits. Take: reveal only the current step; the ledger.

### 2.12 Engines outside Claude Code
| Find | ★ / issues / push / licence | What to take | Catch |
|---|---|---|---|
| microsoft/conductor [doc; tree] | 533 / 25 / 2026-12-18 / MIT | YAML agents, expression routing with no model in the loop, `human_gate` and `questions` step types, checkpoints, a "fleet" view of waiting gates | Copilot by default; Claude Agent SDK provider marked experimental; checkpoints are on failure, periodic ones off by default |
| openclaw/lobster [doc] | 1286 / 2 / 2026-12-22 / MIT | Resume tokens; **once a risky step has started, the approval stays consumed**, so nothing replays | Runs shell pipelines; built for OpenClaw |
| carlosmartinezt/agent-workflow-spec [doc] | 0 / 0 / 2026-12-15 / MIT | Smallest clean model: `gate` verifies a step's output file, `answer` records the human, `next` resumes; question and answer stored in the run | The host model runs the CLI, so nothing forces it |
| github/spec-kit [read: `src/specify_cli/workflows/_execution.py`] | 156,774 / 231 / 2026-12-22 / MIT | **The same persisted execution tree is walked on first run and on resume** | #5763 a skipped rejection kept its verdict so the loop could not re-ask; #5581 concurrent resume race (fixed with a lock); #5955 gate showed the wrong file. Gate step code not read |
| LangGraph [doc: interrupts page] | not checked | `interrupt()` then resume with a value | **The whole node re-runs on resume**: side effects before a question must be repeatable; re-read the world after a long wait |
| Temporal, Inngest, DBOS, Restate [unverified summary] | not checked | Model and tool calls are recorded steps; wait-for-event with a timeout and an explicit no-response branch; a stored approval is history, not current permission | A server or service to run; too much for one desktop user [my judgment] |
| WeaveMindAI/weft [doc README] | 2132 / 6 / 2026-12-23 / NOASSERTION | Human query saves state and lets the worker exit | Its own language and runtime; not checked for subscription use |

### 2.13 Smaller or partial
- **IgnatRozhkoTR/governed-workflow** (9★, Apache-2.0, 2026-12-09) [read: `routes/advance.py`, migration 0026]: backend decides the next phase; user gates only in a separate admin panel; fail-closed hook. README still claims nonces the code removed.
- **agentic-swe** (8★, MIT) [doc]: state file, disallowed transitions refused, approval written from a terminal, policy hook fails closed. Transition code not read.
- **keshrath/agent-tasks** (26★, MIT) [doc]: stage gates; its `require_approval` can be set but nothing records an approval; mod hooks fail open. Heartbeat for dead claim holders is worth copying.
- **obra/superpowers** (343k★, MIT) [read `skills/executing-plans/scripts/task-done`; issues]: mostly prompt, but `task-done` writes the completion line **only if the test command exits 0** and records the commit range. Good tiny pattern. Issues: #2282 implementers dispatched with nothing gating the brief step; #2510 approved plan changed and marked done with checks unmet; #2612 coordinator context grew to 830k tokens; #2377 pressure wording re-injected on compact hurts newer models.
- **ralph-loop** [read `stop-hook.sh`]: Stop hook re-feeds the prompt until a promise string appears or max iterations; the model can print the string falsely. **feature-dev**: prompt only.
- **VictorGjn/workflow-gate** (0★, MIT) [read parts of `workflow-plan-gate.mjs`]: blocks a Workflow until a human approves **that exact script by hash**; notes that a hook killed at its timeout gives no decision; has a chat override phrase.
- **infinri/Writ** (340★, MIT, V2 experimental), **UnBergant/bergant-workflow** (MIT), **open-gsd/gsd-path** (MIT; `approve-plan --expected-head <SHA>`), **contentful/skill-kit** (MIT; skills as typed state machines, but the agent calls the CLI, so nothing forces it), **smartmemory/stratum** (BSL 1.1), **CAPHTECH/state_gate** (MIT; agents submit evidence, not transition commands): [doc] only.
- **ruvnet/ruflo** (85k★, 691 open) [read greps of `workflow-tools.ts`]: runs steps through agents, has paused status; **I saw no approval gate in that file**. Not recommended.
- Mods seen but not read: zach-source/claude-factory (xstate snapshot every tick), Ying-Kai-Liao/flow, agilasadi/orchestrator, alexkads/claude-prime, TomPi-2/agent-crew. Index: karanb192/awesome-claude-code-mods.
- Seen, not read: Jaan-Mustafa/10x-Team, dzianisv/agents-plugins (a judge at each stop), ultus-net/opencode-workflow-guard, darrenhinde/AbilityControl, mossaab/pi-adx-workflow, weft-like others.

### 2.14 Other harnesses (hook support only; no plugin source read)
- **Codex CLI**: PreToolUse can block; broken hooks let the tool run unless set to block; Stop only asks to continue [unverified, community guides].
- **Gemini CLI**: BeforeAgent/AfterAgent can block or force retry; tool validation hooks [doc: geminicli.com/docs/hooks, fragments].
- **Kiro**: PreToolUse can block; Stop hooks can ask the user a confirm question [doc: kiro.dev/docs/hooks, fragments].
- **Goose**: recipe `retry` with shell success checks; no step order or approval gate found [unverified].
- **Roo/Kilo orchestrator**: delegation by prompt; no hard enforcement found [unverified].
- **Cursor, VS Code/Copilot, Qoder**: pre-tool hooks can block; stop hooks can push the agent to continue (Cursor with a loop counter) [unverified, search summary]. Statewright's Cursor integration is reported as advisory only [unverified].
- **Camunda** (BPMN with agents, approvals as process steps) and **statelyai/agent** (XState, alpha) exist as libraries for building your own agent, not for governing Claude Code [unverified, search summary].
Moving harness fails need 7, so these are examples only.

### 2.15 Research
- **arXiv 2611.10884, "Keeping LLM Agents on Procedure: Executable Finite-State Control"** [read abstract and parts of HTML]. State outside context; gates at **tool call, state transition, and end of turn**; in Claude Code with Haiku 4.5: 139 vs at most 48 correct-by-procedure. Restating the instructions or auto-resuming only moved the drift to another shortcut. **The most direct evidence for this project.** No code found.
- **2612.01151 "The Refusal Loop"** [abstract]: refusal messages that name the permitted value led to wrong executions (83 vs 1). Say what is missing, not the value that would pass.
- **2607.02599 AgentLTL**, **2609.30123 HEXIS** (compile skills to state machines), **2609.29921 "Who Holds the Pen?"** (agents claim completion more often than evaluators agree; separate proposal from authority) [abstracts].
- Seen in search only [unverified]: AgentSpec, SOPBench 2503.08669, MENTOR 2610.17039, 2607.22868, 2610.09793.

### 2.16 Older fields
- in-toto attestations [doc spec README]: record "subject (hash) + predicate (what was done, by whom)"; a policy engine checks them. A good shape for the per-step receipt (need 8); signing is pointless when one machine holds the key [my judgment].
- Electronic batch records [unverified, vendor pages]: sequence is enforced at execution time, with a restricted, signed override. A digital record alone does not stop skipping. **Build a deliberate, logged override**, or people go round the whole system.
- Build systems: skip a step when the hash of its inputs is unchanged [general knowledge, not researched].

## 3. How it should not work (lessons)

1. **Prompt-only order fails after compaction** (#112404, #118075, superpowers #2282/#2510; FSM paper).
2. **A guard that fails open is no guard**: mod crash/unload (#114008), missing `jq` (statewright), hook timeout, worker crash (agentctl).
3. **Blocking tools is not blocking work**: Bash heredoc past an edit gate (agentctl t13); #118155, #63786/7 hooks bypassed via Bash and hook script replaced.
4. **A transition tool that does not check the edge** lets the model jump to done (stagent).
5. **The step under review must not decide whether it gets reviewed** (bmad-loop #1106).
6. **Turn ended ≠ step done**: usage-limit wrap-up turns (bmad-loop #1109), promise strings (ralph-loop).
7. **Human gates break on the reject and resume paths**, not the happy path (Archon #1741, #2714, #1429; spec-kit #5763).
8. **Answers can be forged or defaulted**: model-called `answer` tools; dialog timeouts that say "proceed" (#100189).
9. **In-memory or session-keyed state dies** at restart (Stepgate, stagent, Workflow cache).
10. **Coordinator context bloats** when the main chat relays everything (superpowers #2612).
11. **Heavy systems draw the "plan + cheap implement + review is enough" reaction** (HN on statewright) [single thread; thin evidence on abandonment].

## 4. What this means for the current idea

For: code-driven spawn from a mod meets 1, 2, 5, 6 and, with its own records, 8; runs in the desktop app on the ordinary login.

Against, or must be designed for:
- **Silent unload on desktop.** The mod cannot police its own absence. Make "done" depend on receipts that something checks independently (for example a check at hand-over, plus a command hook with `onFailure: "block"` for the final action), and show a visible "run is active" marker so absence is noticed [design suggestion, untested].
- **A dialog is not durable.** Store the pending question first, then ask; re-ask on session start; accept free-text answers from the next prompt.
- **Restart and usage limit**: nothing in the mod restarts itself while the app is closed. Persist before every spawn; on start, treat "spawned, no result" as redo; never infer success from a turn ending (error/limit endings must be told apart).
- **Do not rely on denying the main model's tools** as the guarantee; let the mod run the steps and accept only its own agents' results.
- **Workflow fallback is weaker** than it looks: no mid-run input, same-session resume with open bugs, model-initiated relaunch, and #95369 leaks chat into reviewers. If used, resume from files/hashes (ideation), not from the Workflow cache.
- Unchecked: how much the mod API can change between versions; whether `$.agent.spawn` agents hit limits or permission prompts that stall in the background; whether a dialog survives app restart. **These three want a small spike before committing.**

Suggested borrow list: transition table (autonomous-loop, rewrite, no licence); evidence fingerprint and `.catch` deny (agentctl); quote-and-hash approvals (human-rights); record-only-on-pass (superpowers `task-done`); declared answer options (Archon); consumed approval (lobster); persisted tree walked the same way on resume (spec-kit); gates at tool, transition and turn end (FSM paper).

## 5. Coverage

- **Well**: Claude Code mods/hooks/Workflow docs and relevant issues; Claude Code plugins that enforce order.
- **Partly**: standalone drivers; research (mostly abstracts); LangGraph (one doc page).
- **Thin**: other harnesses (docs fragments or search summaries, no plugin source); Temporal/Inngest/DBOS/Restate; older fields; forum and blog accounts of abandoned systems.
- **Search summary only**: XState/statecharts, BPMN/Camunda, Cursor, VS Code.
- **Not at all**: behaviour-tree libraries (one 2024 paper seen), Prefect, GitHub Actions environments, clinical guideline engines, proof-carrying code, SLSA; Cline, Amp, Crush, Windsurf, OpenHands, Factory, Qwen Code, Pi (beyond repo names); skill_state source.
- The brief's stop rule (three searches in a row with nothing new) was **not reached**: areas listed as thin or not at all would likely yield more. A last round of searches (statecharts, forum reports, other editors, BPMN, repo search) added no find that changes the ranking; no Reddit account of an abandoned enforcement setup was found.
