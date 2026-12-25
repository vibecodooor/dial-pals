"""Pages for the dial. The Mac decides what they say. The dial sets the text and turns the leaves."""

import re
from dataclasses import dataclass, field

LONGEST = 1900  # Letters. The dial keeps 2400 bytes for each text.
LABEL = 24  # The dial can shorten a wide label again.
QUIET_ACTS = ("close", "keep", "show")  # Choices that do not send anything.


@dataclass(frozen=True)
class Choice:
    label: str
    act: str
    target: object = None

    @property
    def long(self):
        return len(self.label) > 10  # Even ten of the widest letters fit the 190 pixel button.


@dataclass
class Card:
    kind: str
    title: str
    body: str
    choices: list[Choice]
    until: float
    index: int = 0
    text: str = ""
    request: object = None
    part: int = 0
    given: dict = field(default_factory=dict)
    pages: list = field(default_factory=list)  # Title and text for every choice, if they differ.
    reply: object = None  # The answer this page shows, if it came from a chat.

    @property
    def choice(self):
        return self.choices[self.index]

    def turn(self, clicks):
        self.index = (self.index + clicks) % len(self.choices)

    def face(self):
        """Title, text and highlighted choice as the dial shows them."""
        title, body = self.pages[self.index] if self.pages else (self.title, self.body)
        return clip(title, 28), trim(body), self.label()

    def label(self):
        """Two choices that start alike are cut in the middle, so that they look different."""
        full, short = spoken(self.choice.label), clip(self.choice.label, LABEL)
        twins = [c for c in self.choices if clip(c.label, LABEL) == short and spoken(c.label) != full]
        return f"{full[:LABEL // 2 - 1].rstrip()}…{full[-LABEL // 2:].lstrip()}" if twins else short

    def manner(self):
        """Read or choose, the number of choices, and whether this one sends something."""
        kind = "r" if self.kind == "reply" else "c"
        return f"{kind} {min(len(self.choices), 99)} {int(self.choice.act not in QUIET_ACTS)}"


LETTERS = re.compile("[^ -~\u00a1-\u00ac\u00ae-\u017f\u0218-\u021b\u2013\u2014\u2018-\u201e\u2022\u2026\u20ac]")


def spoken(text):
    """Keep one line of letters that the dial's font can draw."""
    text = text.replace("\u2192", "-").replace("\u2011", "-")
    return re.sub(r"\s+", " ", LETTERS.sub(" ", text)).strip()


def clip(text, limit):
    text = spoken(text)
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def plain(markdown):
    text = re.sub(r"```.*?(?:```|\Z)", " ", markdown, flags=re.DOTALL)
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"^\s*(?:#{1,6}|>|[-*+]|\|)\s*", "", text, flags=re.MULTILINE)
    return spoken(re.sub(r"[*`|]+|__", "", text))


def trim(text):
    """Keep what fits into the memory of the dial. The rest is in the chat."""
    text = clip(text, LONGEST)
    while len(text.encode()) > 2300:
        text = clip(text, len(text) - 100)
    return text
