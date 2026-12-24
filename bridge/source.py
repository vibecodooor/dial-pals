"""What the dial needs to know about agents, no matter which program runs them."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Session:
    thread: str
    agent: str
    mood: str  # work, ask, done, error or idle
    title: str = ""
    helpers: int = 0
    ended: int = 0
    words: str = ""  # Its last answer, if the source knows it.


@dataclass(frozen=True)
class Helper:
    """An agent another chat has sent off to do part of the work."""

    thread: str | None
    parent: str
    title: str
    since: int
    words: str = ""  # The last thing it said.


@dataclass(frozen=True)
class Question:
    key: str
    text: str
    options: tuple[str, ...]


@dataclass(frozen=True)
class Request:
    id: str
    thread: str
    questions: tuple[Question, ...]


@dataclass(frozen=True)
class Reply:
    thread: str
    status: str  # completed or failed
    text: str


@dataclass
class View:
    """Everything a source sees at one moment."""

    sessions: list[Session] = field(default_factory=list)
    requests: dict[str, Request] = field(default_factory=dict)  # By chat. Questions the dial can answer.
    helpers: list[Helper] = field(default_factory=list)
    replies: list[Reply] = field(default_factory=list)  # Each one is handed out once.


class SourceError(Exception):
    pass


class Source:
    """The part every source shares. Whatever a source cannot do stays off the dial."""

    chats = False  # Words can be sent into an existing chat.
    opens = False  # A chat can be opened on the computer.
    assistant = None  # The chat behind the character, once there is one.
    talks = False  # The character has somebody behind him who answers.

    def look(self, now):
        raise NotImplementedError

    def send(self, thread, text):
        """Queue words for a chat. Its answer turns up in a later look."""
        raise SourceError("Not possible here")

    def ask(self, text):
        """Words for the character himself."""
        raise SourceError("Not possible here")

    def begin(self, text):
        """Words that deserve a chat of their own."""
        return self.ask(text)

    def show(self, thread):
        raise SourceError("Not possible here")

    def answer(self, request, given):
        raise SourceError("Not possible here")
