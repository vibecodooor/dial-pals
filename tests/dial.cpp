// Plays with the whole program the way a finger and a computer do, once for every character.
#undef NDEBUG
#include "../firmware/app.cpp"
#include <cassert>
#include <fstream>
#include <iterator>
#include <vector>

static std::vector<uint16_t> glass(360 * 360);
static int buzzes = 0, purrs = 0, pushes = 0;
void dial::buzz() { ++buzzes; }
void dial::purr() { ++purrs; }
void dial::setBrightness(int) {}
void dial::push(const uint16_t *picture, int left, int top, int right, int bottom) {
  assert(left >= 0 && top >= 0 && right < 360 && bottom < 360 && left <= right && top <= bottom);
  ++pushes;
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
  static std::vector<uint16_t> pixels(360 * 360), stage(app::face.backdrop, app::face.backdrop + 360 * 360);
  if (app::page.visible())
    return;
  Face face = app::face;
  face.pixels = pixels.data(), face.stage = stage.data();
  std::copy_n(face.backdrop, 360 * 360, face.stage);
  face.docked = {};
  face.fresh();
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
    app::step({t, x, y, down, clicks});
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
  tap(100, 150); // A tap anywhere ends it. The words stay.
  assert(!app::listening && app::page.open && !taken());
  assert(order("A1 HIDE"));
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

static void hours() {
  // At night, alone and with nothing to do, he falls asleep. A hand does not wake him, being let go does.
  host = "A1 idle 1 4 Codex";
  assert(order("A1 DAY 100 464 965 0 0 1 0"));
  run(120000);
  assert(app::motion.mood == Mood::Sleep);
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
      for (int flags : {0, 2, 4, 8}) {
        char line[40];
        snprintf(line, sizeof(line), "A1 DAY %d 464 965 %d %d 1 %d", minute, season, flags, season);
        assert(order(line));
        run(75);
      }

  // Without the computer he lives on.
  host = nullptr;
  run(5000);
  assert(!app::online && !strcmp(app::agent, cast.head->name));
  tap(180, 333);
  assert(!app::listening && !taken());
  run(1000);
}

// The character an interrupted flash leaves behind is noticed, wherever it broke off.
static void broken(std::vector<char> data) {
  assert(Cast::whole(data.data()));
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
  for (int i = 0; i < app::castCount; ++i) {
    char line[24];
    snprintf(line, sizeof(line), "A1 CAST %s", app::castId(i));
    assert(order(line) && app::castNow == i && !order("A1 CAST nobody"));
    scene();
    assert(order(line));
    visits();
    pages();
    talking();
    hours();
    printf("%s passed. %d windows\n", cast.head->name, std::exchange(pushes, 0));
  }
}
