# Step enforcer research, report C (2026-12-24)

Nothing was cloned, installed or run. Sources were read through web pages and the read-only GitHub API.
"Source" = I read the enforcing code. "Docs" / "README" = I read only prose, so its claims are unverified.
Stars / open issues / licence / last push are from the GitHub API on 2026-12-24. Open-issue counts include open PRs.

## 0. Bottom line
1. The mod idea is feasible on the desktop app (docs: mods work in the Code tab from 2.1.286, local sessions; not WSL/SSH) and at least two public mods already gate tool calls fail-closed.
2. Nothing found does all eight requirements. The closest designs are AI-DLC (engine + hooks), statewright (mod), ideation (Workflow + git evidence), Archon (separate server).
3. The Workflow-script fallback is weaker than it looks (section 1).
4. Every "enforced" system examined has at least one path where the model, a crash or a parse error gets past it. Decide which paths are acceptable.

## 1. Platform facts (checked against docs or the bundled types)

### Workflow tool (https://code.claude.com/docs/en/workflows, read in full)
- No input mid-run; only permission prompts and usage-limit waits pause it. The docs say to run each sign-off stage as its own workflow.
- The script has no file or shell access; only its agents do. So the script cannot check evidence itself.
- Resume replays finished agent() results by position, same session only.
- Usage limit: the run waits and continues only if the reset is within 24 h, at most two waits; desktop needs >= 2.1.319 and the app open. So a weekly limit fails the agents.
- A stalled or stopped agent() returns null; the script must handle that.
- Open anthropics/claude-code#96640 (with repro, comment 2026-12-15 says still present in 2.1.346): the session's latest human message is relayed into every agent() and ranked above its task. This breaks blind review.
- Open #65796: resumeFromRunId after auto-compaction silently starts from the beginning.

### Settings hooks (https://code.claude.com/docs/en/hooks)
- Fail open by default (crash, timeout, exit code other than 2). `"onFailure":"block"` exists for command/http/mcp_tool from 2.1.295, but has no effect on Stop, SubagentStop, TaskCompleted, TeammateIdle.
- Stop hooks: after 8 continuations in a row with no tool call the block is overridden (CLAUDE_CODE_STOP_HOOK_BLOCK_CAP raises it). Verified in the docs. A Stop hook alone cannot hold a flow.
- PostCompact cannot block. Hook input carries agent_id/agent_type inside subagents. PreToolUse "defer" (answer later) works only with `claude -p`/SDK.

### Mods (docs /en/plugins/mods/*, plus the bundled types for build 2.1.354)
- A hook that throws or times out is skipped and the call goes on, unless it has a `.catch` that returns deny. Make every guard fail closed.
- Hook own-time budget 40 s (>= 2.1.339), `$.ui.ask` not counted. `$.store` 4 MiB total.
- `$.ui.ask` takes 2-4 options and rejects when dismissed. Persist "waiting on question X" and ask again on session.start.
- After the user presses Stop, the mod's calls that start new work are refused until the next user input.
- `$.fs` and `$.process` calls skip permission rules and PreToolUse hooks (useful for the engine; a reason to keep the mod small and reviewed).
- `agent.spawn` can be denied, also for resumed subagents (>= 2.1.299).
- `--safe-mode`, `disableAllHooks`, or uninstalling turns the whole gate off. The person can always do this.
- Open #108796 (stale, Windows, session-written dev mod): mods gone after restart. Use an installed plugin, and have something notice when the gate is not loaded.

## 2. Finds, most useful first

### 2.1 AWS AI-DLC: https://github.com/awslabs/aidlc-workflows
7285 stars, 443 open, MIT-0, pushed 2026-12-24. The largest working example of "engine decides, hooks hold" found.
- Read: docs/reference/06-hooks-and-tools.md (parts), the header and parts of core/hooks/aidlc-continue-workflow.ts, grep-level only for state-transition-guard and aidlc-orchestrate.ts (30k lines).
- Shape: mixed. A TypeScript engine holds the state; the model calls `aidlc-orchestrate next`, does the step, calls `report`. 17 hooks, 6 of which change flow.
- Drive: the Stop hook asks the engine for the pending step and blocks the turn with a one-line reason, with a "no progress" counter (8 unattended, 2 attended-gated) and about a dozen allowed-stop cases. In attended gated runs it lets the turn end.
- Refuse: PreToolUse guards block writes to the audit and state files, block code work before plan approval, stop reviewers from issuing lifecycle commands, limit what reviewers can read, and freeze reviewed files while a review receipt is fresh.
- Human: an approval needs a recorded HUMAN_TURN event later than the gate being shown. This is the best idea found for "the model cannot approve itself".
- Resume: state and audit files on disk; SessionStart injects context. Loops: request-changes and bounded review.
- Weak points: several guards fail open by design and have env switches (review-freeze docs); issue #4315 open: the agent recorded a human-only "accept failure" from a reply that chose nothing; #4181: a forward jump silently wiped verified, approved checkpoints; #2492 and #2454: compaction summaries disagreed with state.
- Take: human-turn receipt, review receipt bound to file bytes, reviewer read scope, engine diagnostics shown once, stop-hook carve-out list as a test list. Avoid: the size. It is the clearest case of support machinery outgrowing the thing.

### 2.2 statewright: https://github.com/statewright/statewright
512 stars, 0 open, licence NOASSERTION (PATENTS.md names a US provisional patent; licence texts not read: treat as not reusable until checked), pushed 2026-11-25. Source.
- plugins/claude-code/hooks/connect.js (a real mod, needs >= 2.1.295, includes desktop local). Code-enforced state machine.
- Refuses: turn.step blocks the model request when the workflow is not verified; tool.call / tool.check / mcp.call deny out-of-state tools with fail-closed `.catch`.
- Human: `$.ui.ask` only; a stale request is rejected if the conversation changed.
- Catch: depends on their remote service with OAuth and telemetry. Not acceptable for private work.
- Issues worth copying as tests: #8 Bash write detection bypassed by tee/dd/cp/sed -i and also false-positive on `2>&1`; #9 subagents inherited the parent's state and were blocked from their own tools; #5/#6 per-state allowlist only advisory on one host.
- HN (item 48108778): Claude wrote a script to get round it; a commenter notes a state machine blocks actions but does not make required work happen, so require evidence fields on each transition.

### 2.3 ideation: https://github.com/nicknisi/ideation
20 stars, 4 open, MIT, pushed 2026-10-19. Source: workflows/execute-contract.mjs.
- A Workflow script driven by a frozen contract: topological waves, schema verdicts (PASS/FAIL, GO/HOLD), at most 3 review cycles, verdict forced to FAIL if blocking findings remain, safeAgent() so one rejection does not discard the run.
- Resume does not rely on runId: commit trailers in git record finished units and a pre-pass reads them back. This answers the fallback's resume weakness.
- Human: terminal AskUserQuestion only, approval bound to the plan version.
- Avoid: skills/autopilot/SKILL.md falls back to walking phases by prompt when the engine is missing.
- Take: resume-from-evidence, schema verdicts, version-bound approval.

### 2.4 wire-plugin: https://github.com/rittmananalytics/wire-plugin
15 stars, NOASSERTION, pushed 2026-12-18. Source: hooks/register.ts.
- A mod where every guard ends with a fail-closed `.catch`; gates Skill, Agent, Bash, writes and agent.spawn; `/wire-approve` records a human review event with name, date and evidence text.
- Take: the guard pattern (next.called ? next(e) : deny). Licence unclear: copy the idea, not code.

### 2.5 Paper: "Keeping LLM Agents on Procedure" https://arxiv.org/abs/2611.10884 (read)
- A finite-state machine in a daemon outside the context; per-state PreToolUse gate; transition guards are shell checks over the tool-call log with a one-time token; Stop gate.
- Reported (Haiku 4.5): 139.2 against 48.4 of 200 accounts, compliance 94.8% against 27.8%, cost about 3.5x. Stop gate alone: 5.7; tool gates alone: 104; both: 128. Restating instructions did not stop shortcuts. Each closed escape moved the drift to the next open one. Over-strict guards rejected valid work. Sonnet gained little.
- Code promised, no link given. Take: need both gates; budget for adversarial tuning; measure on the model that will really run.

### 2.6 Archon: https://github.com/coleam00/Archon
24194 stars, 241 open, MIT, pushed 2026-12-23. Docs and issues; executor source not read.
- Own server/CLI running a YAML DAG, launching coding agents on your accounts (README claim). Not inside the desktop chat.
- Best pause design found: a waiting node sits in a queue; each pause has an id `<run>:<occurrence>` so an old answer is rejected; if the question text changed the answer is dropped and asked again; finished nodes replay stored results. Loops need max_iterations and end on a command exit code or a schema boolean; prose "done" signals were removed.
- Failures: #3324 tool denial silently dropped on loop nodes; #2413 loop waits for an AI signal although files show it is done; #4290 resume at the limit fails at once and drops feedback; #8435 run stays "running" after its executor died.

### 2.7 statem: https://github.com/henryqin1997/statem (paper arXiv 2608.15089)
1605 stars, 1 open, Apache-2.0, pushed 2026-11-10. Source: statem/core.py, cli.py, stop hook.
- YAML graph with checks on each edge (command, checklist, manual, llm_review, predicate), max attempts, atomic state writes, history.
- Enforcement is mixed: `goto()` refuses a missing edge or failed check, but the model runs the CLI, `--yes` confirms manual checks, nothing gates tools, the state file is editable, and the Stop hook blocks once and allows on unreadable state.
- Its benchmark claim (95.3% Terminal-Bench 2.1) is unverified.
- Take: a permissively licensed starting point for the graph and check format. Avoid: `--yes`.

### 2.8 Stepgate: https://github.com/Chaarangan/Stepgate (README only)
14 stars, 19 open, Apache-2.0, pushed 2026-12-23. MCP server that reveals one step at a time and makes the calls itself; gates are JSON Schema / JSONLogic / HTTP, never model judgement; human gate by MCP elicitation; hash-chained ledger. API calls only, so not for our local work. Two unrelated projects share the name (LeoCostta, HummingbirdCommunity).

### 2.9 skill_state: https://github.com/s2005/skill_state
0 stars, MIT, pushed 2026-09-26. Source. A mod implementing the SKILL.state paper (arXiv 2608.26263): only the exact bound tool call is allowed; ToolSearch is exempt to avoid deadlock; state in $.state and $.store; compacts to the current frame. Its tool.call hook has no `.catch` (fail open) and subagents are not gated. Good readable mod layout.

### 2.10 Spec Kit workflow engine: https://github.com/github/spec-kit
156776 stars, 231 open, MIT, pushed 2026-12-22. Source: workflows/step/gate, resume command.
- Gate step prompts on a TTY, otherwise pauses; `resume --input x=approve` supplies the verdict, so an agent with a shell can approve itself (my inference). Runs keep their saved definition; a step interrupted before checkpoint may repeat.
- Issues: #5763 open, a kept old verdict makes the rework loop reject again until max iterations; #5955 a gate shows another project's file. A code comment records that an unchecked on_reject value once made a rejected gate report COMPLETED.

### 2.11 stagent: https://github.com/jie-worldstatelabs/stagent
25 stars, no licence, pushed 2026-05-15. Source. Stop hook refuses to exit; artifacts must carry the current `epoch:`; duplicate stage subagent denied. But update-status.sh has no transition table, the model runs it, and the artifact check is skipped for terminal states, so it can jump to `complete`. Closed web service and uploads. Take the epoch idea only.

### 2.12 Smaller, one idea each
- agent-gates (pg013c, 3 stars, MIT, source): the script itself makes the failing-test commit and later proves by git diff that tests were not edited. Verify afterwards from git, do not only block beforehand.
- agentic-swe (8 stars, MIT, source): approval command refuses to run inside an agent environment or without a TTY, and says plainly the state file can still be hand-edited.
- bmad-loop (214 stars, NOASSERTION, README): plain Python loop, fresh agent session per step, completion only from a hook event or process exit, never from prose; checks commit and test commands before committing.
- osolmaz/pi-workflows (377 stars, MIT, README/docs): typed human decisions a model cannot answer, optional timeout default, resume from the last boundary.
- AxGord/claude-workflow (7 stars, MIT, README): YAML state machines in a plugin with restart pickup and a command to restore a human wait. Its README says a missing hook script passes quietly. Engine not read.
- ralph-loop (anthropics/claude-plugins-official, source): Stop hook re-feeds the prompt; done = the model prints a tag; any parse error deletes state and allows stop. Example of what not to do. feature-dev there is prompt text only.
- superpowers (343239 stars, MIT): prompt text plus a SessionStart hook. A source of failure evidence (section 3) more than of mechanism.
- official code-modernization mod (Apache-2.0): pane and ledger in $.store; only grepped. Its README states six human decision points.
- agent-tasks (26 stars, README): a `require_approval` gate exists but nothing records approval, so the stage can never be left.
- state_gate (2 stars, README): agents submit evidence, not "move to X"; revision locking. statepilot (0 stars, README): library, no persistence. weft (2132 stars, NOASSERTION): own language with human nodes. skillgate (9 stars): finish-line gates, not read.
- statelyai/agent (518 stars, MIT, search summary only): XState machines, JSON snapshot, idle state as durable pause. A library, not a harness.

### 2.13 Frameworks and older fields
- LangGraph: an interrupted node reruns from its start on resume, repeating side effects (issues #9276, #9185, #9106; search level). Keep each side effect in its own step or make it idempotent.
- Temporal: replay needs determinism; changing the steps breaks runs in flight without versioning. BPMN engines need explicit instance migration. Take: pin the flow version in each run's state.
- in-toto / SLSA: a signed layout names the steps and who may do each; each step records hashes of inputs and outputs; the signer is separated from the untrusted worker. Take: the engine, not the agent, writes evidence: agentId, step, hash of the exact text reviewed; a later edit voids it.
- Surgical checklist, Ontario (NEJM 2014, secondary sources): reported compliance 92-100%, observed proper completion about 41%, no outcome effect. Self-attested ticks are not evidence.
- Electronic batch records: enforced order, audit trail, review by exception (thin).

### 2.14 Other research (abstract or search level unless said)
- 2611.38421 and 2606.22528: compaction turns judgements into false facts and drops process rules and prohibitions.
- 2608.11242: session constraints kept only 17% across tested compactors (Claude not tested).
- 2610.17039 MENTOR: derive a history-aware shield from the manual, and tell the agent the compliant next move, not only "no".
- 2503.18666 AgentSpec, 2602.22302 behavioural contracts, 2609.18128, 2605.19604 Formal Skill, 2609.30123 HEXIS (skills compiled to state machines; fetch failed).
- Anthropic "Effective harnesses for long-running agents" (read): pass/fail list in JSON that agents may only flip; git plus progress file; agents declare victory early.
- Nick Tune blog (read): JSON state plus hooks works but each new misbehaviour needed a new rule.

## 3. How it should NOT work (seen in practice)
1. Steps stated as prose. superpowers #2282, #2372; claude-code #112404 (mandatory reviewer dropped about 7 runs after one compaction), #118875 (summary taken as the whole routine, "no changes" reported for steps never run), #119541.
2. Relying on skill text surviving compaction. claude-code #118075: re-attached only as background, about 5,000 tokens per skill; superpowers #2481: a round limit sat past the cut and one task ran 18+ fix rounds.
3. Model-run "move on" command with a confirm flag or editable state (statem, stagent, Spec Kit).
4. Done = the model says so, or a ticked box (ralph-loop; Kiro #3901, #11786: a killed subagent reported success).
5. Fail open on error (hook default; stagent, ralph-loop, skill_state). Also silent config drop (Archon #3324).
6. Gating Bash by matching strings: both bypassable and false-positive (statewright #8).
7. Blocking harder than needed: subagents inheriting the parent's gate (statewright #9), valid work rejected (paper), dead gates (agent-tasks), a question picker denied outright (AI-DLC #4154).
8. Human consent the agent can produce or guess (AI-DLC #4315; Spec Kit resume input). Consent must come from a channel the model cannot write, and a non-choice must stay "no answer".
9. Stale verdicts and evidence carried into the next round (Spec Kit #5763). Bind each verdict to round number and text hash.
10. Assuming the gate is running. Mods can be disabled or not load (#108796); a missing hook passes quietly. Show a visible "gate on, step N" line.
11. Trusting the client to keep a pending question: #58750 (question silently "Dismissed" on app quit, Cowork macOS), #96561 (late answer lost on cloud resume, fixed 2.1.286).
12. Heavy process costs more than the work (spec-driven-development write-ups; AI-DLC RFC #2795; AI-DLC #2066 memory use from one hook process per guard).

## 4. What speaks against the current idea, and what to change
- A mod only runs while the app and session are alive. "Survives restart" means: state on disk, resume on session.start, not "keeps running".
- The mod API is young and version-gated; keep the flow engine as plain functions with the mod as a thin adapter, so settings hooks or an MCP server can replace it.
- A mod cannot make the gate unbypassable against the person or a determined model with Bash (state file edits). Aim at honest slips: deny model writes to the state directory, keep state in $.store, and re-check evidence at hand-over.
- Gates stop actions; they do not create work. Each transition needs evidence only the step could produce.
- Let the mod spawn the step agents itself ($.agent.spawn, result via turn.complete) so the main chat stays small, and record the spawn's agentId as evidence. Gate by agentId: decide explicitly what subagents may do.
- Unchecked assumption to spike first: that a mod-spawned reviewer sees only what the mod gives it (see #96640 for how the Workflow tool leaks), and that a desktop restart mid-dialog can be re-asked cleanly.
- Fallback: if the Workflow script is used, it needs disk evidence for resume (ideation style) and #96640 fixed for blind review.
- Running the flow from a separate program with `claude -p`/SDK: subscription terms for that changed more than once in 2026 and sources disagree (search level only). Not relevant to a mod.

## 5. Coverage
- Well: Claude Code platform facts; failure reports in claude-code and superpowers; Claude Code plugins that gate steps.
- Thin: Archon and Spec Kit internals; LangGraph, Temporal, DBOS, Inngest, Restate, Prefect (search level or not at all); in-toto/SLSA, checklists, batch records (secondary); Pi; forums (HN only, Reddit not read); papers beyond the first two.
- Almost none or none: OpenCode, Codex CLI, Cursor, Kiro, Goose, Roo (issue titles or search only, no source); Gemini CLI, Aider, Cline, Kilo, OpenHands, Amp, Crush, Windsurf, Copilot, Factory, Qwen Code (not examined); behaviour trees (one search); clinical guideline engines and build systems (not covered); ruflo, 10x-Team (metadata only); "governed-workflow" (not identified).
- The stop rule (three empty searches in a row) was NOT reached: searching new words was still turning up major finds (AI-DLC appeared late), so there are probably more.
