# step-flow: a throwaway test plugin

This is not the step enforcer. It is a small plugin with code, written to find out whether such a plugin can
drive steps by itself. Tried with Claude Code 2.1.354, desktop app, Linux.

## What it tests

`/stepflow start` runs three small agents (model `haiku`) with a question between the second and the third:

- does code start the next step when the last one has finished, with nothing from the main chat;
- does the person's answer from a dialog reach the next step;
- is a Bash command holding the marker `FLOWTEST-GATED` refused until the flow is finished;
- is it still refused when the check crashes (`FLOWTEST-CRASH`) or runs over its time limit (`FLOWTEST-SLOW`);
- is the place kept when the app is closed and opened again.

Commands: `/stepflow start`, `status`, `continue`, `pane` (ask in a side pane instead), `reset`.
It writes `stepflow-log.txt` in the session's working folder.

## Check it without installing

From this folder:

    claude plugin validate .
    claude plugin test .

The tests cover the gate, the restart and the question. They cannot cover one step starting the next, because
the test kit drops the agent id; that was tried live.

## Install for one folder only

In an empty folder made for the test:

    claude plugin marketplace add /path/to/Step_enforcer/prototype --scope local
    claude plugin install step-flow@step-flow-local --scope local

Then start a new session in that folder.

## Remove

In the same folder:

    claude plugin uninstall step-flow@step-flow-local --scope local
    claude plugin marketplace remove step-flow-local

Then delete the folder. It holds the log and the local settings.
