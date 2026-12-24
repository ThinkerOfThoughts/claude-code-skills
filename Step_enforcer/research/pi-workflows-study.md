# pi-workflows: source study (2026-12-24)

Repo https://github.com/osolmaz/pi-workflows, MIT, read at commit `2cb8ab3` (v0.17.7) through the GitHub API. Parts of files, not all of them. Nothing downloaded to disk, installed or run.
"Read" = seen in source. "Docs" = the project's own documents. "Inference" = my conclusion, untested.
Claude Code side: the `plugin-authoring` types and reference of build 2.1.354. Pi side: `earendil-works/pi`, `packages/coding-agent/docs/extensions.md`.

## 1. Database and server

**SQLite** (`src/state/database.ts`): the only durable store. Definitions, runs, events, step attempts, outputs, claims, pending agent requests, human decisions, outgoing chat messages, recorded session transcripts, viewer deltas, resource managers, channel cursors (`docs/SQLITE_STATE.md`, "Storage boundary"). One file, `~/.pi/agent/workflows/state.sqlite`, WAL, `synchronous=FULL`, dir 0700, file 0600. It is **embedded**: the `better-sqlite3` native module runs inside whichever Node process opens it. No separate database program. No migrations: an incompatible file must be moved aside and recreated.

**Server** (`src/server/server.ts`, 216 kB; `server-entry.ts`): a separate Node process that is the only opener of the database. It:
- runs each active run in a child "runner" process (`workflow-runner-entry.ts`), with claims, heartbeats and generation numbers to shut out stale writers;
- delivers step prompts to the Pi session and takes submissions back;
- accepts human answers and applies timeout defaults;
- schedules resumes and reminders, supervises resource managers and the Telegram adapter;
- builds live views for the widget and the `piw` viewer.

- **Port:** none in `server.ts`. `net.createServer` on a local socket file, chmod 0600. Remote `piw` uses a loopback WebSocket relay over SSH (docs).
- **Starts by itself:** yes. `WorkflowClient.ensureAvailable()` (`client/client.ts`) spawns it `detached` and `unref`'d when the socket does not answer. The Pi extension calls it when a session connects. No systemd service.
- **Keeps running:** yes, after Pi closes. Docs say an idle server "may exit"; I found no idle exit in `server.ts` or `server-entry.ts`. The `this.stop()` calls I found are for a lost claim, socket/ownership failure and the `server.stop` command.

**Essential to the engine?**
- Server: **no** for the engine, **yes** for the shipped Pi product. `new WorkflowEngine({executor})` runs in-process (tests do: `test/engine.test.ts`). But the extension contains no engine run; it is only a client. Human answers, resume after an answer, message delivery and reminders all live in the server.
- SQLite: **the default, but replaceable.** `WorkflowEngineOptions.store` takes a `WorkflowExecutionStore` (`store.ts`) of 11 methods plus `databasePath`: initializeRun, prepareRunResume, readRunState, commitTransition, publishUpdate, findSettingsScope, ensureSettingsScope, getSettingsScopeAtChange, readCheckpoint, reserveEffect, settleEffect. But `engine.ts` also imports runtime helpers from `store.ts` and `human-decision.ts`, which pull in SQLite.

**Cutting both.** Runtime import closure of `engine.ts`: 25 files, 16,392 lines. About 8,500 are SQLite-bound (`store.ts` 5,191, `workflow-messages.ts` 866, `schema.ts` 805, `mutation.ts` 438, `database.ts` 389, `viewer.ts` 356, etc.). What is left: graph, definition and shape checks, composition, the engine loop, human-decision request building, settings, JSON helpers, shell actions. To write: a new store (including the meaning of each `commitTransition` kind), the helpers moved out of `store.ts`/`human-decision.ts`, and the server's jobs you still want (accept an answer, resume, deliver a prompt). Lost: viewer, Telegram, headless resource managers, claim fencing across processes. **Moderate to hard**: days of work, not a config switch (inference).

## 2. Step definitions

TypeScript code (not data), loaded with `jiti`. An example of my own:

```ts
defineWorkflow({
  name: "plan", startAt: "draft", maxSteps: 20,
  nodes: {
    draft:  agent({ prompt: ({input, outputs}) => "...", expectedOutput: "{text}", allowedTools: ["read"], timeoutMs: 600000 }),
    judge:  decision({ choices: ["pass","fail"], question: () => "..." }),
    ask:    humanDecision({ audience: "operator", choices, request: ({outputs}) => ({title, subject, presentation}) }),
    done:   compute({ run: ({outputs}) => outputs.draft }),
  },
  edges: [
    { from: "draft", to: "judge" },
    { from: "judge", switch: { on: "$.choice", cases: { pass: "ask", fail: "draft" } } },
    humanDecisionEdge({ from: "ask", choices, cases: { yes: "done", redo: "draft" } }),
  ],
});
```

- **Node types** (`types.ts`): `agent` (submitted, or visible assistant text), `compute`, `notify`, `action` (function or shell), `checkpoint`. `decision()` builds an agent node; `humanDecision()` builds a checkpoint node.
- **Branches** (`graph.ts`): one outgoing edge per node; `to`, or `switch` on a scalar path into the output or `$result.outcome`. No matching case throws. Unreachable nodes are rejected at load.
- **Loops:** an edge back. Capped by `maxSteps` (default 100) and per-invocation limits for included workflows; `controlLoop()` is a helper (`control-loop.ts`).
- **Retries:** no per-node retry count seen. A rejected output goes back to the model; failure routes via `$result.outcome`. Recovery limits: 2 submission reminders, 2 relaunches (`server/recovery.ts`).
- **Human answer:** the run parks; the server posts a message listing the choices (no model turn); the person types `/workflow answer ID {...}`, or uses `piw` or Telegram. `onTimeout` can answer with no person.

**Why the model cannot answer** (read):
1. The `workflow` tool runs commands with authority `"model"`, and that path sends `checkpoint.answer` (`extension/index.ts`, case "answer").
2. Server `answerCheckpoint` rejects when the pending request's kind is `decision`.
3. `decision.answer` is sent only from the other authority, i.e. the typed `/workflow` command (or a verified channel). The server, not the caller, stamps the source (`channel: "pi"`).

**Limit (inference):** this is separation between tools, not authentication. `decision.answer` requires only a client connected on the socket that declares a session and reports a branch (`requireSessionCommand`). A model with a shell runs as the same user and could write such a client or edit the database. The docs themselves say runner isolation is not a sandbox against same-user code. Ordinary `checkpoint` nodes the model can answer.

## 3. Separate agents and blind review

- **Normal agent steps run in the person's own session.** `InteractiveExecutor` (`workflow-runner-entry.ts`) records a request and parks; the extension injects the prompt with `pi.sendMessage`; the model submits with the `workflow` tool.
- **Headless runs** use `RpcStepExecutor` (`server/rpc-executor.ts`): `pi --mode rpc --no-session --no-extensions`. **One child serves all steps of a run**, so steps share context with each other. I saw headless chosen for resource-manager launches (`server.ts` ~3780), not as a per-step option.
- **Separate reviewers exist** but are not a node type: `runPiAgentGroup` (`builtins/pi-agent-group.ts`), called from an `action` node in e.g. `sanity-check.workflow.ts`. Each agent gets an in-memory session, no extensions, skills, prompt templates, themes or context files, and only `read`/`grep`/`find`/`ls`.
- **How blind:** they get only the prompt code builds, no author conversation. Not fully blind: that prompt holds collected evidence including pull-request text, and read tools can open anything the author left in the repo. A later verifier sees the reviewers' results.

## 4. Pause and restart

- Saved: run start; each agent prompt before it is sent (`agent_prompt_sent`); each node finish with output, before following the edge. Each is a transaction.
- Resume (`engine.ts resumeRun`): refuses if the source or definition digest differs. The digest is over a snapshot of the graph and node metadata; file sources are also hashed (`loader.ts`). `prepareRunResume` marks open attempts `interrupted`.
- A step that was running: `compute`/`action` rerun with a new attempt. A pending agent request or checkpoint keeps its attempt id and is redelivered or adopted, not duplicated.
- Side effects: every `action` declares `effect`. An interrupted `manual` effect becomes `ambiguous` and is not redone; an `idempotent` one retries (`recoverApplyingEffects`). The built-in reviewer step is marked manual.
- App closed: interactive agent steps wait; closed or waiting time does not count against timeouts (docs). The detached server keeps running compute/headless work. After a server death, old leases are expired and runners marked orphaned (`recoverPreviousServer`).
- Compaction: `extension/index.ts` has no compaction handler. State is outside the context; how a half-done step looks to the model after compaction is untested.

## 5. Host interface

The engine asks its host for (`WorkflowEngineOptions`, `types.ts`):
- `executor.runAgentStep(request{contract, prompt, accept, publishUpdate?}, signal)` -> submission; flags `assistantMessageMode`, `enforcesToolAllowlist`, `preservesActiveTimeBudget`. The host may throw `RunParkedError` and re-enter later: **no long-lived loop is needed**.
- `store` (the 11 methods above).
- `notificationSink.notify`; optional `onEvent`, `onRunStarted`.
- Implicit: Node (`node:crypto`, `node:util`, `node:child_process`), `setTimeout`.
- Human answers are **not** in this interface; the engine only parks. The host records the answer and resumes.

### Claude Code mod as host

| Job | Mod API | Gap |
|---|---|---|
| Start agent | `$.agent.spawn({prompt, description, subagentType, model, name, cwd, parentAgentId})`; `$.agent.register` defines types with prompt, tools, model | No tools or system prompt per spawn; define agent types |
| Get its end | `turn.complete` with `agentId`, `answer`, `reason` answer/aborted/refusal/error | No structured result: register a submit tool or parse text. A limit stop must be told apart from success |
| Stop an agent | `$.turn.abort({turnId})` | No `agent.stop` seen; whether abort works on a subagent turn is unchecked |
| Ask the person | `$.ui.ask(question, options)` | 2-4 options plus free text. Rejects when dismissed or headless. It passes through the hook chain, so a plugin above could answer |
| Refuse tool calls | `on('tool.call')` returns `{deny}`, `e.agentId` tells whose | A failing guard is skipped unless it has `.catch` that denies |
| State | `$.state` (session), `$.store` (JSON, 4 MiB total, `ifVersion` compare-and-set), `$.fs.write` with `ifVersion` | No database |
| Timers | `$.clock` | No `setTimeout` |
| Survive reload | a lost hooks worker: repeats of `$.agent.spawn` from the same hook are not made twice, interrupted agents restart | Timers and module variables are lost |

**Could this engine run inside a mod? Not as it stands** (read in types: "no DOM, no Node"; no `require`, no `import()`). It cannot load `better-sqlite3`, `jiti`, `node:child_process` or `node:crypto`; `crypto.subtle` is async where the engine hashes synchronously. Needed: replace store, hashing, timers and shell actions, and import workflow definitions as files of the mod (no runtime loading). The alternative, an outside Node process started via `$.process`, keeps the code but brings back the server-like part.
**Engine-side gaps:** no per-step fresh agent; no evidence record of which agent ran on which text hash (attempt ids and definition digest only, as far as I read); no way for the host to declare reviewer blindness.

### Pi's extension API for the same jobs
- Spawn: no built-in subagent call. Use `createAgentSession` (SDK) or spawn `pi --mode json -p --no-session --tools ...` (`examples/extensions/subagent`); the end is the awaited promise or process exit.
- Prompt the main session: `pi.sendMessage({..}, {triggerTurn, deliverAs})`, `pi.sendUserMessage`.
- Ask: `ctx.ui.select/confirm/input/editor` (check `ctx.hasUI`).
- Refuse tools: `pi.on("tool_call")` returns `{block: true, reason}`; `pi.setActiveTools()`.
- State: `pi.appendEntry` (in the session file), or ordinary files, since extensions are full Node.
- Lifecycle: `session_start`, `agent_settled`, `agent_before_settle` (can force one continuation), `session_before_compact`/`session_compact`, `session_shutdown`.
- Commands and tools: `registerCommand`, `registerTool`.

## 6. Two ways

Line counts are rough estimates, tests not included.

**(a) Their engine plus a Claude Code host.** Carried: about 6,500-8,000 lines. New: store 600-1,200, shims for hash/util/timers 100-200, host 500-900: **1,200-2,300 new**. Main risk: we own a fork of a young, mostly one-author codebase, cut along a line it was not designed for, carrying features we do not use (composition, live settings, effects, channel presentation). It still lacks our two core needs, separate agents per step and text-bound evidence.

**(b) Our own small engine plus two adapters.** Core 600-900 (definition + load checks, pure "state + event -> next action", JSON state with versions and attempt ids, evidence hashes); Claude Code adapter 400-700; Pi adapter 300-600: **1,300-2,200 total**. The core must import nothing from Node and take hashing and storage from the adapter. Main risk: we rediscover their crash and stale-result bugs (their issues on stranded and hung steps, and ~6 recovery plan documents, show how much there is), and two adapters drift.

**Choice: (b).** New code is about the same size either way, and (b) carries no 7,000 inherited lines. Borrow: the node/edge shape with exhaustive cases; load-time graph checks; park-and-re-enter instead of a waiting loop; attempt id + definition digest; `manual`/`idempotent` effect marking; model-answerable and human-only requests as different kinds with different entry points. Leave out: timeout answers, steps in the main chat. If the target were Pi only, using pi-workflows as it is would be the better start.

## 7. Health

- Created 2026-07-18; last commit and release 2026-10-08 (v0.17.7), about 11 weeks before this study. Very busy until then. Still 0.x, state format unstable.
- 377 stars, 22 forks. 2 contributors: 662 commits and 2.
- Open: 7 issues, 1 pull request; 2 closed issues, 103 pull requests in all. Open issues include a headless step hanging forever (#105), a run stranded in `running` (#64), a custom-workflow load failure (#110), no headless on Windows (#103).
- Tests: large vitest suite (about 1.8 MB of test TypeScript against 2.2 MB of source), e2e and live tests; CI jobs on HEAD mostly succeeded (one `publish` run failed, another succeeded). Not run by me.
- Dependencies: `better-sqlite3` (native), `jiti`, `tsx`, `@earendil-works/pi-server` (its use not traced); peers `pi-ai`, `pi-coding-agent`, `pi-tui`; optional Rust viewer.

## Not checked
`store.ts`, `server.ts`, `engine.ts`, `human-decision.ts` were read in parts only. Telegram adapter, resource managers, Rust viewer, composition internals not read. No behaviour tested.
