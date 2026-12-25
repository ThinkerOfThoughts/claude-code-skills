# Report E: editor-based and hosted harnesses (not Claude Code plugins)

Researched 2026-12-24. "Read" = I read the source or doc myself. Doc pages were mostly read through a fetch tool that summarises with a small model, so their exact wording is unverified. Stars/dates are from the GitHub API.

## A. Best finds, by usefulness

### 1. Kiro Crew Task Runner (kirodotdev/KiroCrew)
https://github.com/kirodotdev/KiroCrew · Apache-2.0 · 5.5k stars · ~4,000 open issues+PRs · pushed 2026-12-24 · Python
Read: `docs/system-specs/modules/taskrunner.md` (parts), `src/kiro_crew/task_executor.py` (self_review), decision records in `docs/decisions/`, issue #41569.
- What: a standalone program that drives agents over ACP through a task DAG. Code picks the next step; an LLM only writes the plan (and may replan up to 2 times).
- Enforcement: code. Separate reviewer session gets the real git diff, answers `{"ok":...}`. Review **fails closed**: review error, unreadable verdict, or empty diff = FAILED, with no re-run (a re-run could repeat a push). Only a real rejection reverts the step commit and re-runs once.
- Human stop: `force_approval` blocks even in YOLO; with no approval handler the run fails rather than auto-approving (`requires_approval` without a handler only warns). A step whose reply ends with an `[OPTIONS: ...]` line goes back to pending and pauses the run.
- Resume/crash: `runs.json`; after restart an in-progress step returns to pending with its attempt refunded; auto-approve is cleared so trust must be re-given.
- Evidence: per-step git commit; test verdict (`passed/failed/skipped`) kept separate from step status; optional `status_file` the step must write (missing or unreadable = failed).
- How to get round it: a step that says in prose that it is blocked still passes (stated in the docs). Reviewer sees only the first 8,000 characters of the diff (read in code/doc). A stale status file from an earlier run counts. Without git or a test command the check is weak.
- Take: the failure table (fail-closed review, attempt refund, structured "needs input" signal, never free-text matching). Caveat: built on Kiro CLI, not Claude; large codebase (35k files), borrow design, not code.

### 2. MCP Task Orchestrator (jpicklyk/task-orchestrator)
https://github.com/jpicklyk/task-orchestrator · MIT · 216 stars · 3 open · pushed 2026-12-24 · Kotlin server (Docker)
Read: README, `GatePredicate.kt`, `IndependencePolicy.kt`, parts of `AdvanceService.kt`, `JwtVerifier.kt` (grep), api-reference (grep).
- What: MCP server holding work items that move queue -> work -> review -> done. Your YAML says which notes each stage needs and which skill writes it. Also ships a Claude Code plugin (not examined).
- Enforcement: code, in the server: a transition is refused while a required note is missing or a dependency is unmet. The skill is named only when its stage is reached.
- **Independence attestation**: a note can declare `independent_of`; modes off / warn (default) / reject; flags same_actor, missing_actor, and (with `require_verified`) notes without a signed JWT identity. This is the closest thing I found to requirement 8 for "reviewer is not author".
- Weakness: a gate checks that a note exists, not that it is good (README says so). Actor identity is self-reported unless JWT verification is configured; the default only warns. The quick-start run command is unauthenticated. Nothing stops the agent editing files outside the item flow (only the plugin's hooks, unchecked).
- Take: data model (stage gates, required artefacts, rejection audit rows, seat/actor comparison).

### 3. Cline: hooks and the plugin SDK (cline/cline, Apache-2.0, 72k stars) plus ultus-net/cline-workflow-guard (MIT, 0 stars, 2026-08-21)
Read: `sdk/packages/core/src/hooks/hook-file-hooks.ts` (runBlockingHookCommands), `workflow-guard.ts` (most gates), issues #15901, #16099.
- Own offering: PreToolUse `{"cancel":true}`, context injection, input override; Plan/Act modes; subagents; deep planning with a focus-chain todo; checkpoints (last three from docs/search, not read in source). No step engine.
- Weaker than Claude Code: the runner logs and continues on timeout, bad JSON, spawn error, and never reads the exit code, so a broken hook **allows** the call (read; also #15901, 2026-11-29). #16099: `--hooks-dir` hooks never ran, mode switch over ACP ignored, plugin "require approval" never asked in the TUI. #14586/#14585 (titles only): hooks enabled but never run. Plugins work in CLI/SDK/Kanban, not the VS Code/JetBrains extension (guard README).
- workflow-guard: beforeTool `{skip:true}` gates. Edits blocked without a task list with unchecked items; check-offs only top-down; a check-off needs a new commit with real work (`.cline/task-state.json`); task lines cannot be deleted or reworded. Loops/human stop/review: none. Bypass: regex command matching, shell writes, the model writes the task list itself.
- Take: "tick needs evidence that changed since last tick", "tasks may not silently disappear". Avoid: "cannot tell -> allow" (`commitsIncludeWork` returns true on git error).

### 4. Task Master autopilot (eyaltoledano/claude-task-master)
MIT with extra terms (API says NOASSERTION) · 28.7k stars · 218 open · 2026-12-15 · used from Cursor, Windsurf, Roo etc. as MCP
Read: `tm-core/.../workflow-orchestrator.ts`, `workflow.service.ts`, `apps/mcp/src/tools/autopilot/complete.tool.ts`, state manager (grep).
- A code state machine per subtask RED -> GREEN -> COMMIT; illegal transitions throw; state in `~/.taskmaster/<project>/sessions/workflow-state.json` with backups; resume picks the first unfinished subtask.
- **The hole**: test results are numbers the model types into the tool call (`total/passed/failed`). Also `failed == 0` in RED marks the subtask complete ("already implemented"), so one false report skips a whole subtask. Nothing stops edits outside the machine.
- Take: transition table and persisted-state shape. Lesson: the gate must run the check itself.

### 5. GitHub Agentic Workflows (github/gh-aw)
MIT · 5.9k stars · 524 open · 2026-12-24
Read: docs `reference/safe-outputs.md`, `reference/triggers.md`, `patterns/orchestrator-ops.md` (not the Go compiler: enforcement unverified in source).
- Markdown compiled to a locked Actions workflow. The agent job has no write permission; it emits structured requests that separate jobs validate (type, count limits, allowed values) and execute. Human gate: `manual-approval:` environment, waits hours or days. Steps = jobs / dispatched workflows.
- Their own docs warn: approval does not bind to the revision reviewed; record the approved SHA and verify it.
- Take: "agent proposes, code applies"; bind every approval to a hash. Not usable on a desktop subscription.

### 6. Roo Code subtasks (RooCodeInc/Roo-Code, Apache-2.0, 24k stars, **archived**, last push 2026-05-15)
Read: `NewTaskTool.ts`, `validateToolUse.ts`, grep of `ClineProvider.ts`.
- Modes restrict tool groups in code, including a `fileRegex` on edits (stronger than prompt rules; comparable to Claude Code agent tool lists plus path rules).
- `new_task` persists the parent as `delegated` + `awaitingChildId`, closes it, and on child completion injects the summary as the tool result into the parent's saved history. Good pattern for "stop, survive restart, continue": the pause is a record on disk, not a waiting process.
- Which subtask comes next is the model's choice. Optional `newTaskRequireTodos`. Reported breakage (titles): #8621 subtasks did not return after VS Code closed; #4896 no return after streaming error; #4881 resuming re-executed.
- Packs (all prompt text): RooFlow (Apache-2.0, 1.3k, 2025-06, experimental system-prompt override + memory bank), rooroo (MIT, 369, 2025-06: queue.jsonl + activity.jsonl maintained by the model), roo-commander (717, 2025-11), SPARC mode sets (enescingoz, ruvnet; small, 2025-04). READMEs/descriptions only.

### 7. Kilo Code (MIT, 28k stars, 2026-12-24; now built on the OpenCode codebase)
Read: orchestrator prompt, `workflow-tools.ts`, docs orchestrator-mode.md and workflows.md.
- **Orchestrator mode is deprecated**: any full agent now spawns subagents itself. "Workflows" are just slash commands (markdown). `workflow-tools.ts` is permission filtering for GitLab workflow calls, not step control. OpenCode plugin mechanism applies (covered by others).

### 8. Spec/approval packs
- Pimzino/spec-workflow-mcp (**GPL-3.0**, 4.3k, 2026-07): MCP + dashboard/VS Code extension approvals. Read `approvals.ts`: the tool refuses to delete a pending approval and says "verbal approval not accepted". But it only *reports* BLOCKED; nothing stops the agent from editing code. Take: approval recorded by a UI the model cannot type into. Avoid: a gate that is just a returned string.
- gotalab/cc-sdd (MIT, 3.8k, 2026-10): Kiro-style specs for many agents. `kiro-impl/SKILL.md`: implementer + independent reviewer, exact `VERDICT: APPROVED|REJECTED`, limited rounds, tasks.md as state. All prompt text.
- kleosr/cursordoctrine (MIT, 9 stars): Cursor hooks. `.scope.json` intent required before edits; `stop` hook sends a final-review follow-up, `loop_limit: 3`. `failClosed:false`; no scope file = allow. Toy, but a clear stop-hook loop.
- TruVerifAI/copilot-hooks (no licence, 2 stars): hook gates with host adapters (VS Code, Copilot CLI, cloud, Cursor, Codex, Gemini); releases bound to **hashes of the risky diff hunks**. Deliberately fail-open; needs their paid service. Take the hash binding idea only.
- htekdev/agentic-ops (MIT, 2 stars, 2026-03): YAML "Actions-like" checks on Copilot hooks; per-action validation, no step order (README only).
- vanzan01/cursor-memory-bank (no licence, 3k): VAN/PLAN/CREATIVE/BUILD/REFLECT commands; prompt only; simple tasks skip phases by design. See lesson on removed custom modes.

## B. Harness by harness: what it offers itself

| Harness | Own step-holding features | Versus Claude Code |
|---|---|---|
| Cline | cancel hooks, plan/act, subagents, checkpoints | Weaker (fail-open hooks, several unenforced restrictions) |
| Roo Code | modes with tool/file limits, orchestrator/new_task, todo list | Mode file limits are neat; no hooks seen in the file tree; archived |
| Kilo Code | subagents, slash-command workflows, permissions | Nothing for step order |
| Cursor | ~20 hook events; `subagentStart` can deny; `stop`/`subagentStop` `followup_message` with `loop_limit` (default 5); `failClosed` option; plan mode | Close to Claude Code. Per-hook `failClosed` is better. Default fails open. Doc page redirects to docs.grok.com |
| Windsurf / Cascade (now docs.devin.ai) | pre-hooks block with exit 2; workflows (markdown) | No stop-continue found (page summary only); weaker |
| Copilot CLI / cloud agent | `preToolUse` deny, `agentStop`/`subagentStop` `block` (cap 8) | Command preToolUse **fails closed** on crash/non-zero (better); timeouts and HTTP fail open |
| VS Code Copilot | custom agents, handoff buttons (a human clicks to the next agent), subagents, hooks (preview), agent-scoped hooks | Handoffs are a human-driven step chain; subagents are stateless and model-chosen |
| gh-aw | compiled jobs, safe outputs, environment approval | Much stronger, but CI-only |
| Kiro IDE | specs (requirements/design/tasks) with review UI; "Quick Spec" skips approvals; hooks incl. Pre/Post Task Execution, PreCompaction (exit 2 cancels compaction) | Task hooks not documented as able to block; compaction cancel is something extra |
| Kiro Crew | see find 1 | Stronger: it is a real engine |
| Continue | plan mode; CLI hooks Claude-compatible (read `hookRunner.ts`: exit 2 blocks, errors allow; loads `.claude/settings.json`) | Same or weaker. **Repo no longer maintained, read-only** (README) |
| Zed | tool profiles, allow/deny/confirm patterns | **No agent hooks found** (2 web searches + issue search; #57890 and #60565 closed as "completed" but no hooks docs found, so unverified whether something shipped) |
| Junie CLI | hooks: PreToolUse, Stop block/retry, `blockOnError` for fail-closed, block cap 8; plan mode waiting for user | Good: opt-in fail-closed. ACP hosts fire only SessionStart/PreToolUse/SessionEnd |
| Augment (Auggie) | PreToolUse block, Stop block (search summary only) | Claude-like; nothing on step order (1 search; thin) |
| Antigravity | PreToolUse deny, Stop `continue`; user hooks fail open; admin hooks fail closed | Similar |
| Devin | plan "wait for my approval", playbooks (text), sleep/wake sessions, structured output; CLI has Claude-like hooks with Stop block | No playbook step enforcement found (3 searches). Cognition has been moving toward auto-proceed |
| Jules | plan approval that **auto-approves on a timer** | Anti-pattern for us (search summary) |
| Trae, Warp, Qoder, Tabnine | Qoder/Tabnine have hooks pages; Trae/Warp nothing found (one combined search) | Not examined |

## C. How it should NOT work (lessons)

1. **Fail-open gates are silent.** Cline runner continues on any hook failure (#15901); Antigravity, Continue, Junie default, Cursor default, Copilot timeouts likewise. A broken or slow gate looks exactly like a passing one. Our gate needs its own "did I run?" record.
2. **Hooks do not reach every agent or every session.** Copilot CLI: hooks did not fire in background/sub-agents (#2293, #3013: a subagent could run the forbidden command) and stopped firing after resume (#3575); all closed as completed since. Check subagents and resume explicitly, on every host version.
3. **A step that "finishes its turn" is not a step done.** KiroCrew #41569: blocked steps and unanswered questions were marked passed and dependents ran. Fix: a structured needs-input signal.
4. **Subagents cannot ask.** Cursor forum 160115: subagent guessed rather than stopped; staff: they return one result only; also the main agent sometimes did the work itself so the reviewer subagent never ran. Return `NEEDS_INPUT`; verify the subagent actually ran.
5. **Stop-and-wait in text is ignored.** Cursor forum 170274 (five-step planning command: phases marked done with scope unconfirmed, plan written in one pass), 152108, 149279. Suggested fix there: marker file the user creates, and a hook that stops the agent touching it.
6. **Model-reported evidence.** Task Master accepts typed test counts; cline-workflow-guard's list is written by the model; rooroo's log too.
7. **Runaway loops need caps** and caps end enforcement: Copilot and Junie give up after 8 blocks, Cursor 5 by default. A stop-hook design must treat "cap reached" as failure, not completion. One Cursor user removed a looping stop hook altogether (forum 160562, via search summary).
8. **The host takes the feature away.** Cursor removed custom modes in 2.1 (memory-bank moved to commands); Roo Code archived; Continue frozen; Kilo dropped orchestrator mode.
9. **Gate script bugs.** TruVerifAI comment: large stdin not drained made "gates off" look like "gate failed to launch" on Cursor/Windows.
10. Kiro IDE: user report that PreToolUse exit 2 did not block on Windows (#10857, closed as duplicate of #8264); #3599: agent claimed tool failures and left spec tasks undone (early 0.x build).

## D. Against our current idea
- The strongest engines (KiroCrew, gh-aw, Archon-type) are **outside** the agent: they start sessions. In-harness gates everywhere have holes (subagents, resume, fail-open, @-mentions that bypass tools in Cline #15901).
- Out-of-turn refusal by hook cannot be complete; make the *artefacts* the gate (hashes, diff, actor), so bypassed work simply does not count.

## E. Coverage
Well: Cline, Kiro/Kiro Crew, hook failure behaviour. Medium: Roo, Kilo, Cursor, Copilot, gh-aw, MCP orchestrators. Thin: Windsurf, Augment, Devin, Junie, Zed, Antigravity, JetBrains AI Assistant (not checked), Amp/Factory (not mine, not checked), Reddit (no direct reading), gh-aw source. Not reached: Trae, Warp, Qoder, Tabnine in detail; Amazon Q; Cursor cloud/background agent behaviour; shrimp-task-manager and Pensieve sources (found, not read). GitHub search rate limit dropped some early repo queries (SPARC, memory-bank, kilocode workflow).
