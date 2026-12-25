"""What the dial knows about T3 Code, and the few things it may do there.

Reading goes through the local database, opened read-only. Messages go through the `t3` command.
Answers to questions use the same local WebSocket as T3's own apps, with a two minute session that
is revoked right after use. Permission requests are never answered from here.
"""

import base64
import json
import os
import re
import shlex
import shutil
import socket
import sqlite3
import struct
import subprocess
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import quote, urlsplit

from config import store
from source import Helper, Question, Reply, Request, Session, Source, SourceError, View

DATA = Path.home() / ".t3/userdata"
CLI = shutil.which("t3") or str(Path.home() / ".local/bin/t3")
PROVIDERS = {
    "claudeAgent": "Claude",
    "codex": "Codex",
    "antigravity": "Gemini",
    "grok": "Grok",
    "cursor": "Cursor",
    "opencode": "OpenCode",
}
NEW_CHAT = "Start a new chat in the right project for this: "
ACTIVE = ("running", "queued", "preparing", "starting", "waiting")


# ---- Reading ----


def connect():
    uri = (DATA / "statev2.sqlite").as_uri() + "?mode=ro"
    return sqlite3.connect(uri, uri=True, timeout=0.25)


def build_succeeded(db, run, now):
    commands = db.execute(
        """
        SELECT json_extract(payload_json, '$.input') FROM (
            SELECT type, status, updated_at, payload_json
            FROM orchestration_v2_projection_turn_items
            WHERE run_id = ? ORDER BY ordinal DESC LIMIT 8
        )
        WHERE type = 'command_execution' AND status = 'completed'
          AND unixepoch(updated_at) >= ? AND json_extract(payload_json, '$.exitCode') = 0
    """,
        (run, int(now) - 4),
    )
    for (command,) in commands:
        if not command:
            continue
        try:
            args = shlex.split(command)
            if len(args) == 3 and args[1] == "-lc":
                command = args[2]
                args = shlex.split(command)
        except ValueError:
            continue
        if not args or re.search(r"[;&|\n]", command):
            continue
        args[0] = Path(args[0]).name
        if re.match(
            r"^(?:(?:swift|cargo|go) build|(?:npm|pnpm|bun|yarn) (?:run )?build|cmake --build|xcodebuild|python3 dial.py build)(?: |$)",
            " ".join(args),
        ):
            return True
    return False


def sessions(db, now):
    """Chats that run or ended in the last four hours. Helpers of other chats are only counted."""
    rows = db.execute(
        """
        SELECT t.thread_id, t.title, r.run_id, r.provider, r.status, unixepoch(r.completed_at),
               EXISTS(SELECT 1 FROM orchestration_v2_projection_runtime_requests q
                      WHERE q.thread_id = t.thread_id AND q.status = 'pending') AS ask,
               (SELECT count(*) FROM orchestration_v2_projection_subagents s
                 WHERE s.run_id = r.run_id AND s.status IN ('running', 'pending', 'queued'))
          FROM orchestration_v2_projection_threads t
          JOIN orchestration_v2_projection_runs r ON r.thread_id = t.thread_id
           AND r.ordinal = (SELECT max(ordinal) FROM orchestration_v2_projection_runs
                            WHERE thread_id = t.thread_id)
         WHERE t.deleted_at IS NULL AND t.archived_at IS NULL
           AND json_extract(t.payload_json, '$.lineage.relationshipToParent') IS NOT 'subagent'
           AND json_extract(t.payload_json, '$.lineage.sideChat') IS NOT 1
           AND json_extract(t.payload_json, '$.lineage.workflowStep') IS NOT 1
           AND json_type(t.payload_json, '$.delegatedFrom') IS NOT 'object'
           AND (r.completed_at IS NULL OR unixepoch(r.completed_at) >= ?)
         ORDER BY ask DESC, r.completed_at IS NULL DESC, r.requested_at DESC LIMIT 24
    """,
        (int(now) - 14400,),
    )
    result = []
    for thread, title, run, provider, status, ended, ask, helpers in rows:
        if ask or status == "waiting":
            mood = "ask"
        elif status in ACTIVE:
            mood = "done" if build_succeeded(db, run, now) else "work"
        elif ended and now - ended < 15 and status in ("completed", "failed"):
            mood = "done" if status == "completed" else "error"
        else:
            mood = "idle"
        agent = PROVIDERS.get(provider, "Agent")
        result.append(Session(thread, agent, mood, title or "", helpers, ended or 0))
    return result


def helpers(db, threads):
    """Everyone at work for these chats, the longest first."""
    result = []
    for thread in threads:
        rows = db.execute(
            """
            SELECT s.child_thread_id, coalesce(json_extract(s.payload_json, '$.title'), ''),
                   unixepoch(s.started_at),
                   (SELECT json_extract(m.payload_json, '$.text')
                      FROM orchestration_v2_projection_messages m
                     WHERE m.thread_id = s.child_thread_id AND m.role = 'assistant' AND m.streaming = 0
                     ORDER BY m.created_at DESC, m.message_id DESC LIMIT 1)
              FROM orchestration_v2_projection_subagents s
             WHERE s.status IN ('running', 'pending', 'queued')
               AND s.run_id = (SELECT run_id FROM orchestration_v2_projection_runs
                                WHERE thread_id = ? ORDER BY ordinal DESC LIMIT 1)
        """,
            (thread,),
        )
        result += [Helper(child, thread, title, at or 0, words or "") for child, title, at, words in rows]
    return sorted(result, key=lambda h: (h.since, h.thread or ""))


def pending(db, threads):
    """Open questions the dial can answer: every part has fixed options and takes one of them."""
    result = {}
    for thread in threads:
        rows = db.execute(
            """
            SELECT q.runtime_request_id, json_extract(i.payload_json, '$.questions')
              FROM orchestration_v2_projection_runtime_requests q
              JOIN orchestration_v2_projection_turn_items i
                ON i.thread_id = q.thread_id AND i.type = 'user_input_request'
               AND json_extract(i.payload_json, '$.requestId') = q.runtime_request_id
             WHERE q.thread_id = ? AND q.status = 'pending' AND q.kind = 'user_input'
             ORDER BY q.created_at LIMIT 1
        """,
            (thread,),
        )
        for request, raw in rows:
            questions = json.loads(raw or "[]")
            if questions and all(
                q.get("options") and not q.get("multiSelect") and not q.get("isSecret")
                for q in questions
            ):
                result[thread] = Request(
                    request,
                    thread,
                    tuple(
                        Question(
                            q["id"],
                            q["question"],
                            tuple(o["label"] for o in q["options"]),
                        )
                        for q in questions
                    ),
                )
    return result


def reply(db, run):
    """The last words of a finished run, or None while it is still going."""
    row = db.execute(
        "SELECT thread_id, status FROM orchestration_v2_projection_runs WHERE run_id = ?",
        (run,),
    ).fetchone()
    if not row:
        raise LookupError(run)
    if row[1] in ACTIVE:
        return None
    text = db.execute(
        """
        SELECT json_extract(payload_json, '$.text') FROM orchestration_v2_projection_messages
         WHERE run_id = ? AND role = 'assistant' AND streaming = 0
         ORDER BY created_at DESC, message_id DESC LIMIT 1
    """,
        (run,),
    ).fetchone()
    return Reply(row[0], row[1], (text and text[0]) or "")


def available(db, thread):
    return bool(
        db.execute(
            """SELECT 1 FROM orchestration_v2_projection_threads
                WHERE thread_id = ? AND deleted_at IS NULL AND archived_at IS NULL""",
            (thread,),
        ).fetchone()
    )


# ---- Acting ----


def cli(*args, text=None, timeout=25):
    try:
        done = subprocess.run(
            [CLI, *args], input=text, text=True, check=False, capture_output=True, timeout=timeout
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise SourceError(type(exc).__name__) from None
    if done.returncode:
        raise SourceError(f"t3 {args[0]} {args[1]} exit {done.returncode}")
    try:
        return json.loads(done.stdout)
    except ValueError:
        raise SourceError("Unexpected t3 output") from None


def send(thread, text):
    """Queue a message as the chat's next turn. Returns the run to wait for."""
    return cli("thread", "send", "--json", thread, "-", text=text).get("runId")


def start(project, text, *options):
    made = cli("thread", "start", "--json", *options, str(project), "-", text=text)
    return made["threadId"], made.get("runId")


def show(thread):
    env = (DATA / "environment-id").read_text().strip()
    url = f"t3code://threads/{quote(env, safe='')}/{quote(thread, safe='')}"
    subprocess.run(
        ["/usr/bin/open", "-b", "com.t3tools.t3code", url], timeout=4, check=True
    )


def answer(request, answers):
    command = {
        "type": "runtime-request.respond",
        "commandId": f"dialpals:{uuid.uuid4()}",
        "threadId": request.thread,
        "requestId": request.id,
        "answers": answers,
    }
    issued = cli(
        *("auth", "session", "issue", "--scope", "orchestration:operate"),
        *("--ttl", "2m", "--label", "Dial Pals", "--json"),
    )
    try:
        rpc(issued["token"], "orchestration.dispatchCommand", command)
    finally:
        subprocess.run(
            [CLI, "auth", "session", "revoke", issued["sessionId"]],
            capture_output=True,
            timeout=25,
            check=False,
        )


def rpc(token, method, payload):
    """One request over T3's WebSocket, on this Mac only."""
    origin = json.loads((DATA / "server-runtime.json").read_text())["origin"]
    host = urlsplit(origin)
    if host.hostname not in ("127.0.0.1", "localhost", "::1"):
        raise SourceError("T3 is not local")
    deadline = time.monotonic() + 15
    try:
        with (
            socket.create_connection((host.hostname, host.port), timeout=8) as link,
            link.makefile("rb") as stream,
        ):
            key = base64.b64encode(os.urandom(16)).decode()
            link.sendall(
                (
                    "GET /ws?orchestrationProtocol=2 HTTP/1.1\r\n"
                    f"Host: {host.netloc}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                    f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n"
                    f"Authorization: Bearer {token}\r\n\r\n"
                ).encode()
            )
            if b" 101 " not in stream.readline():
                raise SourceError("T3 refused the connection")
            while stream.readline().strip():
                pass
            request = {"_tag": "Request", "id": "1", "tag": method, "payload": payload}
            link.sendall(frame(json.dumps(request | {"headers": []}).encode()))
            while time.monotonic() < deadline:
                for message in unframe(stream):
                    if message.get("_tag") == "Exit":
                        if message["exit"]["_tag"] != "Success":
                            raise SourceError("T3 declined the answer")
                        return message["exit"].get("value")
    except (OSError, ValueError, KeyError, struct.error) as exc:
        raise SourceError(type(exc).__name__) from None
    raise SourceError("T3 did not reply")


def frame(data):
    mask = os.urandom(4)
    size = (
        bytes([0x80 | len(data)])
        if len(data) < 126
        else bytes([0xFE]) + struct.pack(">H", len(data))
    )
    body = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
    return b"\x81" + size + mask + body


def unframe(stream):
    first, size = stream.read(2)
    size &= 127
    if size > 125:
        size = struct.unpack(*((">H", stream.read(2)) if size == 126 else (">Q", stream.read(8))))[0]
    data = stream.read(size)
    if first & 15 == 8:
        raise SourceError("T3 closed the connection")
    if first & 15 != 1:
        return []
    message = json.loads(data)
    return message if isinstance(message, list) else [message]


# ---- For the bridge ----


class T3(Source):
    chats = opens = talks = True

    def __init__(self, settings, folder, name="Dial Pal"):
        self.home, self.path, self.name = settings.home, folder / "assistant", name
        wanted = {"title": name, "provider": "claudeAgent"} | settings.t3
        self.options = [part for key, value in wanted.items() for part in (f"--{key}", str(value))]
        self.brief = (Path(__file__).parent / f"brief-{settings.language}.md").read_text()
        self.brief = self.brief.replace("{name}", name).replace("{owner}", settings.name or "your owner")
        self.waiting = set()  # Runs started from the dial whose answer comes back to it.
        self.lock = threading.Lock()
        self.missing = set()
        try:
            self.assistant = self.path.read_text().strip() or None
        except (OSError, UnicodeError):
            self.assistant = None

    def look(self, now):
        db = connect()
        try:
            found = sessions(db, now)
            view = View(found, pending(db, [s.thread for s in found if s.mood == "ask"]))
            view.helpers = helpers(db, [s.thread for s in found if s.helpers])
            with self.lock:
                runs = self.waiting.copy()
            missing = set()
            for run in runs:
                try:
                    said = reply(db, run)
                except LookupError:
                    if run not in self.missing:  # A new run may not have reached the database yet.
                        missing.add(run)
                        continue
                else:
                    if said is None:
                        continue
                    view.replies.append(said)
                with self.lock:
                    self.waiting.discard(run)
            self.missing = missing
        finally:
            db.close()
        return view

    def watch(self, run):
        if run:
            with self.lock:
                self.waiting.add(run)

    def send(self, thread, text):
        self.watch(send(thread, text))
        return thread

    def ask(self, text):
        if self.assistant:
            db = connect()
            try:
                known = available(db, self.assistant)
            finally:
                db.close()
            if known:
                return self.send(self.assistant, text)
        self.assistant, run = start(self.home, self.brief + text, *self.options)
        store(self.path, self.assistant + "\n")
        self.watch(run)
        return self.assistant

    def begin(self, text):
        return self.ask(NEW_CHAT + text)

    def show(self, thread):
        show(thread)

    def answer(self, request, given):
        answer(request, given)
