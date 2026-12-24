#pragma once
// Optional USB request/response transport. One complete line per poll, with
// bounded work per pass so an incomplete or oversized message cannot stall UI.
#ifdef ARDUINO
#include <Arduino.h>
#endif

namespace dial {
struct LineReader {
  char data[96]{};
  unsigned used = 0;
  bool discard = false;

  bool push(char ch) {
    if (ch == '\n') {
      const bool valid = used && !discard;
      data[used] = 0;
      discard = false;
      used = 0;
      return valid;
    }
    if (ch < ' ' || ch > '~' || used >= sizeof(data) - 1) discard = true;
    if (!discard) data[used++] = ch;
    return false;
  }
};

template<typename Model> void pollLink(Model &model) {
#ifdef ARDUINO
  static LineReader line;
  for (int budget = 96; budget && Serial.available(); --budget) {
    if (!line.push(static_cast<char>(Serial.read()))) continue;
    char response[96];
    if (model.exchange(line.data, response, sizeof(response))) Serial.println(response);
    break;
  }
#else
  (void)model;
#endif
}
} // namespace dial
