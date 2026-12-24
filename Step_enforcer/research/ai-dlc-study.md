# AWS AI-DLC (awslabs/aidlc-workflows): can we simply use it?

Studied 2026-12-24 through the GitHub API (read only, nothing installed or run). Release 2.12.0, MIT-0, about 7,300 stars, 443 open issues and PRs (GitHub's combined count).

**Answer: no, not as it is, and not well with our own stage set either.** It is a software-delivery lifecycle with a code engine that tells the MAIN model what to do next. Three things we need are not there: code starting the agents, a small chat, and declared branches. Its human gate on every stage also cannot be turned off per stage.

Everything below comes from reading files. Nothing was run.

## 1. The eight needs

| # | Need | Verdict | Where seen, and why |
|---|---|---|---|
| 1 | Code decides the next step; no silent skip | **partly** | `core/tools/aidlc-orchestrate.ts` returns one typed directive per `next`; `report` commits it. But `harness/claude/skills/aidlc/SKILL.md` makes the model run that loop. A Stop hook (`core/hooks/aidlc-continue-workflow.ts`) pushes it on. Most guards fail open, and most shipped scopes set `guard_policy: off`, which lowers the plan-approval, review-freeze, state-transition and reviewer-scope guards (`docs/harness-engineering/04-scopes.md`). |
| 2 | Branches and loops | **partly** | Review loop (`core/aidlc-common/protocols/stage-protocol-reviewer.md`, default 2 passes; "advisory" = one pass, no loop) and Request Changes at a gate. No declared branches: `on_failure` and `retry` are reserved and rejected, `when:` is parsed but never evaluated (`core/tools/aidlc-stage-schema.ts`). The one loop-back (Build and Test) is written into the protocol. |
| 3 | Stops for a human, goes on later | **yes** | Gate on every non-initialization stage (`computeGate`, orchestrate.ts about line 13384). Approval needs a `HUMAN_TURN` record from a prompt or question-box hook (`core/hooks/aidlc-record-human-turn.ts`). `park` and resume from files. |
| 4 | Survives compaction, restart, usage limit | **mostly** | State and audit files under `aidlc/`; SessionStart and PreCompact hooks (`harness/claude/settings.json`). Weak spot: after compaction the model may lose the command rules (#2454, Copilot). Resume after provider failure is still an open request (#1321). |
| 5 | Agents with judgment; blind reviewers | **partly** | The reviewer is a fresh subagent on every dispatch and is told not to get the diary or plan files. But the main model (often the author) writes its brief, and "do not pass" is prompt text. The reviewer-scope hook only stops reads of sibling work units. |
| 6 | Chat stays small | **no** | 29 of 33 stages are `mode: inline`: the main chat does the work itself (counted in the stage files). `SKILL.md` is about 50 KB and `stage-protocol.md` about 102 KB. Issue #421 (open) is about exactly this. |
| 7 | Desktop app, Linux, subscription | **probably yes, not tested** | The engine makes no model calls of its own that I found; setup keeps the harness's login (`docs/guide/01-getting-started.md`). Desktop-app bugs were reported and closed (#3271, #3347, #3260). #1548 (human-turn hook never fires in the desktop Code tab) was closed as not reproduced; the maintainers' re-test drove the VS Code way of starting Claude Code, not the desktop app. When started from a desktop icon, hooks need `~/.local/bin` on a system-level PATH. |
| 8 | Code-checkable evidence | **partly to yes** | Review receipts bound to SHA-256 fingerprints of the files; reviewed files frozen; a review with no finished reviewer is marked. Weaker than our need: nothing ties a verdict to a particular agent (#943 open), and #4599 (open) shows stray "agent finished" rows. |

**Does code start the agents?** No. The directive names the agent; the main model dispatches it with the Task tool (`stage-protocol.md`, "For subagent stages"), or does the work itself on inline stages. I found no `claude` launch in the engine (grep of orchestrate and swarm).

## 2. Can it run our process instead of its own?

**Stages are data.** One Markdown file with front matter per stage (`core/aidlc-common/stages/<phase>/<slug>.md`), compiled to `stage-graph.json`; adding one needs no TypeScript (`docs/harness-engineering/02-adding-a-stage.md`). Scopes are files too.

**A user can replace the set, on paper.** A plugin adds stages, agents and scopes; `plugin select myplugin` (leaving out `aidlc`) disables the core stages, scopes and runners (`docs/reference/18-plugin-mechanism.md`).

**Limits:**
- The five phase names are fixed (`VALID_PHASES`).
- The three initialization stages always run.
- Plugin artifacts must carry the plugin's prefix.
- Plugins only add or disable; they cannot edit or remove parts of core behaviour (#3392, open RFC).
- One reviewer per stage.

**Example of a own stage set:** none found. The only shipped plugin, `plugins/test-pro`, adds to the core lifecycle. A core-disabled run is unverified (tests exist for plugin selection; I did not read them). Issue searches for a non-software use found nothing.

**Our process mapped onto it:** ledger lookup, facts, draft, fix = ordinary stages. Compliance, adversarial, final check = stages with a reviewer, or reviewers on the draft stage (only one each, so several stages). Three independent judges = three stages in a row; there is no parallel "three verdicts, code tallies them" step (`mob` mode is collaborators, not judges). "Judge fails, go back" would be a person pressing Request Changes. Hand over to another session = nothing built in (park and resume only).

**Would switch off:** core lifecycle (plugin select), sensors, learnings, summary confirmation, plan approval, collaborators, status line; set `guard_policy: strict`.

**Cannot switch off:** an approval gate on every stage (we would get about eight to ten; a setting to settle named gates unattended is only an open RFC, #3987), the software-teammate voice and protocol text in the skill, and the initialization stages.

## 3. Why it is so large

2,515 files, 65 MB. 1,820 are TypeScript (52 MB).

| Part | Files | Size |
|---|---|---|
| tests | 1,806 | 40.5 MB (62%) |
| core: engine, hooks, stages, knowledge | 338 | 15.2 MB |
| of which `core/tools` (engine code) | 138 | 12.5 MB |
| of which `core/hooks` | 20 | 0.8 MB |
| of which stage and protocol text (`aidlc-common`) | 52 | 0.8 MB |
| docs | 113 | 4.0 MB |
| scripts (build, release, installer) | 41 | 2.0 MB |
| per-harness glue (`harness/`) | 113 | 1.6 MB |
| CI, changelog, other | rest | about 2 MB |

- **Not copies per harness:** the per-harness outputs are generated (`dist/`, ignored by git). Not generated bulk either, apart from one 1.1 MB `scripts/copy-era-files.json`.
- **It is tests plus a very large engine.** `aidlc-orchestrate.ts` alone is about 30,000 lines (about 7,000 of them comments); `aidlc-lib.ts` is 1.7 MB. The engine also carries parallel "swarm" builds, team work units, worktrees, plugins, install, update and uninstall, Windows support and seven harnesses.

**On our machine:**
- One native program, `aidlc-linux-x64`, **116 MB**, plus the runtime files (31 MB compressed). No Bun or Node needed (the hand-copy route needs Bun). Git expected.
- Writes under `~/.local` (program, plugins) and into the project: `.claude/` and `aidlc/` (316 files in the guide's example), plus `.gitattributes`, `.gitignore`, `.mcp.json`, `aidlc.settings.json`, all meant to be committed.
- `.claude/settings.json` adds hooks on every tool call, each starting the program, and allow rules including `Edit(/**)` and the engine commands, so project edits stop asking.

## 4. Harnesses

Claude Code, Kiro IDE/CLI (two generations), Codex CLI, Cursor, opencode, GitHub Copilot. **Pi is not among them** (no `harness/pi`, no mention in the harness guide index, no issue found asking for it).

## 5. What goes wrong in the parts we need

| Issue | State | What |
|---|---|---|
| [#4315](https://github.com/awslabs/aidlc-workflows/issues/4315) approvals | open | A reply that picked no option was recorded as "Accept failure", a choice reserved for the person. The hook proves someone typed, not what they chose. |
| [#4181](https://github.com/awslabs/aidlc-workflows/issues/4181) skipped steps | open | A forward jump whose preview said it affected nothing marked Code Generation skipped and disabled every verified, approved checkpoint. |
| [#4599](https://github.com/awslabs/aidlc-workflows/issues/4599) evidence | open | Claude Code's own summarizer calls count as finished agents, so a verdict can be recorded before the background reviewer finishes. |
| [#2454](https://github.com/awslabs/aidlc-workflows/issues/2454) compaction | open (partly fixed) | Copilot: 99 compactions in about 28 hours; the model lost the command rules and repeated disallowed review passes while state read "valid". |
| [#2066](https://github.com/awslabs/aidlc-workflows/issues/2066) memory | closed 2026-10-07 | Codex: five engine processes at once per shell call, 0.56 to 1.3 GB per call. Claude Code still starts the program on every tool call (memory use there unmeasured). |

Also: [#943](https://github.com/awslabs/aidlc-workflows/issues/943) open (a self-written review looked like a real one; mostly fixed on Claude Code per the comments), [#934](https://github.com/awslabs/aidlc-workflows/issues/934) open (an approval turned into a rejection), [#249](https://github.com/awslabs/aidlc-workflows/issues/249) open but old, May 2026 (resume skipped a gate).

## 6. Verdict: take only ideas (plus possibly one file)

- **Use as is:** no. Wrong process.
- **Own stage set:** possible on paper, poor fit: main chat does the work, a gate on every stage, no verdict-driven branch, no parallel judges, and nobody shown to have done it.
- **Take parts:** almost everything is tied to `aidlc-lib.ts` (1.7 MB) and the state and audit formats. `aidlc-record-human-turn.ts` (1,194 lines) imports 14 engine modules; reviewer-scope, state guard and Stop hook all import the library. The exception is `core/hooks/review-freeze-command.ts` (2,436 lines, imports only Node built-ins): it works out which files a shell command would write. Worth a look if we freeze files against Bash. Whether it behaves well alone is untested.
- **Ideas to copy:** approval needs a "person typed something" record newer than the question (and, after #4315, also record which choice from a channel the model cannot write); review receipt tied to file hashes, with writes refused afterwards; mark a verdict that has no finished reviewer; the list of cases where the Stop hook must allow stopping; a fresh reviewer on every dispatch.

### The strongest case for the other side
It is MIT-0, very actively maintained, heavily tested, already runs on our harness, and has met failures we have not met yet (their issue list is what our own tool would have to survive). Stages really are plain Markdown, and core can be switched off, so a plugin with our ten stages might cost a few days of writing Markdown against weeks of building and debugging our own enforcement. If we could live with the work happening in the main chat, an approval at every step and a person deciding "go back", it would deliver needs 3, 4 and 8 today. A cheap test would settle it: a two-stage plugin with core disabled, in a throwaway folder. I have not run it.

## Coverage
Read: README, the Claude skill file (first 24 KB), adding-a-stage, scopes (first 13 KB), plugin docs and reviewer protocol in parts, Claude hook settings, stage schema, hook headers, stage front matter, the issues above (bodies cut at about 1,300 characters). Not read: the engine's body beyond searches, the state guard logic, tests, the specification PDF, other harness adapters. Run: nothing.
