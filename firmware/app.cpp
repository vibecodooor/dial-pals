#include "board.h"
#include "src/cast.h"
#include "src/damage.h"
#include "src/face.h"
#include "src/gesture.h"
#include "src/link.h"
#include "src/mic.h"
#include "src/page.h"
#include "src/text.h"
#ifdef ARDUINO
#include <Preferences.h>
#include <Wire.h>
#include <esp_partition.h>
#endif
#include <cstdio>
#include <cstring>

// One character can be built into the program. dial.py --cast sets the file.
#ifdef BUILT_IN_CAST
__asm__(".section .rodata.cast,\"a\"\n.balign 16\n.global builtInCast\nbuiltInCast:\n.incbin \"built-in.cast\"\n.balign 4\n.text\n");
extern "C" const uint8_t builtInCast[];
#endif

namespace app {
#ifdef BUILT_IN_CAST
const uint8_t *built = builtInCast;
#else
const uint8_t *built = nullptr; // The preview and the tests put one here.
#endif
struct Status {
  const char *code;
  Mood mood;
  Say label;
  const Act *act = nullptr; // Played once when the state begins.
};
constexpr Status states[] = {
    {"home", Mood::Home, Say::Nothing},
    {"work", Mood::Working, Say::Thinking},
    {"idle", Mood::Sleep, Say::Nothing},
    {"ask", Mood::Need, Say::YourTurn},
    {"done", Mood::Happy, Say::Done},
    {"error", Mood::Failed, Say::Trouble},
    {"listen", Mood::Voice, Say::Listening},
    {"busy", Mood::Busy, Say::Moment},
    {"sent", Mood::Home, Say::Sent, &act::nod},
    {"copied", Mood::Home, Say::Copied, &act::nod},
    {"fail", Mood::Failed, Say::NotSent},
    {"quiet", Mood::Home, Say::Again, &act::puzzled},
    {"away", Mood::Home, Say::Gone}};
struct Moment {
  const char *code;
  const Act *act;
};
constexpr Moment moments[] = {
    {"arrive", &act::homecoming}, {"nod", &act::nod}, {"yawn", &act::yawn}, {"hop", &act::hop}};
Face face{};
Gesture gesture;
Texts texts;
Page page{face};
const Status *status = states;
char agent[36] = "";
uint32_t frames = 0;
uint32_t lastHost = 0, activity = 0, now = 0;
bool online = false;
int turns = 0, touched = 0; // The computer collects these. A touch is 1 for yes, 2 for away, 3 for the voice.
bool listening = false;     // Tap once to talk, tap again to stop.
uint32_t spokenAt = 0;      // When his voice started on the computer.
Motion motion;
Damage damage;
int light = 0;
Mood mood = Mood::Home; // This and the next two are what the last picture shows.
Pose pose;
Dock dock;
uint32_t interval = 32, drawn = 0; // Milliseconds between two pictures, and when the last one began.

const void *casts[8]; // Every character on board.
int castCount = 0, castNow = 0;

const char *notice = nullptr;
uint32_t noticeAt = 0, noticeFor = 0, turnedAt = 0;
bool browsing = false;

void say(const char *text, uint32_t length) {
  notice = text;
  noticeAt = now;
  noticeFor = length;
  activity = now;
}
void react(Say what) {
  say(tell(what), 1800);
  dial::buzz();
}
const char *castId(int which) { return static_cast<const Cast::Header *>(casts[which])->id; }
// Somebody else moves in.
void invite(int next) {
  if (next == castNow && cast.head)
    return;
  castNow = next;
  cast.open(casts[next]);
  if (!strchr(agent, '/')) // Without a chat to show, it is the name above the head.
    snprintf(agent, sizeof(agent), "%s", cast.head->name);
  face.unpacked = -1;
  motion.enter(now);
}
// He may call for attention only outside the quiet hours.
void call() {
  if (!(motion.day.flags & Day::Quiet) && !(motion.day.known && motion.day.phase(now) == Phase::Night))
    dial::buzz();
}

bool update(const char *msg) {
  char code[12], provider[16], extra;
  int index, count;
  if (sscanf(msg, "A1 %11s %3d %3d %15[A-Za-z0-9] %c", code, &index, &count, provider, &extra) !=
          4 ||
      index < 0 || index > count || count < 0 || (!index && count))
    return false;
  for (const auto &s : states) {
    if (strcmp(s.code, code))
      continue;
    if (online && status != &s && s.mood == Mood::Need)
      call();
    if (status != &s || !online) {
      if (online || !motion.day.known || (s.mood != Mood::Sleep && s.mood != Mood::Home))
        activity = now;
      notice = nullptr;
      if (s.act)
        motion.perform(*s.act, now);
    }
    status = &s;
    if (count)
      snprintf(agent, sizeof(agent), "%s  %d/%d", provider, index, count);
    else
      snprintf(agent, sizeof(agent), "%s", cast.head->name);
    online = true;
    lastHost = now;
    return true;
  }
  return false;
}

void hush() { page.speaking = false; }
void leave() {
  hush();
  page.hide();
  gesture.enter(Layer::Scene);
}
// How wide his mouth is open, from 0 to 9. The computer sent one digit for every 40 ms of sound.
int mouth() {
  if (!page.speaking)
    return -1;
  const char *beats = texts.get('v');
  const size_t at = (now - spokenAt) / 40, length = strlen(beats);
  if (at >= length) {
    hush();
    return -1;
  }
  if (page.follow && page.layout.count > 1) { // The leaf turns with his voice.
    const int spot = at * strlen(page.shown) / length;
    if (page.leaf + 1 < page.layout.count && spot >= page.layout.start[page.leaf + 1])
      page.flip(1, now);
  }
  return std::clamp(beats[at] - '0', 0, 9);
}

// Everything the computer may ask for besides the state. Fills in the reply.
bool command(const char *msg, char *reply, size_t size) {
  int id, count, strong;
  char code[12], extra;
  if (!strncmp(msg, "A1 DAY ", 7)) {
    if (!motion.day.read(msg + 7, now))
      return false;
    snprintf(reply, size, "A1 DAY");
  } else if (!strcmp(msg, "A1 CLOCK")) {
    const char *state = mood == Mood::Sleep ? "asleep" : motion.performing(Motion::waking()) ? "waking" : "awake";
    snprintf(reply, size, "A1 CLOCK %d %s %d", motion.day.clock(now), state, light);
    return true;
  } else if (char kind; sscanf(msg, "A1 SHOW %4d %c %2d %1d %c", &id, &kind, &count, &strong, &extra) == 4 &&
             id > 0 && (kind == 'r' || kind == 'c')) {
    if (listening) { // The computer did not know yet. It brings the page again later.
      snprintf(reply, size, "A1 SHOWN 0");
      return true;
    }
    page.count = count;
    page.strong = strong;
    if (page.show(id, kind == 'r' ? Page::Kind::Read : Page::Kind::Choose, texts, now)) {
      gesture.enter(Layer::Page);
      turns = touched = 0;
      hush();
      call();
    }
    activity = now;
    snprintf(reply, size, "A1 SHOWN %d", id);
  } else if (!strcmp(msg, "A1 HIDE")) {
    if (!listening) { // Otherwise the page is gone already.
      leave();
      turns = touched = 0; // A second tap on the same page is not a tap beside him.
    }
    snprintf(reply, size, "A1 HIDDEN");
  } else if (sscanf(msg, "A1 LANG %11s %c", code, &extra) == 1) {
    if (!speak(code))
      return false;
    snprintf(reply, size, "A1 LANG");
  } else if (sscanf(msg, "A1 CAST %11s %c", code, &extra) == 1) {
    int next = 0;
    while (next < castCount && strcmp(castId(next), code))
      ++next;
    if (next == castCount)
      return false;
    invite(next);
    snprintf(reply, size, "A1 CAST");
  } else if (sscanf(msg, "A1 VOICE %1d %c", &id, &extra) == 1 && id >= 0 && id <= 2) {
    page.aloud = id > 0; // 1: he will read the next page too. 2: he starts now.
    hush();
    if (id == 2) {
      page.speaking = true;
      spokenAt = now;
    }
    snprintf(reply, size, "A1 VOICE");
  } else if (sscanf(msg, "A1 SAY %11s %c", code, &extra) == 1) {
    for (const auto &m : moments)
      if (!strcmp(m.code, code)) {
        say(texts.get('s'), 3600);
        if (motion.play != Motion::Play::Pet)
          motion.perform(*m.act, now);
        snprintf(reply, size, "A1 SAID");
        return true;
      }
    return false;
  } else {
    return false;
  }
  lastHost = now;
  return true;
}

void silence(bool keep);
Mic mic;
#ifdef ARDUINO
uint32_t submitted = 0;
uint32_t drawUs = 0, flushUs = 0, worstUs = 0;
// A touch or turn sent over the cable, so that tests can use the real screen.
struct Poke {
  int x = 0, y = 0, clicks = 0;
  uint32_t until = 0;
} poke;
bool internalArt = false;
void usb() {
  static dial::LineReader line;
  texts.expire(now);
  for (int i = 0; i < Texts::longest + 96; ++i) {
    if (texts.receiving()) {
      if (texts.finish()) {
        Serial.printf("A1 TXT %d\n", texts.want);
        Serial.flush();
        lastHost = now;
        break;
      }
      if (!Serial.available())
        break;
      texts.push(Serial.read());
      continue;
    }
    if (!Serial.available())
      break;
    if (!line.push(Serial.read()))
      continue;
    char reply[24];
    if (!strncmp(line.data, "A1 TXT ", 7) && texts.announce(line.data + 7, now))
      continue;
    if (!strcmp(line.data, "A1 PING")) {
      Serial.printf("A1 PALS 1 %s\n", static_cast<const Cast::Header *>(casts[castNow])->name);
    } else if (!strcmp(line.data, "A1 STATS")) {
      Serial.printf("A1 STATS %u %u %u %u\n", now, frames, submitted, ESP.getFreeHeap());
    } else if (!strcmp(line.data, "A1 COST")) {
      Serial.printf("A1 COST %u %d %d %u %u %u %u\n", getCpuFrequencyMhz(), int(internalArt),
                    int(dial::cores.helper != nullptr), face.paintMicros, drawUs, flushUs, worstUs);
      worstUs = 0;
    } else if (!strncmp(line.data, "A1 POKE ", 8)) {
      int x, y, clicks;
      if (sscanf(line.data + 8, "%3d %3d %3d", &x, &y, &clicks) == 3)
        poke = {x, y, clicks, now + 90};
      Serial.println("A1 POKE");
    } else if (!strcmp(line.data, "A1 INFO")) {
      auto probe = [](uint8_t addr) {
        Wire.beginTransmission(addr);
        return Wire.endTransmission() == 0;
      };
      Serial.printf("A1 INFO %u %u %d %d %u EAR PAGE SHOWN\n", now, frames, probe(0x15), probe(0x5a),
                    ESP.getFreeHeap());
    } else if (!strncmp(line.data, "A1 EAR ", 7)) {
      int saved;
      char extra;
      if (sscanf(line.data + 7, "%2d %c", &saved, &extra) == 1 && saved >= -4 && saved <= 4)
        Serial.printf("A1 EAR %d\n", motion.syncEar(saved));
    } else if (!strcmp(line.data, "A1 ENOUGH")) {
      silence(true); // The computer noticed that nothing more was said.
      Serial.println("A1 ENOUGH");
    } else if (!strcmp(line.data, "A1 CLEAR") && !mic.active) {
      mic.stop(false);
      Serial.println("A1 CLEARED");
    } else if (!strncmp(line.data, "A1 READ ", 8) && online) {
      unsigned offset;
      if (sscanf(line.data + 8, "%7u", &offset) == 1 && offset < mic.used) {
        size_t size = std::min(mic.used - offset, size_t(4096));
        Serial.printf("A1 PCM %u\n", unsigned(size));
        Serial.write(mic.audio + offset, size);
        lastHost = now;
      }
    } else if (command(line.data, reply, sizeof(reply))) {
      Serial.println(reply);
    } else if (update(line.data)) {
      Serial.printf("A1 OK %d %d %u %s %d\n", turns, touched, unsigned(mic.used & ~size_t(1)),
                    mic.active ? "listen" : status->code, page.seen());
      turns = touched = 0;
    }
    // At a CDC ring wrap the last fragment can otherwise wait for the next command.
    Serial.flush();
    break;
  }
}
#endif

void render() {
  Day &day = motion.day;
  day.advance(now);
  static bool wasNight = false;
  static uint32_t morning = 0;
  const bool night = day.known && day.phase(now) == Phase::Night;
  if (wasNight && !night)
    morning = now; // Time asleep last night does not count towards the first nap.
  wasNight = night;
  constexpr uint32_t aDay = 86400000;
  if (now - activity > aDay) // Or the counter would come round after 49 days, as if somebody had just been here.
    activity = now - aDay;

  // At night the work of the agents does not keep him up when nobody is there. By day he shows it and waves.
  const bool resting = night && !day.here && !page.open && now - activity > 60000;
  const Status &shown = resting ? states[0] : *status;
  const bool idle = !online || shown.mood == Mood::Sleep || (day.known && shown.mood == Mood::Home);
  const uint32_t alone = std::min(now - activity, now - morning);
  const uint32_t asleep = idle && !page.open ? day.slept(alone, now, online) : 0;
  mood = asleep ? Mood::Sleep : shown.mood == Mood::Sleep ? Mood::Home : shown.mood;
  const char *text = tell(asleep ? Say::Asleep : motion.line != Say::Nothing ? motion.line : shown.label);
  if (mood != Mood::Need && mood != Mood::Failed && mood != Mood::Busy &&
      motion.play == Motion::Play::Pet && motion.stage() > 0)
    text = tell(Say::Purr);
  if (notice && now - noticeAt >= noticeFor)
    notice = nullptr;
  if (notice)
    text = notice;
  if (listening)
    mood = Mood::Voice;
  ++frames;
  int volume = 0;
#ifdef ARDUINO
  volume = mic.level;
  const uint32_t start = micros();
#endif
  const int voice = mouth();
  pose = motion.tick(now, mood, volume, voice);
  const uint32_t accent = shown.mood == Mood::Need ? Face::gold : Face::mint;
  if (listening && *texts.get('w'))
    page.write(texts.get('w'), now, true);
  struct Window {
    int left, top, right, bottom;
  };
  static Window windows[16];
  int changed = 0;
  bool whole = false; // Then no part has to be sent on its own.
  auto mark = [&](int left, int top, int right, int bottom) {
    whole = whole || changed == 16 || (!left && !top && right == Face::W - 1 && bottom == Face::W - 1);
    if (whole)
      windows[0] = {0, 0, Face::W - 1, Face::W - 1}, changed = 1;
    else
      windows[changed++] = {left, top, right, bottom};
  };
  const bool was = page.visible(), named = browsing && *texts.get('n');
  if (was) {
    // While the computer works on the words, the wave keeps moving on its own.
    const int swell = listening ? volume : 3 + std::lround(2.4f * std::sin(swing(now, .009f)));
    page.draw(now, pose, page.kind == Page::Kind::Listen ? swell : std::max(0, voice), accent, mark);
  }
  const char *line = named ? texts.get('n') : text;
  if (!page.visible()) {
    if (was)
      face.fresh();
    if (strcmp(dock.caption, line)) {
      snprintf(dock.caption, sizeof(dock.caption), "%s", line);
      const int wide = Ink::measure(inter16, dock.caption, strlen(dock.caption));
      dock.half = wide ? std::min(wide / 2 + 15, 128) : 0;
    }
    snprintf(dock.title, sizeof(dock.title), "%s", agent);
    dock.talk = online && status->mood != Mood::Busy;
    face.draw(now, mood, 0, pose, dock, motion.day);
#ifdef ARDUINO
    page.glass.update();
#endif
    damage.update(mark, face, was);
  }
  browsing = browsing && now - turnedAt < 4000;
  const Habit &habit = motion.day.habit(now);
  const bool dim = asleep > 12000;
  if (const int wanted = dim ? habit.dim : habit.bright; wanted != light) // It fades slowly and wakes quickly.
    dial::setBrightness(light = light ? light + std::clamp(wanted - light, -1, 4) : wanted);
  interval = dim ? 100 : page.moving ? 14 : 16;
#ifdef ARDUINO
  drawUs = micros() - start;
#endif
  for (int i = 0; i < changed; ++i)
    dial::push(face.pixels, windows[i].left, windows[i].top, windows[i].right, windows[i].bottom);
#ifdef ARDUINO
  submitted += changed > 0;
  flushUs = micros() - start - drawUs;
  worstUs = std::max(worstUs, drawUs + flushUs);
#endif
}

// Tap once and he listens. The words appear on the glass while they are spoken.
void listen() {
  bool ok = online && status->mood != Mood::Busy;
#ifdef ARDUINO
  ok = ok && mic.start();
#endif
  dial::buzz();
  if (!ok) {
    say(tell(online ? Say::Wait : Say::NoComputer), 1800);
    motion.perform(act::puzzled, now);
    return;
  }
  hush();
  texts.clear('w');
  listening = true;
  activity = now;
  page.listen(tell(Say::Listening), now);
  gesture.enter(Layer::Listening);
}
// The recording ends. With "keep" the computer fetches the rest and answers with a page or with HIDE.
void silence(bool keep) {
  if (!listening && keep)
    return;
  if (listening)
    activity = now;
  listening = false;
#ifdef ARDUINO
  if (keep && mic.used < 8000) {
    keep = false;
    leave();
    react(Say::TooShort);
    motion.perform(act::puzzled, now);
  }
#endif
  mic.stop(keep);
  if (keep) {
    dial::buzz();
    page.wait(now);
    gesture.enter(Layer::Page);
  }
}

// Characters come with the program, or they live in the large data area of the flash, one after another.
void findCasts() {
  auto add = [](const uint8_t *at) {
    if (castCount < 8 && Cast::valid(at))
      casts[castCount++] = at;
  };
  if (built)
    add(built);
#ifdef ARDUINO
  const esp_partition_t *area = esp_partition_find_first(ESP_PARTITION_TYPE_DATA, ESP_PARTITION_SUBTYPE_DATA_FAT, nullptr);
  static esp_partition_mmap_handle_t handle;
  const void *map = nullptr;
  uint32_t size = 0;
  char magic[4] = "";
  // The first four bytes tell how much there is, so that nothing else is ever touched.
  if (!area || esp_partition_read(area, 0, magic, 4) != ESP_OK || memcmp(magic, "PALS", 4) ||
      esp_partition_read(area, 4, &size, 4) != ESP_OK || size > area->size ||
      esp_partition_mmap(area, 0, size, ESP_PARTITION_MMAP_DATA, &map, &handle) != ESP_OK)
    return;
  Cast::each(static_cast<const uint8_t *>(map), size, add);
  Preferences kept;
  if (castCount > 1 && kept.begin("dialpals", true)) {
    const String wanted = kept.getString("cast", "");
    for (int i = 0; i < castCount; ++i)
      castNow = wanted == castId(i) ? i : castNow;
    kept.end();
  }
#endif
}
void remember() {
#ifdef ARDUINO
  Preferences kept;
  if (kept.begin("dialpals", false)) {
    kept.putString("cast", castId(castNow));
    kept.end();
  }
#endif
}

#ifdef ARDUINO
// Without a character there is nothing to show. At least the computer learns why.
void lament() {
  while (Serial.available())
    if (Serial.read() == '\n')
      Serial.println("A1 EMPTY");
}
#endif
bool ready() {
  for (const auto &pane : page.glass.panes)
    if (!pane.sheet || !pane.still)
      return false;
  return face.pixels && face.hidden && face.backdrop && face.coming && face.stage && face.art && page.glass.soft && page.title.mask &&
         page.choice.mask && page.body.mask && face.name.mask && face.words.mask && texts.text;
}

// The memory for all pictures. The drawing he moves in right now belongs into the fast one.
template <class T> T *room(size_t count, bool fast = false) {
#ifdef ARDUINO
  void *found = fast ? heap_caps_malloc(count * sizeof(T), MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT) : nullptr;
  internalArt |= found != nullptr;
  return static_cast<T *>(found ? found : ps_calloc(count, sizeof(T)));
#else
  (void)fast;
  return static_cast<T *>(calloc(count, sizeof(T)));
#endif
}

void begin() {
  constexpr size_t screen = Face::W * Face::W;
  findCasts();
  if (!castCount)
    return;
  face.pixels = room<uint16_t>(screen);
  face.backdrop = room<uint16_t>(screen);
  face.coming = room<uint16_t>(screen);
  face.stage = room<uint16_t>(screen);
  face.hidden = room<uint16_t>(4 * Face::orbR * Face::orbR);
  for (auto &pane : page.glass.panes) {
    pane.sheet = room<uint16_t>(screen);
    pane.still = room<uint16_t>(screen);
  }
  page.glass.soft = room<uint8_t>(Glass::softBytes);
  for (Ink *ink : {&page.title, &page.choice, &page.body, &face.name, &face.words})
    ink->mask = room<uint8_t>(Ink::bytes);
  texts.text = room<char[Texts::longest + 1]>(Texts::slots);
  size_t largest = 0;
  for (int i = 0; i < castCount; ++i) {
    const auto *h = static_cast<const Cast::Header *>(casts[i]);
    largest = std::max(largest, size_t(h->width) * h->height);
  }
  face.art = room<uint16_t>(largest, true);
  if (!ready())
    return;
  cast.open(casts[castNow]);
  snprintf(agent, sizeof(agent), "%s", cast.head->name);
#ifdef ARDUINO
  page.glass.start();
#endif
  render();
}

void step(const dial::Input &real) {
  if (!ready()) {
#ifdef ARDUINO
    lament();
#endif
    return;
  }
  dial::Input in = real;
  now = in.ms;
#ifdef ARDUINO
  usb();
  if (int32_t(poke.until - now) > 0 && poke.x)
    in.down = true, in.x = poke.x, in.y = poke.y;
  in.clicks += poke.clicks;
  poke.clicks = 0;
  mic.pump();
#endif
  if (online && now - lastHost > 3500) {
    online = false;
    status = states;
    motion.day.helpers = 0;
    turns = touched = 0;
    snprintf(agent, sizeof(agent), "%s", cast.head->name);
    silence(false);
    leave();
  }
  if (listening && gesture.layer != Layer::Listening)
    gesture.enter(Layer::Listening);
#ifdef ARDUINO
  if (listening && mic.used >= Mic::capacity)
    silence(true);
#endif
  if (in.clicks && listening && now - page.since > Page::grace) { // Who turns the knob wants to go on.
    const bool said = *texts.get('w');
    silence(said);
    if (!said)
      leave();
  }
  if (in.clicks && !listening) {
    activity = now;
    notice = nullptr;
    turnedAt = now;
    browsing = !page.open;
    if (!page.open)
      motion.turn(in.clicks);
    if (page.open && page.kind == Page::Kind::Read) {
      page.follow = false;
      page.flip(in.clicks > 0 ? 1 : -1, now);
    } else if (online) {
      turns = std::clamp(turns + int(in.clicks % 1000), -999, 999);
    }
    dial::buzz();
  }
  auto before = gesture.phase;
  gesture.helpers = motion.day.helpers;
  auto action = gesture.update(now, in.down, in.x, in.y, in.clicks);
  // A page can take his place under the hand. Then he has to be told that it is gone.
  if (motion.play == Motion::Play::Pet && gesture.phase != Gesture::Petting && action != Action::Release)
    motion.release(now);
  page.held = gesture.phase == Gesture::Sliding;
  page.finger = gesture.slid;
  if (in.down && !in.clicks) {
    notice = gesture.phase == Gesture::Ignored ? notice : nullptr;
    activity = now;
    if (gesture.phase == Gesture::Petting && action == Action::None)
      motion.stroke(in.x, in.y);
    else if (gesture.phase == Gesture::Pressed || gesture.phase == Gesture::Dragging)
      motion.look(in.x, in.y);
  } else if (page.open && now - std::max(page.since, turnedAt) < 1300 &&
             motion.play != Motion::Play::Act) {
    motion.look(180, 330); // He reads along.
  } else {
    motion.glance();
  }
  if (page.open && page.waiting && action != Action::Talk && action != Action::Dismiss)
    action = Action::None; // There is nothing to choose or to read yet.
  switch (action) {
  case Action::Pet:
    if (motion.pet(in.x, in.y, now))
      dial::buzz();
    break;
  case Action::Release:
    motion.release(now);
    break;
  case Action::Confirm:
    if (!page.accepts(gesture.since))
      break;
    touched = 1;
    activity = now;
    dial::buzz();
    break;
  case Action::Dismiss:
    touched = page.accepts(gesture.since) ? 2 : 0;
    if (touched)
      leave();
    break;
  case Action::Aloud:
    if (page.accepts(gesture.since)) {
      touched = 3;
      dial::buzz();
    }
    break;
  case Action::Next:
  case Action::Back:
    page.follow = false;
    page.flip(action == Action::Next ? 1 : -1, now);
    break;
  case Action::Tap:
    if (online)
      touched = 1;
    say(*texts.get('g') ? texts.get('g') : tell(Say::Hello), 1800);
    dial::buzz();
    motion.perform(act::hello, now);
    break;
  case Action::Friend: {
    const int who = int(gesture.origin) - int(Zone::FriendA);
    face.greeted[who] = now;
    if (online)
      touched = 4 + who;
    dial::buzz();
    break;
  }
  case Action::Talk:
    if (listening) {
      silence(true);
    } else if (!page.waiting || !page.open) {
      listen();
    } else if (page.tiring(gesture.since)) {
      touched = 2;
      leave();
      dial::buzz();
    }
    break;
  case Action::Swap:
    if (castCount > 1) {
      invite((castNow + 1) % castCount);
      remember();
      say(cast.head->name, 1800);
      dial::buzz();
    }
    break;
  case Action::Cancel:
    silence(false);
    leave();
    react(Say::Cancelled);
    break;
  case Action::None:
    break;
  }
  if (motion.purr(now))
    dial::purr();
  if (now - drawn >= interval || action != Action::None || in.clicks || before != gesture.phase) {
    drawn = now;
    render();
  }
}
bool due(uint32_t ms) { return ms - drawn >= interval; }
} // namespace app
