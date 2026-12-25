// The joints and the choreography, for every character.
#undef NDEBUG
#include "../firmware/src/face.h"
#include <cassert>
#include <fstream>
#include <iterator>
#include <set>
#include <vector>

static std::vector<uint16_t> screen(360 * 360), art(216 * 240), back(360 * 360), stage(360 * 360), hidden(4 * Face::orbR * Face::orbR);
static Face face{};

struct Stage {
  Motion motion;
  uint32_t t = 1000;
  Pose pose;
  Stage() { motion.previous = t; }
  template <class Each> void run(unsigned ms, Mood mood, Each each, bool talks = false) {
    for (const uint32_t end = t + ms; t < end;) {
      t += 28;
      pose = motion.tick(t, mood, 4, talks ? (t / 120 * 7) % 10 : -1);
      assert(pose.index >= 0 && pose.index < cast.head->poses);
      each();
    }
  }
  void run(unsigned ms, Mood mood) {
    run(ms, mood, [] {});
  }
};

static bool painted(float u, float v) {
  const float detail = cast.head->detail / 256.f;
  const int x = u * detail, y = v * detail;
  return x >= 0 && y >= 0 && x < cast.head->width && y < cast.head->height && art[y * cast.head->width + x] >> 8 > 24;
}
// At every joint limit the drawing must stay in order: no hair may overtake its neighbour.
static void order() {
  float tightest = 1, widest = 0;
  int where[4] = {};
  for (int index = 0; index < cast.head->poses; ++index) {
    face.unpack(index);
    for (int trial = 0; trial < 64; ++trial) {
      Pose pose;
      pose.index = index;
      static constexpr int limit[Joints] = {26, 6, 26, 26, 26, 16, 20, 6, 6, 6, 7, 7, 14};
      for (int j = 0; j < Joints; ++j)
        pose.joint[j] = ((trial * 37 + j * 11) >> (j % 5) & 1 ? limit[j] : j >= FootL && j <= ArmR ? 0 : -limit[j]) * Pose::one;
      const Rig rig(pose);
      for (int y = 20; y < 290; y += 4)
        for (int x = 80; x < 280; x += 4) {
          float u, v, ux, vx, uy, vy;
          rig.map(x, y, u, v);
          rig.map(x + 1, y, ux, vx);
          rig.map(x, y + 1, uy, vy);
          if (!painted(u, v) || !painted(ux, vx) || !painted(uy, vy))
            continue;
          if (cast.head->ears == Cast::Ears::Hanging) { // The empty row under an ear absorbs its swing.
            const int side = u < 96 ? 0 : 1;
            if (rig.a.earX[side] && std::abs(u - 96) > std::abs(rig.a.earX[side] - 96) && std::abs(v - rig.a.earW[side] - 4) < 9)
              continue;
          }
          if (const float area = (ux - u) * (vy - v) - (uy - u) * (vx - v); area < tightest)
            tightest = area, where[0] = index, where[1] = trial, where[2] = u, where[3] = v;
          widest = std::max({widest, std::abs(ux - u), std::abs(vy - v), std::abs(vx - v)});
        }
    }
  }
  printf("  tightest %.2f in drawing %d, trial %d, at %d,%d, steepest %.2f\n", tightest, where[0], where[1], where[2], where[3], widest);
  assert(tightest > -.05f && widest < 3.5f);
}

// The last row of the tallest drawing needs its neighbour above, never a block below.
static void tallest() {
  face.unpack(0);
  face.high = Face::mostRows;
  face.band(Rig(Pose{}), 0, 0, Face::W / Face::cell);
  face.unpacked = -1;
}

// The brim can reach into the other core's rows, especially when he curls up.
static void hats() {
  for (int index : {0, 78, 79}) {
    if (index >= cast.head->poses)
      continue;
    Pose pose;
    pose.index = index;
    face.unpack(index);
    for (Hat hat : {Hat::Santa, Hat::Nightcap}) {
      pose.hat = hat;
      const Rig rig(pose);
      std::fill(screen.begin(), screen.end(), 0);
      face.band(rig, 0, 0, Face::W / Face::cell);
      face.hat(pose, rig);
      const auto whole = screen;
      for (int share : {104, 128, 168}) {
        face.share = share;
        std::fill(screen.begin(), screen.end(), 0);
        face.body(pose);
        assert(screen == whole);
      }
    }
  }
  face.share = 128;
}

// Every drawing at the joint limits stays on the screen, and its hat with it.
static void bounds() {
  for (int index = 0; index < cast.head->poses; ++index)
    for (int side : {-1, 1})
      for (int lift : {-20, 0, 40}) {
        Pose pose;
        pose.index = index;
        std::fill_n(pose.joint, int(Joints), int16_t(side * 26 * Pose::one));
        pose.lift = lift * Pose::one;
        pose.touchX = pose.touchY = 150;
        pose.dragX = pose.dragY = side * 6 * Pose::one;
        pose.hat = Hat(index % 4);
        pose.snack = index % 5;
        face.draw(index * 100, Mood::Home, 0, pose, Dock{}, Day{});
        const Patch &p = face.patch[Face::Body];
        assert(p.left >= 48 && p.right < 312 && p.bottom - p.top > 80);
      }
}

static void scenes() {
  std::set<int> seen;
  std::set<Say> said;
  for (int hour : {8 * 60, 13 * 60, 23 * 60})
    for (int m = 0; m <= int(Mood::Busy); ++m) {
      Stage s;
      s.motion.day.minute = hour, s.motion.day.season = m % 4, s.motion.day.known = true;
      s.run(180000, Mood(m), [&] { seen.insert(s.pose.index), said.insert(s.motion.line); });
      s.run(20000, Mood(m), [&] { seen.insert(s.pose.index); }, true);
    }
  for (int i = 0; i < 16; ++i) {
    Stage s;
    s.motion.look(180 + std::lround(120 * std::sin(i * .39269908)), 180 - std::lround(120 * std::cos(i * .39269908)));
    s.run(28, Mood::Home);
    assert(s.pose.index == 57 + i);
    seen.insert(s.pose.index);
  }
  for (int sign : {-1, 1}) { // Turning runs both ways. Only the first hard spin makes him dizzy.
    Stage s;
    bool reel = false;
    s.motion.turn(8 * sign);
    s.run(8000, Mood::Working, [&] { seen.insert(s.pose.index), reel |= s.motion.performing(act::reel); });
    assert(reel);
    s.motion.turn(8 * sign);
    s.run(8000, Mood::Working, [&] { assert(!s.motion.performing(act::reel)); });
  }
  for (int at : {100, 130, 220}) {
    Stage s;
    s.run(500, Mood::Home);
    s.motion.pet(180, at, s.t);
    s.run(9000, Mood::Home, [&] { seen.insert(s.pose.index); });
    assert(s.motion.stage() == 3 && s.motion.purr(s.t + 2000));
    s.motion.release(s.t);
    s.run(12000, Mood::Home, [&] { seen.insert(s.pose.index); });
    assert(s.motion.play == Motion::Play::Mood);
  }
  std::string missing;
  for (int i = 0; i < cast.head->poses; ++i)
    if (!seen.count(i))
      missing += " " + std::to_string(i);
  printf("  %d of %d drawings used, missing:%s\n", int(seen.size()), cast.head->poses, missing.c_str());
  assert(int(seen.size()) >= cast.head->poses - 2);
}

// Nothing pops: the crown travels only a few pixels between frames, whatever happens.
static void calm() {
  for (auto mood : {Mood::Home, Mood::Working, Mood::Need, Mood::Failed, Mood::Sleep}) {
    Stage s;
    s.run(500, mood);
    int last = -1, worst = 0;
    s.run(120000, mood, [&] {
      const Rig rig(s.pose);
      const int crown = rig.screenY(rig.a.top - rig.j[Rise] - rig.j[Nod]);
      if (last >= 0)
        worst = std::max(worst, std::abs(crown - last));
      last = crown;
    });
    printf("  mood %d, largest step of the crown %d px\n", int(mood), worst);
    assert(worst <= (cast.rich() && mood == Mood::Sleep ? 60 : 24)); // Lying down is one large step.
  }
}

int main(int argc, char **argv) {
  face.pixels = screen.data(), face.art = art.data(), face.backdrop = back.data(), face.stage = stage.data(), face.hidden = hidden.data();
  for (int i = 1; i < argc; ++i) {
    std::ifstream in(argv[i], std::ios::binary);
    const std::vector<char> file{std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>()};
    assert(file.size() > sizeof(Cast::Header) && cast.open(file.data()));
    face.unpacked = -1;
    puts(cast.head->name);
    tallest();
    hats();
    order();
    bounds();
    scenes();
    calm();
  }
}
