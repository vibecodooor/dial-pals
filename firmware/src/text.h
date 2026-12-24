#pragma once
#include <cstdint>
#include <cstdio>
#include <cstring>

// Text from the computer. A line announces the slot and the number of bytes, then the raw UTF-8 follows.
// Nothing changes on the screen until every byte has arrived.
struct Texts {
  static constexpr int longest = 2400, slots = 8;
  static constexpr const char *names = "ntbcswvg"; // Name, title, body, choice, say, words, voice, greeting.
  static constexpr size_t bytes = slots * (longest + 1);
  char (*text)[longest + 1] = nullptr;
  char incoming[longest];
  int slot = -1, want = 0, got = 0;
  uint32_t since = 0;

  bool receiving() const { return slot >= 0; }
  // "n 12" announces twelve bytes for the name.
  bool announce(const char *line, uint32_t now) {
    char name, extra;
    int bytes;
    if (sscanf(line, "%c %4d %c", &name, &bytes, &extra) != 2 || bytes < 0 || bytes > longest)
      return false;
    const char *found = name ? strchr(names, name) : nullptr;
    if (!found)
      return false;
    slot = int(found - names);
    want = bytes;
    got = 0;
    since = now;
    return true;
  }
  void push(char c) {
    if (got < want)
      incoming[got++] = uint8_t(c) < 32 ? ' ' : c;
  }
  // True once, when the announced text is complete.
  bool finish() {
    if (slot < 0 || got < want)
      return false;
    memcpy(text[slot], incoming, want);
    text[slot][want] = 0;
    slot = -1;
    return true;
  }
  void expire(uint32_t now) {
    if (slot >= 0 && now - since > 1000)
      slot = -1;
  }
  void clear(char name) { text[strchr(names, name) - names][0] = 0; }
  const char *get(char name) const { return text[strchr(names, name) - names]; }
};
