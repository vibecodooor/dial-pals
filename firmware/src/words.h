#pragma once
#include <cstring>

// Everything the dial says on its own, in the language the computer asks for.
enum class Say {
  Nothing, Thinking, YourTurn, Done, Trouble, Listening, Moment, Sent, Copied, NotSent, Again, Gone, Purr, Asleep, Wait,
  NoComputer, TooShort, Cancelled, Hello, GoAhead, GotIt, NoMemory, Yawn, Eat, Snow, Song, Sneeze, Peek, Count
};
struct Words {
  const char *code;
  const char *text[int(Say::Count)];
};
constexpr Words languages[] = {
    {"en",
     {"", "Thinking", "Your turn", "Done!", "Something broke", "I'm listening", "One moment …", "On its way", "Copied",
      "Not sent", "Say that again?", "Computer is away", "Purrrr", "Z z z", "One moment", "No computer", "Too short",
      "Cancelled", "Hello!", "Just talk.", "Got it. I'm writing it down.", "No PSRAM", "Yaaawn", "Yummy", "It's snowing!", "La la la", "Achoo!", "Peekaboo!"}},
    {"de",
     {"", "Denkt nach", "Du bist dran", "Fertig!", "Da hakt was", "Ich höre zu", "Moment …", "Ist unterwegs", "Kopiert",
      "Nicht gesendet", "Nochmal, bitte", "Computer ist weg", "Prrrr", "Z z z", "Moment noch", "Kein Computer da", "Zu kurz",
      "Abgebrochen", "Hallo!", "Sprich einfach los.", "Gehört. Ich schreibe es auf.", "Kein PSRAM", "Uaaah", "Mampf", "Es schneit!", "La la la", "Hatschi!",
      "Kuckuck!"}}};
inline const Words *speech = languages;

inline const char *tell(Say what) { return speech->text[int(what)]; }
inline bool speak(const char *code) {
  for (const Words &w : languages)
    if (!strcmp(w.code, code)) {
      speech = &w;
      return true;
    }
  return false;
}
