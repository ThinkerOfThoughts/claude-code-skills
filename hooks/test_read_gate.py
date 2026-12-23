#!/usr/bin/env python3
"""Tests for read_gate.py (the ledger gate and the read-before-edit gate). The hook runs as a
subprocess with HOME pointed at a scratch directory; transcripts are synthetic.
Run: python3 -m unittest test_read_gate   (from this folder)"""
import datetime
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
HOOK = os.path.join(HERE, "read_gate.py")
sys.path.insert(0, HERE)

L = "x-LEDGER.md"
NOW = 1_800_000_000


def stamp(t):
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def skill_call(t, skill="plan-ledger"):
    return {"type": "assistant", "timestamp": stamp(t), "message": {"content": [
        {"type": "tool_use", "name": "Skill", "input": {"skill": skill}}]}}


def user(t, content):
    return {"type": "user", "timestamp": stamp(t), "message": {"content": content}}


def boundary(t):
    return {"type": "system", "subtype": "compact_boundary", "timestamp": stamp(t)}


TYPED = "<command-message>plan-ledger</command-message>\n<command-name>/plan-ledger</command-name>"

WRITES = [
    "python3 -c \"open(Path(d) / 'x-LEDGER.md','a').write('s')\"",
    "echo a > x-LEDGER.md",
    "echo a >> ~/p/x-LEDGER.md",
    'echo a >>"$HOME"/x-LEDGER.md',
    "cat >> 'my plans/x-LEDGER.md' <<'EOF'\ntext\nEOF",
    "sed -i 's|a;b|c|' x-LEDGER.md",
    "cd p; sed -i.bak -e s/a/b/ x-LEDGER.md notes.md",
    "printf a | tee -a x-LEDGER.md",
    "cp draft.md x-LEDGER.md 2>/dev/null",
    "mv /tmp/n p/x-LEDGER.md && echo ok",
    "L=p/x-LEDGER.md; echo a >> \"$L\"",
    "for f in a-LEDGER.md; do sed -i s/a/b/ \"$f\"; done",
    "python3 - <<'EOF'\nopen('x-LEDGER.md','a').write('s')\nEOF",
    "python3 - <<'EOF'\np='x-LEDGER.md'\ns=open(p).read()\nopen(p,'w').write(s)\nEOF",
    "python3 -c \"from pathlib import Path; Path('x-LEDGER.md').write_text('a')\"",
    "python3 - <<'EOF'\np=Path('x-LEDGER.md')\np.write_text('a')\nEOF",
    "python3 - <<'EOF'\nopen(os.path.join(d,'x-LEDGER.md'), mode='w')\nEOF",
    "python3 - <<'EOF'\np='x-LEDGER.md'\nos.replace(tmp, p)\nEOF",
    "f=p/x-LEDGER.md; python3 -I - \"$f\" <<'EOF'\np=sys.argv[1]; s=open(p).read()\nopen(p,'w').write(s)\nEOF",
    "python3 - x-LEDGER.md <<'EOF'\np=Path(sys.argv[1])\np.write_text('a')\nEOF",
]

NOT_WRITES = [
    "cat x-LEDGER.md",
    "grep -n '>' x-LEDGER.md",
    'grep ">> x-LEDGER.md" notes.md',
    "sed -n '1,5p' x-LEDGER.md",
    "head x-LEDGER.md > /tmp/out",
    "grep cp x-LEDGER.md",
    "cp x-LEDGER.md backup.md",
    "mv x-LEDGER.md.bak other.md",
    "echo a > x-LEDGER.md.bak",
    "git commit -m 'move notes > x-LEDGER.md'",
    "cat > brief.md <<'EOF'\nrun: echo a >> x-LEDGER.md\nit's fine\nEOF",
    "git commit -F - <<EOF\necho >> x-LEDGER.md\nEOF",
    "python3 -c \"print(open('x-LEDGER.md').read())\"",
    "python3 - <<'EOF'\np='x-LEDGER.md'\ns=open(p).read()\nopen('out.md','w').write(s)\nEOF",
    "echo a > notes.md",
    "python3 - x-LEDGER.md <<'EOF'\np=sys.argv[1]\nprint(open(p).read())\nEOF",
]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = os.path.realpath(self.tmp.name)
        self.transcript = os.path.join(self.home, "s1.jsonl")
        self.write_transcript([user(NOW, "hello")])

    def tearDown(self):
        self.tmp.cleanup()

    def write_transcript(self, records):
        with open(self.transcript, "w") as f:
            f.write("".join(json.dumps(r) + "\n" for r in records))

    def compacted(self, value):
        d = os.path.join(self.home, ".claude", "hooks-state", "s1")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "compacted"), "w") as f:
            f.write(str(value))

    def hook(self, tool, tool_input, mode="check", raw=None, **extra):
        data = {"session_id": "s1", "transcript_path": self.transcript, "cwd": self.home,
                "tool_name": tool, "tool_input": tool_input, **extra}
        p = subprocess.run([sys.executable, HOOK, mode], input=raw if raw is not None else json.dumps(data),
                           capture_output=True, text=True, env={**os.environ, "HOME": self.home}, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        if not p.stdout:
            return None
        return json.loads(p.stdout)["hookSpecificOutput"]["permissionDecisionReason"]

    def bash(self, command="echo a >> x-LEDGER.md", **extra):
        return self.hook("Bash", {"command": command}, **extra)

    def assertDenied(self, reason):
        self.assertIsNotNone(reason)
        self.assertIn("ledger-gate", reason)


class TestWhatCounts(Base):
    def test_edit_tools_denied_existing_and_new(self):
        path = os.path.join(self.home, L)
        for exists in (False, True):
            if exists:
                open(path, "w").close()
            for tool in ("Edit", "Write", "MultiEdit"):
                reason = self.hook(tool, {"file_path": path})
                self.assertDenied(reason)
                self.assertIn("Skill tool, plan-ledger", reason)

    def test_bash_writes_denied(self):
        for command in WRITES:
            with self.subTest(command=command):
                self.assertDenied(self.bash(command))

    def test_reads_and_other_writes_allowed(self):
        for command in NOT_WRITES:
            with self.subTest(command=command):
                self.assertIsNone(self.bash(command))

    def test_subagent_is_told_to_report_back(self):
        reason = self.bash(agent_id="a1")
        self.assertIn("Report back", reason)
        self.assertNotIn("Start the skill first", reason)


class TestInvocation(Base):
    def test_skill_call_since_compaction(self):
        self.compacted(NOW)
        self.write_transcript([boundary(NOW - 5), skill_call(NOW + 5), user(NOW + 9, "more")])
        self.assertIsNone(self.bash())

    def test_skill_call_with_no_compaction(self):
        self.write_transcript([skill_call(NOW)])
        self.assertIsNone(self.bash())

    def test_typed_command(self):
        self.compacted(NOW)
        for content in (TYPED, [{"type": "text", "text": TYPED}],
                        "<command-name>/plan-ledger</command-name>"):
            self.write_transcript([user(NOW + 5, content)])
            self.assertIsNone(self.bash())

    def test_only_before_compaction(self):
        self.compacted(NOW)
        for records in ([skill_call(NOW - 9)], [skill_call(NOW - 9), boundary(NOW - 5), user(NOW + 1, "x")]):
            self.write_transcript(records)
            self.assertDenied(self.bash())

    def test_quotations_and_other_skills_do_not_count(self):
        quoted = skill_call(NOW)
        quoted["type"] = "api-request-blob"
        del quoted["timestamp"]
        self.write_transcript([user(NOW, "I typed " + TYPED), skill_call(NOW, "dragonfly"), quoted])
        self.assertDenied(self.bash())


class TestOwnFailure(Base):
    def test_bad_stdin(self):
        self.assertIsNone(self.hook("Bash", {}, raw="not json"))

    def test_missing_or_unreadable_transcript(self):
        self.assertIsNone(self.bash(transcript_path=os.path.join(self.home, "none.jsonl")))
        os.chmod(self.transcript, 0)
        self.assertIsNone(self.bash())

    def test_garbage_marker(self):
        self.compacted("junk")
        self.write_transcript([skill_call(NOW)])
        self.assertIsNone(self.bash())
        self.write_transcript([user(NOW, "no skill")])
        self.assertDenied(self.bash())  # the hook ran, it did not just crash and allow

    def test_command_without_a_ledger_opens_no_file(self):
        import builtins
        import io
        from unittest import mock

        import read_gate
        data = json.dumps({"tool_name": "Bash", "transcript_path": self.transcript,
                           "tool_input": {"command": "echo a > notes.md"}})
        with mock.patch.object(sys, "stdin", io.StringIO(data)), \
                mock.patch.object(builtins, "open", side_effect=AssertionError("opened")) as opened:
            self.assertEqual(read_gate.mode_check(), 0)
        opened.assert_not_called()


class TestReadGateStillWorks(Base):
    def test_ledger_needs_skill_and_read(self):
        path = os.path.join(self.home, L)
        open(path, "w").close()
        self.write_transcript([skill_call(NOW)])
        self.assertIn("read-gate", self.hook("Edit", {"file_path": path}))
        self.hook("Read", {"file_path": path}, mode="mark")
        self.assertIsNone(self.hook("Edit", {"file_path": path}))

    def test_other_gated_file_needs_no_skill(self):
        path = os.path.join(self.home, "a-spec.md")
        open(path, "w").close()
        self.assertIn("read-gate", self.hook("Edit", {"file_path": path}))


if __name__ == "__main__":
    unittest.main()
