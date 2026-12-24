# Report F: durable execution, state machines, and "do not skip a step" fields

Researcher F, 2026-12-24. Gap filler for the areas A-C left thin. I did not read their reports, so there may be overlap.

**How to read the evidence tags.** [SRC] = I read the source or SQL. [DOC] = official docs or primary paper, read through a fetch tool that summarises (so wording is the summariser's unless quoted). [SNIP] = search-result summary only, unverified. [MINE] = my own inference or design suggestion, not in any source.

## 1. Ideas to borrow, most useful first

### 1.1 A finished step is a stored result under (run, step name); loop rounds get their own name [SRC]
Absurd (`earendil-works/absurd`, Apache-2.0, 2.6k stars, pushed 2026-12-12; one `sql/absurd.sql` of ~96 KB on Postgres, Python/TS/Go SDKs).
- A step is done only when its return value has been written as a checkpoint. On resume the handler runs from the top and finished steps return the stored value.
- Loop rounds: `_get_checkpoint_name` in `sdks/python/src/absurd_sdk/__init__.py` numbers repeats in call order: `name`, `name#2`, `name#3`.
- Code-change rule (`docs/patterns/living-with-code-changes.md`): a completed step returns its cached value forever; if its meaning changes, rename it (`name:v2`).
- Each claim of a task gets a fresh token, checked when a checkpoint is written, so a stale worker cannot write (`docs/concepts.md`). Events are first-write-wins and immutable.
- Docs state leases can overlap, so side effects must still be idempotent.
- **Borrow:** step key = `step_id#round`, write-once; a lease token per step attempt so a late agent from before a restart cannot record a result. [MINE] Order-based numbering breaks if a branch changes which call comes first; store the round number explicitly in the state file instead.
- Not embeddable for us as is (needs Postgres), but the SQL is a compact reference for the state transitions.

### 1.2 Bind the approval to the exact thing approved; refuse if the world moved [SRC]
Terraform (BUSL, read only for the idea). `internal/backend/local/backend_local.go`: a saved plan records the state's lineage and serial; apply compares them and fails with "Saved plan is stale" if either differs. Passing the plan file is itself the approval, with no second prompt [DOC: developer.hashicorp.com/terraform/cli/commands/apply].
- **Borrow:** the human dialog returns `{question_id, artifact_sha256, state_serial, answer}`. Code accepts the answer only if hash and serial still match; otherwise ask again. A monotonic serial on the state file catches "someone else advanced the run".

### 1.3 A change after approval dismisses the approval, judged by content, not by commit [DOC]
- GitHub branch protection: optional "dismiss stale approvals" when the diff changes, and "require approval of the most recent push" by someone other than the pusher. Admins bypass by default. (docs.github.com, about protected branches)
- GitLab: compares `git patch-id` of the diff, so a rebase that leaves the diff unchanged keeps the approval; a real change removes it. Option to drop only the approvals of owners whose files changed. (docs.gitlab.com/user/project/merge_requests/approvals/settings)
- **Borrow:** hash a normalised form (e.g. trailing whitespace stripped) so trivial churn does not re-ask the human; and invalidate only the reviews whose inputs changed.

### 1.4 Staleness = the recorded input hashes (and the command) no longer match [DOC/SRC]
- Ninja: its build log keeps the command used for each output; a different command means rebuild. `restat`: if a rerun does not change its output, downstream work is cancelled ("early cutoff"). (ninja-build.org/manual.html)
- redo (Apache-2.0, Python, last push 2023-11): each target stores a stamp of each dependency; `redo/deps.py isdirty()` returns CLEAN, DIRTY or "cannot tell until these are rebuilt"; "failed last time" is always dirty. `redo-stamp` lets a rebuilt target declare itself unchanged. Outputs are written to a temp file and renamed only on exit 0 (`docs/FAQSemantics.md`).
- Bazel: action key covers inputs, command line, declared env. Anything undeclared (a compiler in /usr/bin) silently gives a false cache hit. (bazel.build/remote/caching)
- **Borrow:** per step record `inputs: {path: sha256}`, `prompt_sha256` (the step instruction, i.e. the "command line"), `model`, `outputs: {path: sha256}`. Step is current iff all match. A fix that reproduces byte-identical text does not re-run the judges. Write outputs atomically. [MINE] Declare the step's inputs fully, or the Bazel trap applies (e.g. a CLAUDE.md change the judges depend on).

### 1.5 Evidence as a layout plus one signed-ish record per step, verified by a separate check [DOC]
in-toto spec (in-toto/specification; reference code in-toto/in-toto, Python, pushed 2026-08; in-toto/witness, Go, Apache-2.0).
- Layout: `steps[] {name, threshold, pubkeys, expected_materials, expected_products, expected_command}`, `inspect[]`, `expires`.
- Link record per step: `materials{name:hash}`, `products{name:hash}`, `command`, `byproducts{stdout, stderr, return-value}`, `environment`.
- Rules: MATCH (this step's input is exactly that step's output), CREATE, MODIFY, DELETE, REQUIRE, ALLOW, DISALLOW. Implicit trailing ALLOW *, so add DISALLOW * to fail on unexplained artifacts. `expected_command` is advisory only.
- SLSA Verification Summary: `verifier.id, timeVerified, policy{uri,digest}, inputAttestations[{uri,digest}], verificationResult PASSED|FAILED` (slsa.dev/spec; the page read was retired v1.0, 1.2 is current).
- **Borrow:** MATCH is the key rule: judge.materials == draft.products, compliance.materials == judged draft. `threshold: 3` expresses the three judges. The final hand-over is a summary record listing the digests of every record it relied on and the process-definition digest. No crypto is needed for one person; the hook, not the model, must write the records.

### 1.6 Task states with explicit loop reset [SRC: paper text]
PROforma clinical guideline language (Sutton & Fox 2003, "The syntax and semantics of the PROforma guideline modeling language"). Four states only: `dormant, in_progress, completed, discarded`. `discarded` = the logic means it will not be done (an untaken branch is recorded, not absent). `completed -> in_progress` when the task itself cycles; `completed|discarded -> dormant` when its parent plan cycles. The authors cut an earlier 11-state model to these four.
- **Borrow:** those four, plus `waiting_human`. A review failure "cycles the parent": every child returns to dormant and the round counter goes up; old results are kept under the old round.

### 1.7 Record deviations as first-class events, using alignment vocabulary [SNIP]
Process-mining conformance checking compares a log with a model as a sequence of **synchronous move** (done and allowed), **log move** (done but not allowed here) and **model move** (required but not done). (arXiv 2103.10507 and others.)
- Declare constraints express rules instead of a fixed flow: `precedence(A,B)` (B only after an A), `response(A,B)` (every A eventually followed by B), `chain response`, etc. (LTLf; Declare4Py). A constraint never activated is "vacuously satisfied", which a report should show as such.
- **Borrow:** audit log entry types `done`, `out_of_turn(attempted)`, `skipped(by, reason)`. A skip is only possible through a human dialog and leaves a `model move` in the log; the final hand-over prints all of them. A few precedence rules ("no write of the plan file before 'lookup' is completed") are a cheap second net beside the flowchart, checkable at the end from the log.

### 1.8 The human stop: separate "wait" from "code before the wait" [DOC]
LangGraph interrupts: on resume the whole node re-runs from its start; side effects before `interrupt()` repeat; multiple interrupts are matched by position, so conditional or looping interrupts mis-assign answers; a broad try/except swallows the pause; after a long pause, re-read external state. (docs.langchain.com/oss/python/langgraph/interrupts)
- Temporal: Updates have validators that reject an answer before it enters history; Signals do not. Update ID is the dedupe handle. (docs.temporal.io)
- Camunda: each job has a unique key; a second completion is rejected (`NOT_FOUND`), delivery is at-least-once. (docs.camunda.io job-workers)
- **Borrow:** asking the question is its own step with nothing else in it. The answer is keyed by `question_id` (step#round), never by order; validated in code; a second answer is rejected.

### 1.9 Approval gate options worth copying [DOC]
Windmill (AGPL mostly; idea only): an approval step suspends until N approvals; "continue on disapproval/timeout" turns rejection into a typed result (`SuspendedDisapproved`, `SuspendedTimedOut`) that a branch handles; self-approval can be disabled, but the secret resume URLs bypass that restriction. Pre-approvals given early can satisfy a later stop, which is a hazard. n8n Wait node: unique resume URL per execution, optional maximum wait.
- **Borrow:** reject and timeout are ordinary branches, not crashes. The approver must not be the author: here, the model must have no way to call the resume path.

### 1.10 Electronic records rules as a field list [DOC]
21 CFR 11.10(e): secure, computer-generated, time-stamped audit trail of operator entries (changes must not obscure earlier values, from the same clause, not re-read). 11.10(f): "operational system checks to enforce permitted sequencing of steps". 11.50: a signature shows signer name, date and time, and **meaning** (review, approval, responsibility, authorship). 11.70: signatures linked to records so they cannot be copied or transferred [SNIP]. (law.cornell.edu)
- **Borrow:** every approval carries `meaning` ("approved the plan" differs from "answered a fact question"), and the log is append-only.

### 1.11 Replay engines: what they demand, and why we should not use replay [DOC]
Temporal, DBOS, Inngest, Restate, Hatchet, duroxide all replay code against a journal. Temporal fails the run with a non-determinism error if a code change reorders commands; DBOS has the same rule and offers patching or versioning; Inngest keys state by hash of step id. XState `getPersistedSnapshot()` restores state without re-running entry actions but restarts invoked actors, and warns that a changed machine may not accept an old snapshot; its alternative is replaying the event log (stately.ai/docs/persistence).
- **Borrow [MINE]:** store explicit state (current node, round, records), not a replayed program. Save the process definition's hash in the run; on mismatch stop and ask. On restart, an `in_progress` step is not assumed done: check for its output record, else start a new attempt with a new token.

### 1.12 Small things
- py_trees / behaviour trees: a "memory" sequence jumps to the running child; a reactive one re-checks guards from the first child every tick [SNIP]. Borrow reactive guards: before each step, re-verify that earlier records still match their hashes.
- Lock-out/tag-out: each worker applies a personal lock and keeps the key; group work uses a lockbox that opens only when every lock is off [SNIP, CDC]. Analogue: each judge is its own lock; the gate opens when all three records exist, and only the writer of a record can create it.

## 2. Embeddable candidates (metadata via GitHub API, 2026-12-24; code not read unless said)

| Name | Language / licence | Stars | Note |
|---|---|---|---|
| python-statemachine (fgmacedo) | Python, MIT, ~4.0 MB repo | 1.3k | full statecharts (compound, parallel, history); in-process; README read |
| transitions (pytransitions) | Python, MIT | 6.6k | flat/hierarchical FSM; last push 2025-09 |
| XState | TypeScript, MIT | 30.7k | persistence docs above; natural if the mod is JS |
| SpiffWorkflow | Python, LGPL-3.0, needs lxml | 1.9k | real BPMN with human tasks; large for our need |
| duroxide (microsoft) | Rust, MIT, SQLite provider | 254 | embeddable replay engine, preview |
| DBOS Transact py / ts | MIT | 1.8k / 1.5k | library, Postgres first, SQLite for dev [SNIP] |
| Absurd | SQL + SDKs, Apache-2.0 | 2.6k | needs Postgres |
| belaydb (rimRasen) | Rust, Apache-2.0 | 0 | one SQLite file; pre-alpha [SNIP] |
| Obelisk | Rust, AGPL-3.0 | 772 | a server with a WASM model, too much |
| redo | Python, Apache-2.0, ~1 MB | 1.9k | staleness design reference |

My view [MINE]: our need is a transition table, a JSON state file with atomic rename and a hash check. That is a few hundred lines; a library adds a dependency and little else. Hatchet (MIT, Go), Restate (server binary), Inngest, Windmill, n8n, Prefect and Temporal are all servers: examples only.

## 3. How it goes wrong

1. **Too many stops train people to override.** Drug-alert override rates of 49-96% are reported (van der Sijs 2006, secondary citations) and 46-96% in a 2020 review [SNIP]. Interruptive pop-ups were accepted less than other forms (38.67% vs 61.57%) (PMC6748819 [DOC]). Make stops rare and each one worth reading.
2. **A ticked box is not a done step.** Surgical checklist studies report a gap between ticking and doing, and "tick-box exercise" use [SNIP]. Ontario's mandated checklist showed no significant mortality drop (Urbach 2014, disputed) [SNIP]; a Dutch study found benefit only with full completion [SNIP]. Evidence must be produced by the work (hashes, agent id), never by the model saying "done".
3. **Answering from memory.** NASA CR-177549 (Degani & Wiener 1990, text read with pdftotext [SRC]): crews ran checklists from memory without drawing the card, and replies came from habit rather than the actual state. Its guidelines: responses should state the value or status, not "checked"; split long lists into chunks with an explicit completion call. Borrow: a step's result must quote a value (which decisions were found, the draft hash), not "ok".
4. **Interruptions lose the place.** Same report: crews were told to call "hold on <item>" when interrupted; most said they rarely did. A resume pointer that depends on the actor saying so will not be written. Code must record position as a side effect of each transition. Production pressure also pushes people to shortcut checklists (guideline 14).
5. **A gate that obstructs legitimate work gets defeated.** IFA (dguv.de) [DOC]: the main cause of defeated guards is a safety concept that obstructs setup, cleaning and troubleshooting; management tolerance of defeating correlates with more defeating and more accidents. Give a fast, legal, recorded way through (skip with reason; a "maintenance mode") or the model and the user will find an illegal one.
6. **External approval can cost speed without buying safety.** DORA found no lower change-failure rate from formal external approval, and recommends peer review during the work [SNIP, dora.dev]. Supports our independent reviewers; argues against extra sign-offs.
7. **Electronic batch records:** reaching a usable record took several prototype and dry-run rounds (EY) [SNIP]; "review by exception" (humans look only at deviations) is acceptable only when the underlying system is validated [SNIP]. Borrow the reporting shape: the chat shows only exceptions.
8. **Replay engines punish editing the process mid-run** (1.11), and a skill's process will be edited often.
9. **Early or whole-flow pre-approval** (Windmill) and **admin bypass on by default** (GitHub) are quiet holes: default both off.

## 4. Coverage

- Good enough: durable execution semantics (Temporal, DBOS, Inngest, LangGraph, Absurd), approval/hash binding (Terraform, GitHub, GitLab), build staleness, in-toto, checklist and alert failures.
- Thin: Restate (awakeables not read), Hatchet, Prefect (docs did not say), n8n, Windmill (docs only), XState (docs only), BPMN (Camunda job semantics only; multi-instance loops and instance migration not read), behaviour trees, Petri nets / workflow nets (only via conformance checking), EBR (vendor snippets only, no first-hand failure report), lock-out, GitHub/GitLab deployment environment approvals.
- Not reached: Arden Syntax, Asbru, GLIF; Build Systems a la Carte paper itself; YAWL / Workflow Patterns; WHO/Gawande checklist design guide; PMC1447540 (blocked by a bot check, left alone); Kubernetes-style reconcilers; CI engines beyond approvals.
- I stopped before the "three empty searches in a row" bar; this was a targeted gap fill.
