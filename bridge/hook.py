#!/usr/bin/env python3
"""Tells the dial what an agent is doing. Claude Code and Codex call it on their own, see bridge/README.md.

    hook.py claude < event.json
    hook.py set MyTool work "What it is about"      any other program, with work, ask, done, error, idle or gone

It writes one small file for every agent and never prints or blocks anything.
"""

import json
import os
import re
import sys
import time
from pathlib import Path

FOLDER = Path(os.environ.get("DIALPALS_HOME") or Path.home() / ".config/dialpals") / "agents"
MOODS = {
    "UserPromptSubmit": "work",
    "PostToolUse": "work",
    "PostToolUseFailure": "work",
    "PermissionRequest": "ask",
    "Stop": "done",
    "StopFailure": "error",
    "Interrupt": "idle",
}


def safe(name):
    return re.sub(r"[^A-Za-z0-9_-]", "-", str(name))[:80]


def leave(name, data):
    """Files are replaced in one piece, so that nobody ever reads half of one."""
    FOLDER.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = FOLDER / f"{name}.json"
    if data is None:
        path.unlink(missing_ok=True)
        return
    part = FOLDER / f".{name}.{os.getpid()}"
    part.touch(mode=0o600)
    part.write_text(json.dumps(data | {"at": time.time()}))
    os.replace(part, path)


def known(name):
    try:
        return json.loads((FOLDER / f"{name}.json").read_text())
    except (OSError, ValueError):
        return {}


def event(agent, data):
    kind, session = data.get("hook_event_name"), safe(data["session_id"])
    helper = data.get("agent_id")
    before = known(session)
    asked = before.get("mood") == "ask"  # Somebody is wanted, for the chat itself or for one of its helpers.
    ours = asked and before.get("helper") == helper
    if kind == "SessionEnd":
        for path in [f"{session}", *(p.stem for p in FOLDER.glob(f"{session}.*.json"))]:
            leave(path, None)
    elif kind in ("SubagentStart", "SubagentStop") and helper:
        title = data.get("agent_type") or "helper"
        started = kind == "SubagentStart"
        leave(f"{session}.{safe(helper)}", {"parent": session, "title": title, "since": time.time()} if started else None)
        if ours and not started:
            leave(session, before | {"mood": "work", "helper": None})
    elif kind in MOODS:
        if kind.startswith("PostToolUse"):
            began = time.time() - (data.get("duration_ms") or 0) / 1000
            if (helper or asked) and not (ours and began >= before["at"]):
                return  # This tool ran beside the open question. It says nothing about the answer.
        elif helper and kind != "PermissionRequest":
            return
        if kind == "Interrupt":
            for path in FOLDER.glob(f"{session}.*.json"):  # The helpers stop without a word of their own.
                leave(path.stem, None)
        title = helper and before.get("title") or Path(data.get("cwd") or ".").name
        said = data.get("last_assistant_message") if kind == "Stop" else None
        words = (said or "")[:4000]
        leave(session, {"agent": agent, "mood": MOODS[kind], "title": title, "words": words, "helper": helper})


def main():
    if sys.argv[1:2] == ["set"]:
        agent, mood, *title = sys.argv[2:]
        gone = mood == "gone"
        leave(safe(agent), None if gone else {"agent": agent, "mood": mood, "title": " ".join(title), "words": ""})
    else:
        event(sys.argv[1].capitalize(), json.load(sys.stdin))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # An agent must never stumble over the dial.
        print("dialpals:", error, file=sys.stderr)
