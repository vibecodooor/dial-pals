"""Everything the computer writes on the dial, in English and German."""

ENGLISH = {
    "greeting": "Hello{name}!",
    "arrived": "Whee!",
    "morning": "Good morning!",
    "day": "Hello there!",
    "evening": "Good evening!",
    "back": "There you are!",
    "lunch": "Enjoy your meal!",
    "late": "Off to bed?",
    "christmas": "Merry Christmas!",
    "eve": "Happy New Year's Eve!",
    "new year": "Happy New Year!",
    "finished": "{n} done",
    "question": "1 question",
    "questions": "{n} questions",
    "to whom": "To whom?",
    "your answer": "Your answer",
    "answer": "Answer",
    "discard": "Discard",
    "new chat": "New chat",
    "copy": "Just copy",
    "on computer": "Look on computer",
    "open": "Open chat",
    "fine": "Fine",
    "failed": "That did not work. Please look on the computer.",
    "unreadable": "This can only be read on the computer.",
    "helper": "Little helper",
    "nameless": "No name",
    "helps": "{title}. Helps with {chat}, for {n} min.",
    "alone": "{title}. For {n} min.",
    "lately": "Latest: {words}",
}
GERMAN = {
    "greeting": "Hallo{name}!",
    "arrived": "Hui!",
    "morning": "Guten Morgen!",
    "day": "Guten Tag!",
    "evening": "Guten Abend!",
    "back": "Da bist du ja!",
    "lunch": "Mahlzeit!",
    "late": "Ab ins Bett?",
    "christmas": "Frohe Weihnachten!",
    "eve": "Guten Rutsch!",
    "new year": "Frohes Neues!",
    "finished": "{n} fertig",
    "question": "1 Frage",
    "questions": "{n} Fragen",
    "to whom": "An wen?",
    "your answer": "Deine Antwort",
    "answer": "Antworten",
    "discard": "Verwerfen",
    "new chat": "Neuer Chat",
    "copy": "Nur kopieren",
    "on computer": "Am Computer ansehen",
    "open": "Chat öffnen",
    "fine": "Alles klar",
    "failed": "Das hat nicht geklappt. Schau bitte am Computer nach.",
    "unreadable": "Das lässt sich nur am Computer lesen.",
    "helper": "Kleiner Helfer",
    "nameless": "Ohne Namen",
    "helps": "{title}. Hilft bei {chat}, seit {n} Min.",
    "alone": "{title}. Seit {n} Min.",
    "lately": "Zuletzt: {words}",
}
LANGUAGES = {"en": ENGLISH, "de": GERMAN}
chosen = ENGLISH


def choose(language):
    global chosen
    chosen = LANGUAGES[language]


def tell(key, **values):
    return chosen[key].format(**values)
