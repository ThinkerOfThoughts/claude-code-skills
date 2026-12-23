#!/usr/bin/env python3
"""Read-before-edit gate for spec/brief/ledger/handoff files.

Two modes, selected by argv[1]:

  mark   PostToolUse hook (matcher "Read|Bash"). Records that a gated file was just read,
         so a later edit of it is allowed. Never blocks; never prints to stdout.

  check  PreToolUse hook (matchers "Edit|Write|MultiEdit" and "Bash").
         First, the ledger gate: denies a change to a *-LEDGER.md (an edit tool, or a Bash
         command that plainly writes one) unless the plan-ledger skill has been invoked in
         this session since its last compaction (or at all). Reading is never denied. The sign
         is the session transcript: a Skill call of plan-ledger, or a typed /plan-ledger. A
         subagent's call is judged by its main session (its hook input carries the main
         session_id and transcript_path). Good faith is assumed: hidden or built-up names,
         scripts run from a file and unusual writers are not looked for.
         Then, for the edit tools only: denies editing a gated file that
         has not been read in THIS session since the LAST compaction (or at all), per the
         global rule "before quoting/editing a file, re-read the relevant part now."

Gated files are matched on basename only (case-sensitive glob): *-brief.md, *-spec.md,
*-LEDGER.md, *-HANDOFF.md.

State lives under ~/.claude/hooks-state/<session_id>/:
  read/<sha1(abs path)>   epoch time of the most recent read of that file, this session
  compacted               epoch time compact_reinject.py last ran, this session

Conventions: stdlib only, defensive parsing. This hook must NEVER block on its own
failure — any exception anywhere falls back to silent allow (exit 0, no output).
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import sys
import time


GATED_PATTERNS = ("*-brief.md", "*-spec.md", "*-LEDGER.md", "*-HANDOFF.md")

DENY_REASON_TEMPLATE = (
    "read-gate: {basename} is a spec/brief/ledger/handoff file and has not been read in "
    "this session since the last compaction (or at all). Read the relevant part of the "
    "file first (Read tool, or cat/sed via Bash), then retry the edit. Rule: never edit or "
    "quote a file from memory."
)

LEDGER_SUFFIX = "-LEDGER.md"
SKILL = "plan-ledger"

LEDGER_REASON = (
    "ledger-gate: {name} is a planning ledger and the plan-ledger skill has not been started in "
    "this session since the last compaction, so its recording rules are not loaded. {action}"
)
ACTION_MAIN = "Start the skill first: Skill tool, plan-ledger, then retry."
ACTION_SUBAGENT = (
    "You are a subagent and the main session decides this: do not start the skill yourself. "
    "Report back so the main session starts plan-ledger, then retries."
)

# One shell word: quoted parts and unquoted characters, run together.
_WORD = r'''(?:"[^"\n]*"|'[^'\n]*'|[^\s"'`;|&<>()])+'''
_QUOTED_RE = re.compile(r'''"(?:\\.|[^"\\])*"|'[^'\n]*[']''')
_SEGMENT_TOKEN_RE = re.compile(r'''"(?:\\.|[^"\\])*"|'[^'\n]*'|[;&|\n()]|[^;&|\n()"']+|.''')
_REDIRECT_RE = re.compile(r"(?<![-=<>])>{1,2}\|?[ \t]*(" + _WORD + ")")
_STRIP_REDIRECT_RE = re.compile(r"\d?>{1,2}&?[ \t]*(?:" + _WORD + ")?")
_HEREDOC_RE = re.compile(r'''(?<!<)<<(?!<)-?[ \t]*\\?(['"]?)(\w+)\1''')
_INTERPRETER_RE = re.compile(r"(?<![\w.-])(?:python[\d.]*|bash|sh|zsh|node|perl|ruby)(?![\w.-])")
_ASSIGN_RE = re.compile(r"(?<![\w-])(\w+)[ \t]*=(?!=)[ \t]*[^;\n&|=]*?-LEDGER\.md")
_ARGV_RE = re.compile(r"(?<![\w.])(\w+)[ \t]*=[ \t]*(?:(?:pathlib\.)?Path\()?sys\.argv\[\d+\]")
_FOR_RE = re.compile(r"\bfor[ \t]+(\w+)[ \t]+in[ \t][^;\n]*?-LEDGER\.md")


# A loose "looks like a markdown path" token matcher for scanning Bash commands: a run of
# non-whitespace/quote characters ending in ".md".
_MD_TOKEN_RE = re.compile(r"""[^\s"'`]+\.md""")


def _read_stdin_json() -> dict:
    raw = sys.stdin.read()
    if not raw:
        return {}
    data = json.loads(raw)
    return data if isinstance(data, dict) else {}


def _is_gated(path: str) -> bool:
    basename = os.path.basename(path)
    return any(fnmatch.fnmatchcase(basename, pat) for pat in GATED_PATTERNS)


def _resolve(path: str, cwd: str) -> str:
    path = os.path.expanduser(path)
    if not os.path.isabs(path):
        base = cwd or os.getcwd()
        path = os.path.join(base, path)
    return os.path.normpath(path)


def _state_dir(session_id: str) -> str:
    return os.path.expanduser(os.path.join("~/.claude/hooks-state", session_id or "unknown"))


def _marker_path(session_id: str, abs_path: str) -> str:
    digest = hashlib.sha1(abs_path.encode("utf-8", "surrogateescape")).hexdigest()
    return os.path.join(_state_dir(session_id), "read", digest)


def _write_marker(session_id: str, abs_path: str) -> None:
    marker = _marker_path(session_id, abs_path)
    os.makedirs(os.path.dirname(marker), exist_ok=True)
    with open(marker, "w", encoding="utf-8") as f:
        f.write(str(time.time()))


def _read_float(path: str) -> float | None:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return float(f.read().strip())
    except Exception:
        return None


def _extract_md_paths_from_command(command: str) -> list[str]:
    if not isinstance(command, str):
        return []
    return _MD_TOKEN_RE.findall(command)


def _drop_data_heredocs(command: str) -> str:
    """Remove heredoc bodies that are only data (not fed to an interpreter)."""
    out, tag, keep = [], None, True
    for line in command.split("\n"):
        if tag is not None:
            if line.strip() == tag:
                tag = None
            elif keep:
                out.append(line)
            continue
        out.append(line)
        m = _HEREDOC_RE.search(line)
        if m:
            tag, keep = m.group(2), bool(_INTERPRETER_RE.search(line))
    return "\n".join(out)


def _bash_written_ledger(command) -> str | None:
    """The name of a ledger this command plainly writes, else None."""
    if not isinstance(command, str) or LEDGER_SUFFIX not in command:
        return None
    text = _drop_data_heredocs(command.replace("\\\n", " "))
    names = set(_ASSIGN_RE.findall(text)) | set(_FOR_RE.findall(text))
    refs = {"$" + n for n in names} | {"${%s}" % n for n in names}

    def target(word: str) -> str | None:
        bare = word.replace('"', "").replace("'", "")
        if bare.endswith(LEDGER_SUFFIX):
            return os.path.basename(bare)
        return "a ledger (%s)" % bare if bare in refs else None

    # Redirects, ignoring a ">" that sits inside a quoted string.
    quoted = [m.span() for m in _QUOTED_RE.finditer(text)]
    for m in _REDIRECT_RE.finditer(text):
        found = target(m.group(1))
        if found and not any(a < m.start() < b for a, b in quoted):
            return found

    # sed -i, tee, cp, mv in command position.
    segments = [""]
    for token in _SEGMENT_TOKEN_RE.findall(text):
        if token in (";", "&", "|", "\n", "(", ")"):
            segments.append("")
        else:
            segments[-1] += token
    for segment in segments:
        words = re.findall(_WORD, _STRIP_REDIRECT_RE.sub(" ", segment))
        while words and (words[0] in ("do", "then", "else", "sudo", "env", "xargs", "time",
                                      "nohup", "git", "command", "{")
                         or re.match(r"\w+=", words[0])):
            words = words[1:]
        if not words:
            continue
        program, args = os.path.basename(words[0]), words[1:]
        plain = [a for a in args if not a.startswith("-")]
        if program == "sed":
            if not any(re.match(r"-[a-hj-zA-Z]*i|--in-place", a) for a in args):
                continue
        elif program in ("cp", "mv"):
            plain = plain[-1:]
        elif program != "tee":
            continue
        for word in plain:
            found = target(word)
            if found:
                return found

    # A ledger passed to a script as an argument counts under the name the script gives it.
    if any(target(w) for seg in segments if _INTERPRETER_RE.search(seg)
           for w in re.findall(_WORD, seg)):
        names |= set(_ARGV_RE.findall(text))

    # Script text that opens a ledger for writing.
    var = "|".join(sorted(names))
    lit = r'''[rfbu]{0,2}(?:"[^"\n]*-LEDGER\.md"|'[^'\n]*-LEDGER\.md')'''
    t = "(?:" + lit + (r"|\b(?:" + var + r")\b" if var else "") + ")"
    mode = r'''["'](?=[rbt]*[wax+])[rwaxbt+]+["']'''
    wrap = r"(?:[\w.]+\(\s*(?:[^()\n]*,\s*)?)?"
    wrap += r"(?:[\w.]+(?:\([^()\n]*\))?\s*/\s*)?"  # Path(d) / "name"
    for pattern in (
        r"\bopen\(\s*(?:file\s*=\s*)?" + wrap + t + r"\s*\)?\s*,\s*(?:mode\s*=\s*)?" + mode,
        t + r"\s*\)?\.(?:write_text|write_bytes)\(",
        t + r"\s*\)?\.open\(\s*(?:mode\s*=\s*)?" + mode,
        r"\b(?:os\.(?:replace|rename)|shutil\.(?:copy2?|copyfile|move))\([^,\n]*,\s*" + t + r"\s*\)",
    ):
        m = re.search(pattern, text)
        if m:
            found = re.search(r"[^\s\"'/(]*-LEDGER\.md", m.group(0))
            return found.group(0) if found else "a ledger"
    return None


def _is_invocation(record: dict) -> bool:
    message = record.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    blocks = content if isinstance(content, list) else []
    if record.get("type") == "assistant":
        return any(
            isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") == "Skill"
            and isinstance(b.get("input"), dict) and b["input"].get("skill") == SKILL
            for b in blocks
        )
    if record.get("type") == "user":
        if isinstance(content, str):
            text = content
        else:
            text = next((b.get("text") or "" for b in blocks
                         if isinstance(b, dict) and b.get("type") == "text"), "")
        return text.startswith(("<command-message>%s</command-message>" % SKILL,
                                "<command-name>/%s</command-name>" % SKILL))
    return False


def _skill_running(data: dict) -> bool:
    """True when the transcript shows plan-ledger invoked since the last compaction, and
    when there is no transcript to look at (never deny on our own failure)."""
    path = data.get("transcript_path")
    if not isinstance(path, str) or not os.path.isfile(path):
        return True
    from build_answer_gate import _epoch
    from narration_guard import read_back_lines

    session_id = data.get("session_id") or "unknown"
    compacted = _read_float(os.path.join(_state_dir(session_id), "compacted"))
    for line in read_back_lines(path, 1 << 20):
        if SKILL.encode() not in line and b"compact_boundary" not in line:
            continue
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if not isinstance(record, dict):
            continue
        # An unreadable time counts as recent.
        when = _epoch(record.get("timestamp"), float("inf"))
        if record.get("subtype") == "compact_boundary":
            if compacted is not None and when < compacted:
                return False  # everything further back is older still
        elif _is_invocation(record):
            return compacted is None or when >= compacted
    return False


def _deny_ledger(name: str, data: dict) -> dict:
    action = ACTION_SUBAGENT if data.get("agent_id") else ACTION_MAIN
    return _deny_with(LEDGER_REASON.format(name=name, action=action))


def _deny(basename: str) -> dict:
    return _deny_with(DENY_REASON_TEMPLATE.format(basename=basename))


def _deny_with(reason: str) -> dict:
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }


def mode_mark() -> int:
    data = _read_stdin_json()
    session_id = data.get("session_id") or "unknown"
    cwd = data.get("cwd") or ""
    tool_name = data.get("tool_name") or ""
    tool_input = data.get("tool_input") or {}
    if not isinstance(tool_input, dict):
        tool_input = {}

    candidate_paths: list[str] = []
    if tool_name == "Read":
        fp = tool_input.get("file_path")
        if isinstance(fp, str) and fp:
            candidate_paths.append(fp)
    elif tool_name == "Bash":
        command = tool_input.get("command")
        candidate_paths.extend(_extract_md_paths_from_command(command))

    for raw_path in candidate_paths:
        abs_path = _resolve(raw_path, cwd)
        if _is_gated(abs_path):
            _write_marker(session_id, abs_path)

    return 0


def mode_check() -> int:
    data = _read_stdin_json()
    session_id = data.get("session_id") or "unknown"
    cwd = data.get("cwd") or ""
    tool_input = data.get("tool_input") or {}
    if not isinstance(tool_input, dict):
        tool_input = {}

    if data.get("tool_name") == "Bash":
        name = _bash_written_ledger(tool_input.get("command"))
        if name and not _skill_running(data):
            print(json.dumps(_deny_ledger(name, data)))
        return 0

    file_path = tool_input.get("file_path")
    if not isinstance(file_path, str) or not file_path:
        return 0  # nothing to gate on; allow

    basename = os.path.basename(file_path)
    if not _is_gated(file_path):
        return 0  # allow silently: not a gated pattern

    # Before the new-file allowance: creating a ledger is a ledger change too.
    if basename.endswith(LEDGER_SUFFIX) and not _skill_running(data):
        print(json.dumps(_deny_ledger(basename, data)))
        return 0

    abs_path = _resolve(file_path, cwd)

    if not os.path.exists(abs_path):
        return 0  # allow: new file being created (e.g. a fresh Write)

    marker = _marker_path(session_id, abs_path)
    read_time = _read_float(marker) if os.path.exists(marker) else None

    if read_time is None:
        print(json.dumps(_deny(basename)))
        return 0

    compacted_path = os.path.join(_state_dir(session_id), "compacted")
    compacted_time = _read_float(compacted_path) if os.path.exists(compacted_path) else None

    if compacted_time is None or read_time >= compacted_time:
        return 0  # allow: read since last compaction (or no compaction recorded)

    print(json.dumps(_deny(basename)))
    return 0


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "mark":
        return mode_mark()
    elif mode == "check":
        return mode_check()
    else:
        # Unknown mode: fail open, do nothing.
        return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        # Spec: both modes must never crash the tool call — fall back to allow.
        sys.exit(0)
