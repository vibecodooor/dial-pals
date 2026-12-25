// Plays with the whole program the way a finger and a computer do, once for every character.
#undef NDEBUG
#include "../firmware/app.cpp"
#include <cassert>
#include <fstream>
#include <iterator>
#include <vector>

static std::vector<uint16_t> glass(360 * 360);
static int buzzes = 0, purrs = 0, pushes = 0, sent = 0;
void dial::buzz() { ++buzzes; }
void dial::purr() { ++purrs; }
static int light = 0, darker = 0;
void dial::setBrightness(int percent) {
  darker = std::max(darker, light - percent);
  light = percent;
}
void dial::push(const uint16_t *picture, int left, int top, int right, int bottom) {
  assert(left >= 0 && top >= 0 && right < 360 && bottom < 360 && left <= right && top <= bottom);
  ++pushes;
  sent += (right - left + 1) * (bottom - top + 1);
  for (int y = top; y <= bottom; ++y)
    std::copy(picture + y * 360 + left, picture + y * 360 + right + 1, glass.begin() + y * 360 + left);
}

static uint32_t t = 1;
static const char *host = "A1 home 0 0 Pal";

static bool order(const char *line) {
  char reply[48];
  app::now = t;
  return app::command(line, reply, sizeof(reply)) || app::update(line);
}
static void put(char slot, const char *value) {
  char line[16];
  snprintf(line, sizeof(line), "%c %d", slot, int(strlen(value)));
  assert(app::texts.announce(line, t));
  for (; *value; ++value)
    app::texts.push(*value);
  assert(app::texts.finish());
}
// Only what moved is sent to the glass. It must never differ from the finished picture.
static void same() {
  int left = 360, top = 360, right = -1, bottom = -1;
  for (int i = 0; i < 360 * 360; ++i)
    if (glass[i] != app::face.pixels[i])
      left = std::min(left, i % 360), right = std::max(right, i % 360), top = std::min(top, i / 360), bottom = std::max(bottom, i / 360);
  if (right >= 0)
    printf("At %u ms the glass is behind at %d,%d to %d,%d\n", t, left, top, right, bottom);
  assert(right < 0);
}
// What moved is painted over the old picture. Painted from nothing, the same moment must look the same.
static void afresh() {
  static std::vector<uint16_t> pixels(360 * 360), stage(360 * 360);
  if (app::page.visible())
    return;
  Face face{};
  face.pixels = pixels.data(), face.stage = stage.data();
  face.art = app::face.art, face.backdrop = app::face.backdrop, face.coming = app::face.coming;
  face.world = app::face.world, face.scenery = app::face.scenery, face.faded = app::face.faded;
  face.docked = app::face.docked, face.name = app::face.name, face.words = app::face.words;
  std::copy_n(app::face.greeted, Face::helpers, face.greeted);
  face.glazing = true; // Use the very same sky, even when the clock just moved.
  face.lay();
  face.draw(app::now, app::mood, 0, app::pose, app::dock, app::motion.day);
  app::face.unpacked = -1; // They share the drawing.
  int left = 360, top = 360, right = -1, bottom = -1, wrong = 0;
  for (int i = 0; i < 360 * 360; ++i)
    if (pixels[i] != app::face.pixels[i])
      ++wrong, left = std::min(left, i % 360), right = std::max(right, i % 360), top = std::min(top, i / 360), bottom = std::max(bottom, i / 360);
  if (wrong)
    printf("At %u ms %d pixels are left over at %d,%d to %d,%d\n", t, wrong, left, top, right, bottom);
  assert(!wrong);
}
static void run(unsigned ms, int x = 0, int y = 0, bool down = false, int clicks = 0) {
  for (const uint32_t end = t + ms; t < end; clicks = 0) {
    t += 25;
    if (host)
      assert(order(host));
    const auto before = app::frames;
    sent = 0;
    app::step({t, x, y, down, clicks});
    assert(sent <= 360 * 360); // Never more than the whole picture.
    same();
    if (app::frames != before && app::frames % 5 == 0)
      afresh();
  }
}
static void tap(int x, int y) {
  run(75, x, y, true);
  run(50);
}
static void drag(int x0, int y0, int x1, int y1) {
  for (int i = 0; i <= 8; ++i)
    run(25, x0 + (x1 - x0) * i / 8, y0 + (y1 - y0) * i / 8, true);
  run(50);
}
static int taken() { return std::exchange(app::touched, 0); }

// Neighbouring poses never share their number, wherever in the row they differ.
static void numbers() {
  for (int before = 0; before < 200; ++before) {
    std::vector<uint32_t> seen;
    for (int a = -20; a <= 20; ++a)
      for (int b = -20; b <= 20; ++b) {
        Look look;
        for (int value : {before, a, b, 7})
          look.add(value);
        seen.push_back(look.sum);
      }
    std::sort(seen.begin(), seen.end());
    assert(std::adjacent_find(seen.begin(), seen.end()) == seen.end());
  }
}

static void scene() {
  auto &motion = app::motion;
  host = "A1 work 1 4 Codex";
  assert(order("A1 DAY 900 464 965 0 0 1 2") && !order("A1 DAY 1500 464 965 0 0 1 2") && !order("A1 DAY 900 464 965 0 0 1 4"));
  run(1500);

  // Petting is not a tap, and it never opens anything on the computer.
  purrs = 0;
  run(6000, 180, 120, true);
  assert(app::gesture.phase == Gesture::Petting && motion.play == Motion::Play::Pet && purrs > 5 && !taken());
  run(1000);
  assert(!taken());

  // Beside him a tap opens the chat. A long press there calls the next character.
  const int before = app::castNow;
  tap(30, 180);
  assert(taken() == 1 && motion.performing(act::hello));
  run(1300, 30, 180, true);
  run(50);
  assert(app::castNow == (before + 1) % app::castCount && !taken());

  // Two helpers stand there. The third place is still empty.
  tap(helperX[0], 250);
  assert(taken() == 4);
  tap(helperX[1], 250);
  assert(taken() == 5);
  tap(335, 250);
  assert(taken() == 1);
  assert(order("A1 DAY 900 464 965 0 0 1 3"));
  tap(330, 250);
  assert(taken() == 6);

  // Every click of the knob counts.
  run(25, 0, 0, false, -4);
  run(25, 0, 0, false, 1);
  assert(std::exchange(app::turns, 0) == -3);
  run(3000);
}

static void visits() {
  // Butterflies by day, fireflies at night, leaves and snowflakes. Nobody leaves a trace.
  host = "A1 home 1 4 Codex";
  auto &motion = app::motion;
  for (int season = 0; season < 4; ++season)
    for (int minute : {900, 1300}) {
      char line[40];
      snprintf(line, sizeof(line), "A1 DAY %d 400 1100 %d 0 1 1", minute, season);
      assert(order(line));
      run(200);
      motion.play = Motion::Play::Mood;
      motion.scene = &act::life[act::guest].act;
      motion.sceneAt = t;
      motion.sceneLength = motion.scene->length();
      run(8000);
    }

  // A helper that was greeted long ago stands still.
  tap(helperX[0], 250);
  assert(taken() == 4);
  app::face.greeted[0] = t - 0x80000100u;
  run(3000);
}

static void pages() {
  host = "A1 ask 1 4 Codex";
  run(500);
  put('t', "Question");
  put('b', "Grüße aus Hârșova. Shall I go on?");
  put('c', "Yes");
  buzzes = 0;
  assert(order("A1 SHOW 7 c 2 1") && app::page.open && buzzes == 1 && !order("A1 SHOW 0 c 2 1") && !order("A1 SHOW 7 x 2 1"));
  tap(180, 292); // Too soon to be meant for this page.
  assert(!taken());
  run(1000);
  assert(!strcmp(app::page.shown, "Grüße aus Hârșova. Shall I go on?"));
  tap(180, 292);
  assert(taken() == 1);
  tap(180, 45);
  assert(taken() == 3);
  put('c', "No"); // Another choice is not a new page and does not call again.
  buzzes = 0;
  assert(order("A1 SHOW 7 c 2 1") && !buzzes);
  drag(180, 200, 320, 200);
  assert(taken() == 2 && !app::page.open);
  run(1500);
  assert(!app::page.visible());

  // A finger that is down when a page appears does not mean the page.
  run(100, 40, 200, true);
  assert(order("A1 SHOW 8 c 2 1"));
  run(700, 180, 292, true);
  run(50);
  assert(!taken() && app::page.open);
  assert(order("A1 HIDE"));
  run(1500);

  // Nobody sees the text of the page before, not even under a page without one.
  put('b', "");
  assert(order("A1 SHOW 12 c 2 1"));
  run(1000);
  assert(!*app::page.shown && std::all_of(app::page.body.mask, app::page.body.mask + Ink::bytes, [](uint8_t ink) { return !ink; }));

  // Dragged to the left, nothing of it appears on the right.
  put('b', "Go on?");
  put('c', "Yes, please do it now");
  assert(order("A1 SHOW 13 c 2 1") && app::page.seen() == 13);
  run(1500);
  for (int x = 300; x > 20; x -= 5)
    run(25, x, 200, true);
  const Glass::Pane &pane = app::page.glass.pane(app::page.accent);
  for (int x = 340; x < 360; ++x)
    assert(app::face.pixels[292 * 360 + x] == pane.sheet[292 * 360 + x] || app::face.pixels[292 * 360 + x] == app::face.backdrop[292 * 360 + x]);
  run(50);
  assert(taken() == 2 && !app::page.open && !app::page.seen());
  run(1500);

  // It opens and closes at once, and nothing is missing afterwards.
  for (int gap : {25, 50, 75, 100}) {
    assert(order("A1 SHOW 14 c 2 1"));
    run(gap);
    assert(order("A1 HIDE"));
    run(1500);
    assert(!app::page.visible());
  }

  // The same after only one picture, which came right after the page.
  run(100);
  t += 15;
  assert(order("A1 SHOW 16 c 2 1"));
  app::step({t += 1, 0, 0, false, 0});
  assert(app::page.visible() && order("A1 HIDE"));
  run(1500);
  assert(!app::page.visible());

  // However deep he nods in his bubble, all of him gets to the glass.
  assert(order("A1 SHOW 17 c 2 1"));
  run(1500);
  for (const auto *act : {&act::hello, &act::thanks, &act::slump, &act::boop, &act::giggle, &act::summon, &act::nod}) {
    app::motion.perform(*act, t);
    run(1500);
  }
  assert(order("A1 HIDE"));
  run(1500);

  // It takes his place under a hand. When the hand is gone, he does not purr on.
  run(3000, 180, 120, true);
  assert(app::motion.play == Motion::Play::Pet && order("A1 SHOW 15 c 2 1"));
  run(1500, 180, 120, true);
  run(5000);
  purrs = 0;
  run(5000);
  assert(!purrs && app::motion.play != Motion::Play::Pet && !taken());
  assert(order("A1 HIDE"));
  run(1500);

  // A long text has several leaves. The knob, a tap and a stroke turn them.
  std::string text;
  while (text.size() < 1500)
    text += "The build is green and every test has passed. ";
  put('b', text.c_str());
  assert(order("A1 SHOW 9 r 1 0"));
  run(1000);
  const int leaves = app::page.layout.count;
  assert(leaves > 2 && app::page.leaf == 0);
  run(400, 0, 0, false, 1);
  assert(app::page.leaf == 1 && !app::turns);
  tap(180, 180);
  assert(app::page.leaf == 2);
  drag(180, 150, 180, 230);
  assert(app::page.leaf == 1 && !taken());
  run(400, 0, 0, false, -1);
  run(400, 0, 0, false, -1);
  assert(app::page.leaf == 0);

  // While he reads aloud, the leaves follow and his mouth moves. Who turned them by hand keeps his place.
  assert(!app::page.follow && order("A1 SHOW 10 r 1 0"));
  run(500);
  put('v', std::string(400, '7').c_str());
  assert(order("A1 VOICE 2"));
  run(200);
  assert(app::mouth() == 7);
  run(14000);
  assert(app::page.leaf > 0);
  run(4000);
  assert(app::mouth() == -1 && !app::page.speaking);
  assert(order("A1 HIDE"));
  run(1200);

  // Broken announcements change nothing.
  for (const char *wrong : {"b 2401", "x 3", "b -1", "b", "b 3 4"})
    assert(!app::texts.announce(wrong, t));
  assert(app::texts.announce("b 5", t) && !app::texts.finish());
  app::texts.expire(t + 1001);
  assert(!app::texts.receiving() && !strcmp(app::texts.get('b'), text.c_str()));
}

static void talking() {
  host = "A1 home 1 4 Codex";
  run(500);
  tap(180, 333);
  assert(app::listening && app::page.open);
  run(500);
  char reply[24]; // A page that comes now has to wait, and the computer learns that.
  assert(app::command("A1 SHOW 20 c 2 1", reply, sizeof(reply)) && !strcmp(reply, "A1 SHOWN 0"));
  assert(app::command("A1 HIDE", reply, sizeof(reply)) && app::listening && app::page.open && !app::page.seen());
  put('w', "Tell the team");
  run(300);
  assert(!strcmp(app::page.shown, "Tell the team"));
  uint8_t sample[8000]; // A quarter second, the shortest recording he keeps.
  memset(sample, 7, sizeof(sample));
  app::mic.audio = sample;
  app::mic.used = sizeof(sample);
  tap(100, 150); // A tap anywhere ends it. The words stay.
  assert(!app::listening && app::page.open && !taken());
  assert(app::mic.used == sizeof(sample) && sample[0] == 7);
  host = nullptr; // The cable goes away before the computer collects the recording.
  run(3600);
  assert(!app::online && !app::mic.used);
  assert(std::all_of(std::begin(sample), std::end(sample), [](uint8_t byte) { return !byte; }));
  app::mic.audio = nullptr;
  host = "A1 home 1 4 Codex";
  run(1200);
  tap(180, 333);
  assert(app::listening);
  drag(180, 200, 40, 200); // Thrown away.
  assert(!app::listening && !app::page.open && !taken());
  run(1500);

  // Real fingers slip and rest. The recording ends all the same.
  const auto start = [] {
    put('w', "");
    tap(180, 333);
    run(600);
    assert(app::listening && !strcmp(app::page.shown, tell(Say::GoAhead)));
  };
  start();
  drag(180, 333, 190, 290);
  assert(!app::listening && app::page.open && !strcmp(app::page.shown, tell(Say::GotIt)));
  assert(order("A1 HIDE"));
  run(1200);
  start();
  run(2500, 180, 333, true);
  assert(app::listening);
  run(50);
  assert(!app::listening && app::page.open);

  // An angry second tap on stop loses nothing. Later a cross gives up waiting.
  tap(180, 333);
  tap(100, 150);
  tap(180, 292);
  assert(app::page.open && !app::listening && !taken());
  run(1700);
  tap(180, 333);
  assert(!app::page.open && !app::listening && taken() == 2);
  run(1500);

  // The knob leaves a recording without words. With words it only ends it.
  start();
  run(25, 0, 0, false, 1);
  assert(!app::listening && !app::page.open && std::exchange(app::turns, 0) == 1);
  run(1500);
  start();
  put('w', "Tell the team");
  run(100);
  run(25, 0, 0, false, 1);
  assert(!app::listening && app::page.open && !strcmp(app::page.shown, "Tell the team"));
  assert(order("A1 HIDE"));
  run(1500);
  app::turns = 0;

  // Fingers around the knob do not start one, and the words above the button belong to the chat.
  run(25, 0, 0, false, 1);
  run(200);
  tap(180, 345);
  assert(!app::listening && !taken());
  run(1000);
  tap(110, 335);
  assert(!app::listening && taken() == 1);
  tap(180, 296);
  assert(!app::listening && taken() == 1);
  app::turns = 0;
  run(3000);
}

// The land changes softly, and he goes on moving while it is painted.
static void dusk() {
  using Change = Face::Change;
  Face &face = app::face;
  host = "A1 home 1 4 Codex";
  assert(order("A1 DAY 900 464 965 1 0 1 0"));
  run(6600);
  assert(face.change == Change::None && face.world.phase == Phase::Day);
  face.worker = true; // As on the dial, where somebody else paints.
  assert(order("A1 DAY 950 464 965 1 0 1 0"));
  int before = pushes;
  run(600);
  assert(face.change == Change::Asked && face.world.phase == Phase::Day && pushes > before + 10);
  face.paintAhead();
  assert(face.change == Change::Painted);
  // The worker still needs the old sky. Neither a clock tick nor a ready landscape may change it.
  const auto oldSky = face.backdrop;
  const auto oldSun = face.world.orb;
  face.glazing = true;
  assert(order("A1 DAY 956 464 965 1 0 1 0"));
  run(100);
  assert(face.backdrop == oldSky && face.world.orb == oldSun && face.change == Change::Painted);
  app::page.glass.prepareAhead();
  for (const auto &pane : app::page.glass.panes)
    assert(!app::page.glass.stale(pane));
  assert(order("A1 DAY 950 464 965 1 0 1 0"));
  std::vector<uint16_t> last(face.stage, face.stage + 360 * 360);
  int steps = 0, widest = 0;
  for (int i = 0; i < 270; ++i) {
    run(25);
    int most = 0;
    for (int k = (Face::titleY + 24) * 360; k < Face::dockTop * 360; ++k) { // The writing may change meanwhile.
      const int a = last[k], b = face.stage[k];
      most = std::max({most, std::abs((a >> 11) - (b >> 11)), std::abs((a >> 6 & 31) - (b >> 6 & 31)), std::abs((a & 31) - (b & 31))});
    }
    steps += most > 0;
    widest = std::max(widest, most);
    std::copy_n(face.stage, 360 * 360, last.begin());
  }
  assert(face.change == Change::None && face.world.phase == Phase::Dusk && steps >= 25 && widest <= 2);

  // Far from everything else there is never more than one sun, even when the clock jumps.
  const auto sunAt = [&](int orb) {
    const float a = (orb * 6 - 720) * .0043633f;
    const int c = face.stage[int(180 - 166 * std::cos(a)) * 360 + int(180 + 166 * std::sin(a))];
    return (c >> 11) > 27 && (c >> 6 & 31) > 22 && (c & 31) < 16;
  };
  for (bool worker : {false, true}) {
    face.worker = worker;
    assert(sunAt(950 / 6) && order("A1 DAY 700 464 965 1 0 1 0"));
    run(100);
    face.paintAhead();
    run(100);
    assert(face.change == Change::Fading && sunAt(700 / 6) && !sunAt(950 / 6));
    run(6600);
    assert(order("A1 DAY 950 464 965 1 0 1 0"));
    run(100);
    face.paintAhead();
    run(6600);
  }

  // Sun and moon take turns without a new land.
  before = face.scenery;
  assert(order("A1 DAY 966 464 965 1 0 1 0"));
  run(100);
  assert(face.change == Change::None && !face.world.light && face.scenery > unsigned(before));

  // The clock is set back before the new land was shown. Nothing happens.
  assert(order("A1 DAY 1200 464 965 1 0 1 0"));
  run(100);
  face.paintAhead();
  assert(order("A1 DAY 966 464 965 1 0 1 0"));
  run(100);
  assert(face.change == Change::None && face.world.phase == Phase::Dusk);

  // A page opens while the land fades. Behind it everything is finished.
  assert(order("A1 DAY 1200 464 965 1 0 1 0"));
  run(100);
  face.paintAhead();
  run(500);
  assert(face.change == Change::Fading);
  put('b', "Now?");
  assert(order("A1 SHOW 21 c 1 0"));
  run(1200);
  assert(app::page.visible() && order("A1 HIDE"));
  run(1200);
  assert(!app::page.visible() && face.change == Change::None && face.world.phase == Phase::Evening);
  face.worker = false;
}

// Skip the quiet minutes. Keep the usual steps for falling asleep and waking up.
static void skip(uint32_t ms) {
  t += ms - 25;
  run(25);
}

static void morning() {
  Day blank;
  assert(blank.slept(90000, 90000, false) == 30000);
  // More than one full turn of the millisecond clock without a time check.
  Day longDay;
  assert(longDay.read("1439 465 980 0 4 0 0", 1));
  uint32_t ms = 1;
  for (int i = 0; i < 51; ++i) {
    ms += 86400000;
    longDay.advance(ms - 1);
    assert(longDay.clock(ms) == 1439 && longDay.hat(false, ms) == Hat::None);
  }

  for (int rise : {490, 270}) {
    for (auto cable : {"away", "here", "silent", "back"}) {
      const bool here = !strcmp(cable, "here");
      const bool offline = !strcmp(cable, "silent") || !strcmp(cable, "back");
      auto time = [&](int minute) {
        char line[48];
        snprintf(line, sizeof(line), "A1 DAY %d %d 1020 0 %d %d 0", minute, rise,
                 minute >= 1350 ? 5 : minute < 420, here);
        assert(order(line));
      };
      host = "A1 idle 0 0 Pal";
      time(1430);
      run(100, 0, 0, false, 1);
      if (offline)
        host = nullptr;
      buzzes = 0;
      skip(120000 - 100);
      run(7000);
      assert(app::mood == Mood::Sleep && light == 6);
      skip(480000 - 7000);
      for (int m = 0; m < 420; m += 10) {
        if (host)
          time(m);
        skip(600000 - (m == 410 ? 200 : 0));
        assert(app::mood == Mood::Sleep && light == 6);
      }
      run(200);
      if (host)
        time(420);
      run(600);
      assert(app::motion.day.clock(t) == 420 && app::mood == Mood::Home);
      assert(app::motion.performing(Motion::waking()) && !buzzes);
      char reply[24];
      assert(app::command("A1 CLOCK", reply, sizeof(reply)) && !strncmp(reply, "A1 CLOCK 420 waking ", 20));
      assert(light == (rise < 420 ? 70 : 55) && app::pose.hat == Hat::None);
      if (!strcmp(cable, "back")) {
        host = "A1 idle 0 0 Pal";
        time(420);
      }
      bool meal = false, nap = false, up = false;
      for (int m = 1; m <= 40; ++m) {
        skip(60000);
        if (host)
          time(420 + m);
        nap |= app::mood == Mood::Sleep;
        up |= nap && app::motion.performing(Motion::waking());
        meal |= app::pose.snack > 0;
      }
      assert(up);
      for (int i = 0; !meal && i < 200; ++i) {
        skip(7500);
        meal = app::pose.snack > 0;
      }
      assert(meal);
    }
  }

  // A question wakes him. Repeating the same question all night does not keep him up.
  host = "A1 home 0 0 Pal";
  assert(order("A1 DAY 1400 465 980 0 1 0 0"));
  run(100);
  skip(90000);
  assert(app::mood == Mood::Sleep);
  host = "A1 ask 1 1 Agent";
  run(200);
  assert(app::mood == Mood::Need && !buzzes);
  skip(90000);
  assert(app::mood == Mood::Sleep);
  // In the morning he asks for you again, and he keeps on until somebody comes.
  assert(order("A1 DAY 420 465 980 0 0 0 0"));
  run(500);
  assert(app::mood == Mood::Need);
  skip(3600000);
  assert(app::mood == Mood::Need && light > 50);
  host = "A1 work 1 1 Agent";
  run(200);
  assert(app::mood == Mood::Working);

  // Seven weeks without anybody. When the millisecond clock has come round, it is three at night and he sleeps on.
  host = nullptr;
  assert(order("A1 DAY 600 465 980 0 0 0 0"));
  run(5000, 0, 0, false, 1);
  constexpr uint32_t aDay = 86400000;
  for (int i = 0; i < 49; ++i)
    skip(aDay);
  skip(0u - 49 * aDay);
  run(100);
  assert(app::motion.day.clock(t) == 182 && app::mood == Mood::Sleep);
}

static void hours() {
  // At night, alone and with nothing to do, he falls asleep. A hand does not wake him, being let go does.
  host = "A1 idle 1 4 Codex";
  assert(order("A1 DAY 100 464 965 0 0 1 0"));
  run(120000);
  assert(app::motion.mood == Mood::Sleep && light == habits[int(Phase::Night)].dim && darker == 1);
  run(3000, 180, 150, true);
  assert(app::motion.asleep);
  run(50);
  assert(app::motion.performing(Motion::waking()));
  run(12000);

  // In quiet hours he does not vibrate on his own.
  assert(order("A1 DAY 800 464 965 0 1 1 0"));
  run(200);
  buzzes = 0;
  host = "A1 ask 1 4 Codex";
  run(500);
  assert(order("A1 SHOW 11 c 2 1") && !buzzes);
  assert(order("A1 HIDE"));
  run(1200);

  // Every hour, season and feast.
  for (int minute : {30, 450, 720, 950, 1200})
    for (int season = 0; season < 4; ++season)
      for (int flags : {0, 8, 2, 4}) {
        char line[40];
        snprintf(line, sizeof(line), "A1 DAY %d 464 965 %d %d 1 %d", minute, season, flags, season);
        assert(order(line));
        run(flags == 0 || flags == 2 ? 6600 : 75); // Only a feast changes the land.
        assert(app::face.world.sameLand(app::motion.day.world(t)));
      }

  // Without the computer he lives on.
  host = nullptr;
  run(5000);
  assert(!app::online && !strcmp(app::agent, cast.head->name));
  tap(180, 333);
  assert(!app::listening && !taken());
  run(1000);
  if (const int before = app::castNow; app::castCount > 1) {
    run(1300, 30, 180, true);
    assert(app::castNow != before && !strcmp(app::agent, cast.head->name));
    run(1000);
    app::invite(before);
    run(1000);
  }
}

// The character an interrupted flash leaves behind is noticed, wherever it broke off.
static void broken(std::vector<char> data) {
  assert(Cast::whole(data.data()));
  const auto &head = *reinterpret_cast<const Cast::Header *>(data.data());
  auto longId = head, longName = head;
  memset(longId.id, 'a', sizeof(longId.id));
  memset(longName.name, 'b', sizeof(longName.name));
  assert(!Cast::valid(&longId) && !Cast::valid(&longName));
  for (size_t left = data.size() * 9 / 10; left > sizeof(Cast::Header); left = left * 2 / 3) {
    std::fill(data.begin() + left, data.end(), char(0xff));
    assert(Cast::valid(data.data()) && !Cast::whole(data.data()));
  }
}

int main(int argc, char **argv) {
  static std::vector<std::vector<char>> files;
  for (int i = 1; i < argc; ++i) {
    std::ifstream in(argv[i], std::ios::binary);
    files.emplace_back(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
    assert(Cast::valid(files.back().data()));
    broken(files.back());
    app::casts[app::castCount++] = files.back().data();
  }
  if (!app::castCount) {
    puts("SKIP no characters");
    return 0;
  }
  numbers();
  app::now = t;
  app::begin();
  assert(app::ready() && order("A1 LANG de") && order("A1 LANG en") && !order("A1 LANG xx"));
  // The byte limit falls in the middle of the last letter.
  const std::string prefix(249, 'i');
  assert(app::face.name.label((prefix + "ü").c_str(), 0, 2000) == Ink::measure(inter16, prefix.c_str(), prefix.size()));
  for (int i = 0; i < app::castCount; ++i) {
    char line[24];
    snprintf(line, sizeof(line), "A1 CAST %s", app::castId(i));
    assert(order(line) && app::castNow == i && !order("A1 CAST nobody"));
    scene();
    assert(order(line));
    visits();
    pages();
    talking();
    dusk();
    hours();
    morning();
    printf("%s passed. %d windows\n", cast.head->name, std::exchange(pushes, 0));
  }
}
