# Report D: other agent harnesses (not Claude Code), 2026-12-24

Scope: what each harness offers to hold an agent to steps, and what others built on it. Read through the GitHub API or the vendor's docs; nothing cloned or run. "Read" names the file I read (often a grep or a slice of it, not every line). "Unverified" = README, search summary or description only.

## A. Best finds, most useful first

### A1. OpenCode built-in `/goal` (native plugin): a judge loop with disk state
- https://github.com/anomalyco/opencode, `packages/core/src/plugin/goal.ts`, `goal/judge.txt`. MIT, 235,955 stars, pushed 2026-12-24, last goal.ts commit 2026-12-23, release v2.6.7 (2026-12-22).
- Code enforced. An `experimental.idle` session hook asks a tool-less reviewer for one JSON verdict (done / continue / blocked / paused / wait). Code acts on it; continue injects a synthetic message with the next step.
- Stops: 50 rounds; 3 stalls (same reason twice or no tool call since last round); no usable verdict -> paused; 30-minute wait limit.
- Restart: the goal stores a process "boot" id; a goal armed by an earlier process comes back **paused**, never silently resumed.
- Compaction: the round scan pages through stored history, not the active context, because compaction can drop both the round marker and a user's stop. A reminder is re-added before each step (`experimental.step`).
- Judge prompt says the assistant's own claim is not evidence and the objective is untrusted data.
- Gaps: one objective, not a step graph; judge sees the author's transcript (not blind).
- Take: the pause reasons, stall counter, boot-id rule, read-history-not-context rule, "a user stop beats unfinished work".

### A2. OpenCode v2 plugin API: the closest thing to our "mod", and better than Claude Code in places
- Read `packages/core/src/plugin/hooks.ts`, `packages/plugin/src/promise/{plugin,session,tool,permission}.ts`.
- `tool.hook("execute.before")` is the only hook allowed to fail: a `Tool.Error` rejects the call. `permission.hook("evaluate")` can set deny. `session.hook("experimental.idle")` gets the list of still-running background work (shells, subagents). `ctx.session.generate` (side model call), `ctx.storage` (per-plugin KV), `ctx.session.compact`, `synthetic` messages, `ctx.rpc` for UI state. A form API exists for typed user questions (`skill/opencode/api/form.md`); I did not confirm a plugin can create one.
- Better than CC: idle hook knows about background work; side generation and storage are built in. Worse: much is `experimental.*`; v1 -> v2 broke plugins (most community gates below target v1).
- Unverified: whether a non-`Tool.Error` throw blocks; v2 hook coverage in subagents. v1 issue #5894 (hooks missing subagent calls) was disputed in comments and closed by inactivity.

### A3. awslabs/aidlc-workflows: one gate engine, adapters for claude/codex/copilot/cursor/kiro/opencode
- https://github.com/awslabs/aidlc-workflows. MIT-0, 7,286 stars, pushed 2026-12-24, 443 open issues. Read `core/hooks/aidlc-review-freeze.ts`, `-reviewer-scope.ts`, `-state-transition-guard.ts`, `-plan-approval-guard.ts`, `-record-human-turn.ts` (file headers), `harness/opencode/plugin/aidlc-opencode-adapter.ts` (header).
- Code enforced over prompt stages. **Review freeze**: after a terminal review receipt, writes (incl. parsed shell redirections) to the reviewed files are refused, so the receipt still covers the final bytes. **Reviewer scope**: the reviewer is refused reads of sibling units. **Plan approval**: no code writes until an approval record is current. **Human presence**: a `UserPromptSubmit` hook logs HUMAN_TURN; the approval command refuses without one since the last decision. Sub-agents may not run state-changing engine commands.
- Fails open on bad input/missing state, with env-var off switches "for false-positive storms". Headers record field failures that forced each gate: the model backfilled the plan after coding; edited the file after its review and looped into a wedge.
- Human gate records presence, not who or what was approved.
- Take: criterion 8 design (receipt + write freeze), human-turn ledger, delegated agents barred from state verbs. Heavy: the whole framework is far bigger than we need.

### A4. osolmaz/pi-workflows: typed graph engine with a human gate the model cannot answer
- https://github.com/osolmaz/pi-workflows. MIT, 377 stars, pushed 2026-10-08, 8 open issues. Read README, `docs/HUMAN_DECISIONS.md`, parts of `docs/WORKFLOWS.md`, `examples/workflows/human-decision.workflow.ts` (not the engine source: behaviour below is documented, not code-verified).
- TypeScript graph: nodes `agent`, `compute`, `decision`, `humanDecision`, `checkpoint`; edges routed by typed result. SQLite state owned by a separate local server; runs "park" at a human decision and resume later, also answerable over Telegram. The model can answer ordinary checkpoints but **not** protected human decisions (a person uses `/workflow answer`).
- Resume refuses if the workflow source changed; stale revisions rejected; per-step `allowedTools`; effects need an idempotency key or read-back check.
- Weak for us: agent steps run **inside the same conversation** by design (chat does not stay small; author and reviewer share context). Optional `onTimeout` auto-answers a human gate: avoid.
- Take: the step definition format, run/attempt/revision ids, source-hash resume check, one message path.

### A5. yehudacohen/open-artisan: planning-style state machine with isolated reviewer (OpenCode v1)
- https://github.com/yehudacohen/open-artisan. Apache-2.0, 62 stars, last push 2026-06-05, 9 open issues. Read `.opencode/plugins/open-artisan/index.ts` (tool guard, idle, chat.message, approve), `self-review.ts`, `hooks/idle-handler.ts`, parts of `session-state.ts`, README.
- Mixed. Phase table; `tool.execute.before` throws on tools not allowed in the phase (name substring match; bash write operators by predicate). Reviewer is a fresh ephemeral session given only artifacts and criteria, JSON result. State in `.opencode/workflow-state.json` with per-session write locks and schema migration. Idle re-prompts 3 times then escalates to the user.
- **How it leaks**: the user gate is opened by any chat message (sets a flag), and at approval a missing flag only adds a warning, then approves. Advancing depends on the model calling `submit_feedback` and classifying the user's words. Tool guard is by name/regex, so shell indirection gets round it (inferred).
- Take: phase -> allowed tools table, ephemeral reviewer, stall escalation, artifact dependency graph (upstream edit re-opens downstream). Avoid: the fail-open approval.

### A6. Amp plugin API (closed source, docs only)
- https://ampcode.com/manual/plugin-api. `tool.call` returns allow / reject-and-continue / modify / synthesize / error; `agent.end` may return continue with a message, capped (`maxContinuations`, default 5, reset by a user message); `ui.confirm/select/input` with `requireHuman` (must be a person) and `skipIfUnwatched`; `createAgent().run()` for separate agents (default 10-minute timeout); dialogs **throw inside subagents**. No compaction event in the event map (per the docs excerpt).
- Take: `requireHuman` + "who answered" callback is the right shape for our gate.

### A7. Pi extension API: fail-closed tool gate
- https://github.com/earendil-works/pi, `packages/coding-agent/docs/extensions.md`. MIT, 129,317 stars, pushed 2026-12-24.
- `tool_call` returns `{block, reason, terminate}`; **a thrown error in `tool_call` blocks the tool** (other extension errors are only logged). `agent_before_settle` can continue the run; `session_before_compact` can **cancel** or replace compaction; `appendEntry` persists state; `ui.select/confirm/input` dialogs (no-ops in print/JSON mode). No built-in subagents (an example extension spawns them).
- Better than CC on fail-closed default and on compaction control.

### A8. Smaller but instructive
- **vekexasia/pi-extensible-workflows** (261 stars, pushed 2026-11-16, no licence detected) and **QuintinShaw/pi-dynamic-workflows** (624, MIT, 2026-12-24): script workflows with journaled resume, `checkpoint()` approval, fresh subagents. README level.
- **rphang/opencode-workflows** (7, MIT, 2026-12-23): `src/journal.ts`: resume replays cached agent results by sha256 of prompt+options, in start order; first mismatch makes all later calls live; a steered agent is never cached. Take that rule for any relaunch fallback.
- **ZaxbyHub/opencode-swarm** (574, MIT, 2026-12-24): per-task gate evidence files; `src/hooks/delegation-gate.ts` throws on bad coder/reviewer dispatch. `src/gate-evidence.ts` header admits evidence is not tamper-proof against a same-user agent and that any role not blocked from `.swarm/` can write it. Same limit applies to us.
- **codemcp/workflows** (81, GPL-3.0, 2026-11-25): YAML state-machine MCP server with phase guidance that survives compaction, plus an OpenCode plugin. README + file list only; GPL, ideas only.
- **alexander-vyh/escapement** (4, GPL-3.0, 2026-12-24): many single-purpose Python gates and a gate-signal analysis of which fire. File list only.
- **MediaDataFusion/pi-workflow-suite** (18, Apache-2.0, 2026-11-21): `extensions/workflow-tool-guard.ts` blocks work tools until `workflow_progress(step N, active)` is called for the approved step. Take: "declare the step before tools unlock"; the declaration is model-made.
- **OpenHands `/goal`** (software-agent-sdk, MIT): `conversation/goal/controller.py` is a pure decide-only controller (no I/O) with separate sync/async drivers, and checks for a hook-vetoed prompt and pending user input. Good split to copy.

## B. How it should NOT work

1. **Fail-open hooks are the norm.** Factory: a timeout, launch failure, bad JSON or ordinary non-zero exit lets the call run unless `onFailure: "block"`, and that has no effect on Stop (`docs.factory.com/reference/hooks-reference.md`). Goose: same default, `on_failure: block` only for PreToolUse; Stop stays fail-open. Codex: a failed hook blocks only with a failure policy (`events/common.rs`). Qwen: prompt hooks always fail open, silently. OpenHands: only exit 2 blocks; exit 1 does not. Crush: non-zero is non-blocking unless `on_error` deny (`internal/hooks/runner.go`). Gemini: other exit codes are warnings.
2. **"Keep going" hooks are capped or uncapped, never a guarantee.** Goose overrides a Stop hook after 8 consecutive blocks; Qwen 8; Amp 5; Factory no cap. A Stop hook cannot be the only thing that forces the next step.
3. **The claim outruns the code.** darrenhinde/OpenAgentsControl `packages/plugin-abilities/src/opencode-plugin.ts` shows "ENFORCEMENT ACTIVE - Other tools are blocked", but `tool.execute.before` throws only for `script` steps, never agent steps; other errors are swallowed; read/glob/grep always pass (5,009 stars, plugin MIT). ZapoVerde/Playloop's description says it enforces build-review-repair; `src/index.ts` and `state.ts` are stubs that throw "not implemented".
4. **Human gate that accepts anything** (open-artisan, A5): warning instead of refusal because a false rejection felt worse.
5. **Gates that wedge.** opencode-swarm issues #4270, #4271 (closed): phase close blocked permanently by an over-size receipts journal / an impossible file check (33 tasks stuck). AI-DLC ships kill switches for false-positive storms.
6. **Hooks that silently do not run.** Codex issue #32491 (open): `codex exec` skips trusted project hooks without a bypass flag. #41979 (open) asks for fail-closed PreToolUse; #36519 (open): matcher bypassed for namespaced spawn_agent (titles only). OpenCode #47356 (closed): permission hook not fired for `cd`-led shell commands (title only).
7. **Order left to the model.** Goose recipes/subrecipes: separate sessions, but the parent model decides to call them and passes results through its context; `retry` checks only the end state (`crates/goose/src/agents/retry.rs`). Gemini's Conductor extension (3,924 stars, Apache-2.0) is skills full of MUST/HALT text (read `conductor-implement/SKILL.md` lines; its setup `resume.py` not read).

## C. Per harness

| Harness | Own mechanisms | vs Claude Code | Built by others |
|---|---|---|---|
| OpenCode | v2 plugin hooks, permission hook, idle hook, storage, native `/goal` + plan agent (edit deny) | richer in-process API; experimental, churns | many: A3, A5, A8, guards |
| Codex CLI | hooks (PreToolUse, Stop continuation, SubagentStop, compact, permission), failure policy, project-hook trust, native goal extension (`codex-rs/ext/goal`, not read) | about equal (CC-like) | only small/unread plugins found by search; AI-DLC adapter; spyd3r83/workflow-architect hook config (unread) |
| Gemini CLI | BeforeTool deny, AfterAgent deny forces retry, BeforeToolSelection (`docs/hooks/reference.md`) | AfterAgent reject is like Stop; hooks fail open | Conductor (prompt only); no code-enforced workflow extension found |
| Qwen Code | many hook events incl. prompt/function hooks, Stop cap, `/goal` with independent verifier, goal state journaled, turn/token/time budgets (`docs/users/features/goals.md`) | goal budgets and verifier are better than CC's plain Stop hook | nothing gating found (GSD port only) |
| Goose | PreToolUse + Stop block (`hooks/mod.rs`, `ops_stop_hook.rs`), `on_failure`, recipes, subrecipes, retry with shell checks | weaker: two blocking events only | nothing found (repo search x3 wordings, code search x2) |
| Amp | plugin API (A6) | dialogs with requireHuman better | nothing found (repo search x2, code search x2; code search may miss) |
| Crush | PreToolUse deny/halt, many lifecycle events incl. PreCompact that can block; `on_error` deny | about equal for tool gate; no Stop-continue seen (unverified) | nothing found (3 searches) |
| Pi | extension API (A7) | fail-closed, compaction control better | very many: A4, A8 |
| Factory Droid | CC-like hooks; `onFailure: block`; PreCompact blocks only manual; hook `ask` does not force a prompt; **Missions**: orchestrator + milestone validators that only report, fix features loop back (docs/blog, search summary only) | Missions is a built-in closed example of our shape | everything-factory-droid (4 stars, unread); no gate plugin found |
| Aider | none beyond auto-lint/test reflection, `max_reflections = 3` (`base_coder.py`) | much weaker | nothing found (3 searches) |
| OpenHands | SDK hooks (PreToolUse, Stop, UserPromptSubmit), `/goal` controller + judge, critic, stuck detector | similar; goal controller is cleaner | nothing gating found (3 searches) |
| SWE-agent | retry loop with separate reviewer and cost/attempt caps (`sweagent/agent/reviewer.py`) | not a gate; batch only | nothing found (1 search + code read) |

## D. What this says about our idea
- No harness offers "code decides the next step" natively; the best built-ins are single-goal judge loops (OpenCode, Qwen, OpenHands). Graph engines come from plugins (Pi, OpenCode).
- Independent projects converge on: state on disk, tool gate per step, fresh reviewer session, human gate the model cannot satisfy. The leaks are the last one and fail-open hooks. Our mod should fail closed on its own errors and accept a human answer only from the dialog result, never from model-relayed text.
- A tool gate only refuses; the engines that really drive (pi-workflows, OpenCode goal) push the next prompt from code.

## E. Coverage
Well: OpenCode core, Pi core docs, Goose hooks. Medium: Codex hooks source, Factory hook docs, Amp docs, community OpenCode/Pi gates. Thin: Codex and Gemini community plugins, Qwen source (docs only), Crush, engine source of pi-workflows/vekexasia/QuintinShaw/codemcp, Factory Missions (search summary). Not reached: Cline, Roo, Kilo, Cursor, Windsurf, Copilot, Kiro (outside my list or covered by others), Kimi CLI, Grok Build, OMP forks, vercel-labs/durable-harness (368 stars, seen only), FailproofAI, open-gsd, oh-my-openagent, spyd3r83, Sharper-Flow/Advance (file list only). GitHub search rate limit cut one batch; it was partly rerun.
