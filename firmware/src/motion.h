#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <iterator>
#include <utility>
#include "acting.h"
#include "gesture.h"
#include "phase.h"
#include "rig.h"

enum class Mood { Home, Working, Sleep, Need, Happy, Failed, Voice, Busy };

struct Motion {
  struct Spring {
    float x = 0, v = 0;
    void advance(float target, float stiffness, float damping, float dt) {
      v += ((target - x) * stiffness - v * damping) * dt;
      x += v * dt;
    }
  };
  struct Feel {
    float stiffness, damping;
  };
  // Ears are the loosest joint, feet the tightest.
  static constexpr Feel feel[Joints] = {{95, 11},  {110, 13}, {120, 12}, {150, 8},  {150, 8},
                                        {60, 10},  {125, 11}, {60, 9},   {420, 27}, {420, 27},
                                        {185, 13}, {185, 13}, {70, 7}};
  // Mood acts play when nothing else does. Touch and turns take over at once.
  enum class Play { Mood, Act, Look, Pet, Run };

  Play play = Play::Mood;
  Mood mood = Mood::Home;
  Spring joint[Joints], dragX, dragY;
  uint32_t previous = 0;

  const Act *act = nullptr, *scene = nullptr;
  uint32_t actAt = 0, sceneAt = 0, sceneLength = 0;
  const Beat *beat = nullptr;
  int sceneIndex = -1;
  const Act *intro = nullptr; // Waiting for its first performance.
  bool still = true;
  uint32_t dice = 24;
  int lastIdea = -1;

  int lastPose = 0;
  bool lastAir = false;
  float carryX = 0, carryY = 0;
  uint32_t jumpAt = 0, blinkAt = 2200;
  int jump = 0;
  bool landing = false;

  int x = 180, y = 180;
  Zone zone = Zone::Open;
  float love = 0, tickle = 0, moveX = 0, moveY = 0;
  uint32_t petAt = 0, releasedAt = 0, purrAt = 0, afterglow = 0;
  int travel = 0;
  bool petted = false, asleep = false;
  int earBias = 0;
  bool restored = false, learned = false;
  Zone heldEar = Zone::Open;
  uint32_t earSince = 0;

  int syncEar(int saved) {
    if (!restored) {
      earBias = std::clamp(earBias + saved, -4, 4);
      restored = true;
    }
    return earBias;
  }

  int mouth = 0;
  uint32_t mouthAt = 0;
  float spin = 0, peak = 0, stride = 0;
  int sign = 1;
  uint32_t dizzyAt = 0;
  bool dizzyBefore = false;

  struct Live {
    Spark::Kind kind = Spark::None;
    int x = 0, y = 0;
    uint32_t born = 0;
  } live[Pose::sparkles];
  uint32_t sparkAt = 0;
  int sparkSide = 1, nextSpark = 0;

  // The day decides what he does with his free time.
  Day day;
  Say line = Say::Nothing; // A word to go with the scene.
  Spring bobX, bobY;
  int guestSide = 1;

  // ---- Events ----

  static int gaze(int x, int y) {
    return 57 + (int(std::lround(std::atan2(x - 180, 180 - y) * 8 / 3.14159265)) + 16) % 16;
  }
  void perform(const Act &next, uint32_t now) {
    play = Play::Act;
    line = Say::Nothing;
    act = &next;
    actAt = now;
    beat = nullptr;
  }
  // Somebody new starts here. The hour stays as it is.
  void enter(uint32_t now) {
    const Day today = day;
    *this = {};
    day = today;
    previous = now;
    blinkAt = now + 3000;
    perform(act::homecoming, now);
  }
  bool performing(const Act &which) const { return play == Play::Act && act == &which; }
  // Some characters have better drawings for the same feeling.
  static const Act &either(const Act &rich, const Act &plain) { return cast.rich() ? rich : plain; }
  static const Act &falling() { return either(act::nodding, act::drowse); }
  static const Act &waking() { return either(act::rising, act::wake); }

  void turn(int clicks) {
    if (play != Play::Run || (spin < 0) != (clicks < 0))
      spin = peak = stride = 0;
    play = Play::Run;
    asleep = false;
    spin = std::clamp(spin + float(clicks % 1000), -8.f, 8.f);
    peak = std::max(peak, std::abs(spin));
    sign = clicks > 0 ? 1 : -1;
  }
  void look(int px, int py) {
    if (play != Play::Look)
      joint[EarL].v = joint[EarR].v = 90;
    play = Play::Look;
    x = px;
    y = py;
  }
  void glance() {
    if (play == Play::Look)
      play = Play::Mood;
  }
  // Returns false when a stroke merely continues.
  bool pet(int px, int py, uint32_t now) {
    const bool again = petted && now - releasedAt < 900;
    play = Play::Pet;
    x = px;
    y = py;
    zone = zoneAt(px, py);
    travel = 0;
    heldEar = zone;
    earSince = now;
    if (!again) {
      learned = false;
      petAt = purrAt = now;
      if (zone == Zone::EarL || zone == Zone::EarR)
        joint[zone == Zone::EarL ? EarL : EarR].v += 380;
      else
        joint[Nod].v -= 60;
    }
    return !again;
  }
  void stroke(int px, int py) {
    const int step = std::abs(px - x) + std::abs(py - y);
    moveX += px - x;
    moveY += py - y;
    x = px;
    y = py;
    zone = zoneAt(px, py);
    if (!onHim(zone))
      return;
    travel += step;
    love = std::min(1.15f, love + step / 1500.f);
    tickle = std::min(1.f, tickle + step / 90.f);
  }
  void release(uint32_t now) {
    if (play != Play::Pet)
      return;
    const bool poke = now - petAt < 260 && travel < 25;
    petted = true;
    releasedAt = now;
    afterglow = uint32_t(love * 1700);
    if (asleep)
      perform(waking(), now);
    else if (mood == Mood::Need)
      perform(act::thanks, now);
    else if (mood == Mood::Failed)
      perform(act::comfort, now);
    else if (poke)
      perform(zone == Zone::EarL   ? act::earL
              : zone == Zone::EarR ? act::earR
              : zone == Zone::Body ? either(act::chuckle, act::giggle)
                                   : act::boop,
              now);
    else
      perform(love < .3f ? act::more : love < .75f ? act::glow : either(act::smitten, act::bliss), now);
    asleep = false;
  }
  // True when the next soft pulse is due. He purrs faster as he melts.
  bool purr(uint32_t now) {
    const bool touching = play == Play::Pet && onHim(zone) && now - petAt > 300;
    if (play != Play::Pet && (play != Play::Act || now - releasedAt >= afterglow))
      afterglow = 0;
    if ((!touching && !(play == Play::Act && afterglow)) || now - purrAt < 780 - 240 * std::min(1.f, love))
      return false;
    purrAt = now;
    return true;
  }
  int stage() const { return love < .3f ? 0 : love < .6f ? 1 : love < .9f ? 2 : 3; }

private:
  // ---- Scenes ----

  int roll(int sides) {
    dice = dice * 1664525u + 1013904223u;
    return int((dice >> 16) % unsigned(sides));
  }
  template <int N> const Act *another(const Act (&acts)[N]) {
    sceneIndex = sceneIndex < 0 || sceneIndex >= N ? roll(N)
                 : N > 1                            ? (sceneIndex + 1 + roll(N - 1)) % N
                                                    : 0;
    return acts + sceneIndex;
  }
  void open(const Act *next, uint32_t now, uint32_t length = 0) {
    scene = next;
    sceneAt = now;
    sceneLength = length ? length : next->length();
    beat = nullptr;
  }
  void amuse(uint32_t now) {
    const int phase = int(day.phase(now)), count = std::size(act::life);
    auto weight = [&](int i) {
      const int base = act::life[i].rich && !cast.rich() ? 0 : act::life[i].weight[phase];
      return i == lastIdea                                ? 0
             : i == act::munching && day.meal(now)        ? base * 4
             : i == act::snowfall && !day.snowing(now)    ? 0
                                                          : base;
    };
    int total = 0;
    for (int i = 0; i < count; ++i)
      total += weight(i);
    int pick = roll(total), i = 0;
    while (pick >= weight(i))
      pick -= weight(i++);
    lastIdea = i;
    open(&act::life[i].act, now);
    line = act::life[i].line;
    if (visited())
      guestSide = roll(2) ? 1 : -1;
  }
  bool visited() const { return scene == &act::life[act::guest].act; }
  bool eating() const { return scene == &act::life[act::munching].act; }
  void advance(uint32_t now) {
    line = Say::Nothing;
    switch (mood) {
    case Mood::Home:
    case Mood::Happy:
      if (visited() && play == Play::Mood) {
        perform(act::sneeze, now);
        line = Say::Sneeze;
        open(&act::rest, now, act::sneeze.length() + 2000);
        still = true;
        break;
      }
      still = !still;
      if (still)
        open(&act::rest, now, 2600 + roll(5200));
      else
        amuse(now);
      break;
    case Mood::Working:
      // During a long job he also gets hungry or needs a stretch.
      if (roll(4) == 0)
        amuse(now);
      else
        open(another(act::thinking), now);
      break;
    case Mood::Sleep:
      open(cast.rich() ? another(act::curled) : another(act::sleeping), now);
      break;
    case Mood::Need:
      open(act::plead, now);
      break;
    case Mood::Failed:
      open(act::sulk, now);
      break;
    case Mood::Voice:
      open(cast.rich() ? act::hark : act::listen, now);
      break;
    case Mood::Busy:
      open(act::scribe, now);
      break;
    }
  }
  // Pick the mood up again from its calm part after a touch or a turn.
  void resume(uint32_t now) {
    play = Play::Mood;
    still = false;
    sceneIndex = -1;
    if (mood == Mood::Sleep)
      open(&falling(), now);
    else if (intro)
      open(intro, now);
    else
      advance(now);
  }
  void change(Mood next, uint32_t now) {
    const bool woke = mood == Mood::Sleep;
    mood = next;
    line = Say::Nothing;
    sceneIndex = -1;
    still = false;
    const bool urgent = next == Mood::Need || next == Mood::Voice;
    if (next == Mood::Voice || (urgent && play != Play::Pet) ||
        (play == Play::Act && (next == Mood::Failed || next == Mood::Happy)))
      play = Play::Mood;
    intro = next == Mood::Need     ? &act::summon
            : next == Mood::Happy  ? &act::party
            : next == Mood::Failed ? &act::slump
            : next == Mood::Sleep  ? &falling()
                                   : nullptr;
    if (intro)
      open(intro, now);
    else
      advance(now);
    if (next == Mood::Voice)
      joint[EarL].v = joint[EarR].v = 200;
    if (woke && play == Play::Mood && (next == Mood::Home || next == Mood::Working))
      perform(waking(), now);
    asleep = play == Play::Pet && (asleep || woke);
  }
  static const Beat *at(const Act &act, uint32_t t) {
    for (int i = 0; i < act.count; ++i) {
      if (t < act.beats[i].ms)
        return act.beats + i;
      t -= act.beats[i].ms;
    }
    return nullptr;
  }

  // ---- Acting ----

  int follow(const Beat *next, float *goal, uint32_t now) {
    if (next != beat) {
      beat = next;
      if (beat->jump) {
        jump = beat->jump;
        jumpAt = now;
        landing = false;
        joint[Rise].v += 60;
      }
    }
    const std::pair<Joint, int8_t> targets[] = {
        {Tilt, beat->tilt}, {HeadX, beat->side}, {Nod, beat->nod},     {EarL, beat->earL},  {EarR, beat->earR},
        {Sway, beat->sway}, {Rise, beat->rise},  {FootL, beat->footL}, {FootR, beat->footR}};
    for (auto [which, angle] : targets)
      goal[which] = angle;
    return beat->pose;
  }

  int petting(float *goal, uint32_t now, float dt) {
    const uint32_t t = now - petAt;
    const bool on = onHim(zone);
    const float reach = std::clamp((x - 180) / 70.f, -1.3f, 1.3f), s = t * .001f;
    if (on)
      love = std::min(1.15f, love + dt * .15f);
    const float melt = std::min(1.f, love);
    goal[Sway] = reach * 3;
    goal[Tilt] = reach * 5 + 2.5f * melt * std::sin(s * 3.1f);
    goal[HeadX] = reach * 2;
    goal[Rise] = 1 + 3 * melt + std::sin(s * 6.2f) * melt;

    if (asleep) {
      // Stroked in his sleep he only smiles and leans in.
      goal[Nod] = -3;
      goal[EarL] = goal[EarR] = -8 + 6 * std::sin(s * 2.4f);
      return cast.rich() ? 78 + (t % 5200 > 3600) : t % 5200 > 3600 ? 54 : 55;
    }
    if (!on) {
      goal[EarL] = goal[EarR] = 8;
      return gaze(x, y);
    }
    if (zone == Zone::Body) {
      const float wiggle = std::sin(s * 24) * tickle;
      goal[ArmL] = 3 + 5 * wiggle;
      goal[ArmR] = 3 - 5 * wiggle;
      goal[Sway] += 5 * wiggle;
      goal[Tilt] -= 4 * wiggle;
      goal[EarL] = 6 + 10 * wiggle;
      goal[EarR] = 6 - 10 * wiggle;
      goal[FootL] = tickle > .3f && wiggle > 0 ? 4 : 0;
      goal[FootR] = tickle > .3f && wiggle < 0 ? 4 : 0;
      return t < 170 ? 4 : t < 420 ? 65 : tickle > .2f && cast.rich() ? 86 : t % 3400 < 2300 ? 55 : 54;
    }
    if (zone == Zone::EarL || zone == Zone::EarR) {
      const bool left = zone == Zone::EarL;
      if (!learned && now - earSince >= 900) {
        earBias = std::clamp(earBias + (left ? -1 : 1), -4, 4);
        learned = true;
      }
      if ((left ? -earBias : earBias) >= 2) {
        goal[HeadX] += left ? -3 : 3;
        goal[left ? ArmL : ArmR] = 6;
        goal[left ? FootL : FootR] = t % 400 < 200 ? 5 : 0;
      }
      // The held ear follows the fingertip up and down.
      goal[left ? EarL : EarR] = std::clamp((140 - y) * .5f, -10.f, 20.f);
      goal[left ? EarR : EarL] = t < 260 ? 0 : 8 - 14 * melt;
      goal[Nod] = -1 - 2 * melt;
      thump(goal, t);
      // Both ears are drawn in this pose, so the flick shows.
      if (t < 260)
        return t < 120 ? 2 : 0;
      if (love < .22f)
        return left ? 52 : 53;
      return left || t % 3600 > 2400 ? 55 : 54;
    }
    // Head: a glance up at the hand, heavy lids, then he pushes up into it.
    goal[Nod] = t < 260 ? -4 : 1 + 2 * std::sin(s * 3.1f + 1);
    goal[EarL] = t < 260 ? 16 : -4 - 7 * melt + 6 * melt * std::sin(s * 5.2f);
    goal[EarR] = t < 260 ? 16 : -4 - 7 * melt + 6 * melt * std::sin(s * 5.2f + 2.2f);
    thump(goal, t);
    if (t < 280)
      return gaze(180 + (x - 180) / 3, 60);
    if (t < 560)
      return 1;
    if (love < .22f)
      return 2;
    if (love > 1 && cast.rich() && t % 5200 > 3000)
      return 87;
    return love > .5f && t % 4200 > 2600 ? 54 : 55;
  }
  // The sweet spot: one foot drums on its own in short bursts.
  void thump(float *goal, uint32_t t) const {
    if (love > .55f && t % 1700 < 800)
      goal[FootR] = t % 160 < 80 ? 6 : 0;
  }

  int running(float *goal, uint32_t now, unsigned ms) {
    const int frame = (sign > 0 ? 6 : 14) + int(stride) % 8;
    const float speed = std::min(1.f, .4f + .12f * std::abs(spin));
    goal[Sway] = std::clamp(1.1f * spin, -8.f, 8.f);
    goal[Tilt] = std::clamp(.7f * spin, -6.f, 6.f);
    goal[Nod] = 1.6f * std::sin(stride * 1.5708f);
    goal[Rise] = 2 * std::sin(stride * 1.5708f + .8f);
    stride += speed * ms / 50;
    spin *= std::pow(.85f, ms / 50.f);
    if (std::abs(spin) < .15f) {
      if (peak > 5 && (!dizzyBefore || now - dizzyAt > 20000)) {
        dizzyAt = now;
        dizzyBefore = true;
        perform(act::reel, now);
      } else {
        perform(sign > 0 ? act::arriveRight : act::arriveLeft, now);
      }
    }
    return frame;
  }

  // A small visitor circles him, lands on his nose for a moment and leaves again.
  int flutter(Pose &pose, float *goal, uint32_t now) {
    const float t = (now - sceneAt) / 9000.f, side = guestSide;
    float gx, gy;
    int frame;
    if (t < .7f) {
      const float u = t / .7f, near = 1 - u;
      gx = 180 + side * (150 * std::cos(u * 7.5f) * (.25f + .75f * near) * (u < .92f ? 1 : (1 - u) * 12));
      gy = 128 - 62 * std::sin(u * 3.14159f) * std::sin(u * 9 + 1) - 10 * near;
      frame = u > .93f ? 3 : gaze(int(gx), int(gy) + 40);
      goal[Tilt] = std::clamp((gx - 180) / 36, -4.f, 4.f);
      goal[Nod] = std::clamp((150 - gy) / 26, -3.f, 3.f);
      goal[EarL] = goal[EarR] = 8;
    } else if (t < .86f) {
      gx = 180;
      gy = 128;
      frame = 3;
      goal[Nod] = 1.5f * std::sin((t - .7f) * 90);
      goal[EarL] = goal[EarR] = 14;
    } else {
      const float u = (t - .86f) / .14f;
      gx = 180 - side * 150 * u;
      gy = 128 - 100 * u + 12 * std::sin(u * 12);
      frame = u < .3f ? 0 : gaze(int(gx), int(gy) + 40);
      goal[Tilt] = -side * 4 * u;
    }
    const Phase phase = day.phase(now);
    pose.guest.kind = day.season == Winter                          ? Guest::Flake
                      : phase == Phase::Night || phase == Phase::Evening ? Guest::Firefly
                      : day.season == Autumn                        ? Guest::Leaf
                                                                    : Guest::Butterfly;
    pose.guest.x = std::lround(gx);
    pose.guest.y = std::lround(gy + (t < .7f || t > .86f ? 3 * std::sin(swing(now, .012f)) : 0));
    pose.guest.wing = t >= .7f && t < .86f ? now / 300 % 2 * 3 : now / 70 % 4;
    return frame;
  }

  // Speaking. The computer says how loud every moment is, and the mouth follows a little calmer.
  int talking(float *goal, uint32_t now, int loud) {
    goal[Tilt] = 2.6f * std::sin(swing(now, .0013f)) + 1.2f * std::sin(swing(now, .0029f));
    goal[HeadX] = 1.2f * std::sin(swing(now, .0009f));
    goal[Nod] = loud * .32f - .8f;
    goal[Rise] = loud * .18f;
    goal[EarL] = goal[EarR] = 3 + loud * .6f;
    goal[Sway] = 1.6f * std::sin(swing(now, .0007f));
    if (now - mouthAt >= 75) {
      mouthAt = now;
      const int next = loud < 1 ? 0 : loud < 3 ? 73 : loud < 6 ? 74 : 75;
      mouth = next == mouth && next > 73 ? 76 : next; // A long sound gets rounder.
    }
    return mouth;
  }
  int blink(int frame, uint32_t now) {
    if (frame != 0)
      return frame;
    const int32_t t = now - blinkAt;
    if (t < 0)
      return 0;
    const bool twice = blinkAt % 4 == 1;
    const int phase = twice && t >= 330 ? t - 330 : t;
    if (phase >= 220) {
      if (!twice || t >= 550)
        blinkAt = now + 1700 + roll(3300);
      return 0;
    }
    if (cast.rich() && (phase < 35 || phase >= 185))
      return 77;
    return phase < 70 ? 1 : phase < 150 ? 2 : 1;
  }

  // How far the airborne drawings already float above the ground.
  static int stand() { return cast.anatomy[0].top + 2; }
  static int drop(int pose) { return pose >= 27 && pose <= 29 ? 200 - cast.anatomy[pose].bottom : 0; }

  // Height follows gravity. The drawn airborne poses are aligned to it by the crown.
  float airborne(int &frame, uint32_t now) {
    if (!jump)
      return 0;
    const float flight = 1700 * std::sqrt(jump / 578.f), t = (now - jumpAt) / flight;
    if (t < 1) {
      frame = t < .2f ? 27 : t < .74f ? 28 : 29;
      return std::max(.5f, 4 * jump * t * (1 - t));
    }
    if (!landing) {
      landing = true;
      joint[Rise].v -= 150;
      joint[Nod].v -= 70;
      joint[EarL].v += 220;
      joint[EarR].v += 220;
    }
    if (now - jumpAt < flight + 130)
      frame = 30;
    else
      jump = 0;
    return 0;
  }

  void emit(Spark::Kind kind, int px, int py, uint32_t now) {
    live[nextSpark] = {kind, px, py, now};
    nextSpark = (nextSpark + 1) % Pose::sparkles;
    sparkAt = now;
  }
  void sparkle(Pose &pose, uint32_t now) {
    const bool glowing = play == Play::Act && (act == &act::bliss || act == &act::glow || act == &act::smitten);
    if ((play == Play::Pet && onHim(zone) && love > .3f) || glowing) {
      if (now - sparkAt > 950 - 380 * std::min(1.f, love)) {
        // Beside him, clear of the hand.
        emit(Spark::Heart, 180 + sparkSide * (78 + roll(14)), 128 - roll(26), now);
        sparkSide = -sparkSide;
      }
    } else if (play == Play::Mood && mood == Mood::Sleep && scene != &falling() &&
               now - sparkAt > 1700) {
      emit(Spark::Zed, 236, 60 + cast.anatomy[lastPose].top * 9 / 8, now);
    }
    for (int i = 0; i < Pose::sparkles; ++i) {
      Live &one = live[i];
      const bool heart = one.kind == Spark::Heart;
      const float t = (now - one.born) / (heart ? 1700.f : 3600.f);
      if (one.kind == Spark::None || t >= 1) {
        one.kind = Spark::None;
        continue;
      }
      Spark &s = pose.spark[i];
      s.kind = one.kind;
      s.x = one.x + std::lround(heart ? 5 * std::sin(t * 7 + i) : 26 * t + 3 * std::sin(t * 9));
      s.y = one.y - std::lround((heart ? 44 : 38) * t);
      s.size = heart ? std::lround(3 + 6 * std::sin(std::min(1.f, t * 5) * 1.5708f))
                     : std::lround(3 + 3 * t);
      s.glow = t < .55f ? 16 : std::max(2, int(16 * (1 - t) / .45f));
    }
  }

public:
  // level: how loud it is around him. voice: how loud he speaks himself, or -1.
  Pose tick(uint32_t now, Mood next, int level = 0, int voice = -1) {
    const unsigned ms = std::min<uint32_t>(100, now - previous);
    const float dt = ms * .001f;
    previous = now;
    if (!scene)
      open(&act::rest, now, 1800);
    if (next != mood)
      change(next, now);

    Pose pose;
    float goal[Joints] = {};
    int frame = 0;
    const Beat *step = nullptr;
    if (play == Play::Run) {
      frame = running(goal, now, ms);
    } else if (voice >= 0 && cast.rich() && play != Play::Pet) {
      frame = talking(goal, now, voice);
    } else if (play == Play::Pet) {
      if (zone != heldEar) {
        heldEar = zone;
        earSince = now;
      }
      frame = petting(goal, now, dt);
    } else if (play == Play::Look) {
      frame = gaze(x, y);
      goal[Tilt] = std::clamp((x - 180) / 40.f, -4.f, 4.f);
      goal[Nod] = std::clamp((180 - y) / 50.f, -3.f, 3.f);
      goal[EarL] = goal[EarR] = 10;
    } else {
      if (play == Play::Act && !(step = at(*act, now - actAt)))
        resume(now);
      if (!step) {
        if (now - sceneAt >= sceneLength)
          advance(now);
        step = at(*scene, now - sceneAt);
        intro = nullptr;
      }
      if (!step)
        step = at(*scene, 0);
      if (play == Play::Mood && visited()) {
        frame = flutter(pose, goal, now);
        beat = step;
      } else {
        frame = follow(step, goal, now);
      }
      if (play == Play::Mood && eating())
        for (const uint16_t gone : act::bites)
          pose.snack += now - sceneAt < gone;
    }
    if (play == Play::Mood && scene == &act::rest && std::abs(earBias) >= 2) {
      const uint32_t t = now - sceneAt;
      if (t >= 450 && t < 1420) {
        const bool left = earBias < 0;
        goal[Tilt] = left ? -6 : 6;
        goal[HeadX] = left ? -3 : 3;
        goal[left ? EarL : EarR] = t < 650 || (t >= 840 && t < 1070) ? 20 : 6;
        goal[left ? ArmL : ArmR] = 4;
      }
    }
    if (play != Play::Pet) {
      const float swing = std::clamp(joint[Sway].v * .09f, -3.f, 3.f);
      goal[ArmL] += swing + std::abs(joint[Rise].v) * .045f;
      goal[ArmR] += -swing + std::abs(joint[Rise].v) * .045f;
    }
    if (play != Play::Pet)
      love = std::max(0.f, love - dt * .07f);
    tickle *= std::pow(.12f, dt);

    // The tail tells how he feels.
    const float wag = mood == Mood::Sleep ? .4f : 2.2f + 7 * std::min(1.f, love) + (mood == Mood::Need || mood == Mood::Happy ? 4 : 0);
    goal[Tail] += wag * std::sin(swing(now, wag > 5 ? .012f : .0024f)) - std::clamp(joint[Sway].v * .12f, -7.f, 7.f);

    const bool sleeping = mood == Mood::Sleep && play == Play::Mood && scene != &falling();
    if (sleeping) {
      goal[Rise] += 2.4f * std::sin(swing(now, .0013f));
      goal[Chest] = 4 * std::sin(swing(now, .0013f));
    } else if (play != Play::Run) {
      goal[Rise] += .7f * std::sin(swing(now, .0021f));
      goal[Chest] = 2.2f * std::sin(swing(now, .0021f));
    }
    if (mood == Mood::Voice && play == Play::Mood) {
      goal[EarL] += level * .9f;
      goal[EarR] += level * .9f;
      goal[Rise] += level * .2f;
    }
    if (play == Play::Mood || play == Play::Act)
      frame = blink(frame, now);
    else
      jump = 0;
    const float height = airborne(frame, now);
    const bool air = height > 0;

    // A new drawing starts where the previous crown was and settles into place.
    const Anatomy &a = cast.anatomy[lastPose], &b = cast.anatomy[frame];
    auto crown = [](const Anatomy &p, int pose, bool up) {
      return up ? stand() : p.top + drop(pose);
    };
    if (frame != lastPose || air != lastAir) {
      carryX = std::clamp(carryX + a.cap - b.cap, -12.f, 12.f);
      carryY = std::clamp(carryY + crown(b, frame, air) - crown(a, lastPose, lastAir), -14.f, 14.f);
    }
    lastPose = frame;
    lastAir = air;
    const float settle = std::exp(-dt / .07f);
    carryX *= settle;
    carryY *= settle;

    // Ears trail behind whatever the head just did.
    const float climb = joint[Rise].v + joint[Nod].v, swing = joint[Sway].v + joint[Tilt].v * 1.4f;
    goal[EarL] += std::clamp(swing * .10f - climb * .12f, -10.f, 10.f);
    goal[EarR] += std::clamp(-swing * .10f - climb * .12f, -10.f, 10.f);
    // Short beats and tickling need tighter springs, or a head shake would average out to nothing.
    const float snap = step ? std::clamp(190.f / beat->ms, 1.f, 2.4f)
                       : play == Play::Pet && zone == Zone::Body ? 2.2f
                                                                 : 1.f;
    const float pull = dt > 0 ? .05f / dt : 0;
    const float tugX = std::clamp(moveX * pull, -6.f, 6.f), tugY = std::clamp(moveY * pull, -6.f, 6.f);
    moveX = moveY = 0;
    for (unsigned left = ms; left;) {
      const unsigned slice = std::min(left, 10u);
      for (int i = 0; i < Joints; ++i)
        joint[i].advance(goal[i], feel[i].stiffness * snap * snap, feel[i].damping * snap,
                         slice * .001f);
      dragX.advance(play == Play::Pet ? tugX : 0, 170, 12, slice * .001f);
      dragY.advance(play == Play::Pet ? tugY + 1.5f : 0, 170, 12, slice * .001f);
      bobX.advance(-swing * .16f, 130, 6, slice * .001f);
      bobY.advance(climb * .10f - (air ? 5 : 0), 150, 7, slice * .001f);
      left -= slice;
    }

    pose.index = frame;
    auto fixed = [](float value, float limit) {
      return int16_t(std::lround(std::clamp(value, -limit, limit) * Pose::one));
    };
    for (int i = 0; i < Joints; ++i)
      pose.joint[i] = fixed(joint[i].x, 26);
    pose.joint[Sway] = fixed(joint[Sway].x + carryX, 16);
    pose.joint[Rise] = fixed(joint[Rise].x + carryY, 20);
    pose.height = int16_t(std::lround(height));
    pose.lift = fixed(air ? height - (stand() - b.top) * 1.125f : -drop(frame) * 1.125f, 60);
    pose.touchX = x;
    pose.touchY = y;
    pose.dragX = fixed(dragX.x, 6);
    pose.dragY = fixed(dragY.x, 6);
    pose.bobX = int16_t(std::lround(std::clamp(bobX.x, -9.f, 9.f)));
    pose.bobY = int16_t(std::lround(std::clamp(bobY.x, -7.f, 9.f)));
    pose.hat = day.hat(mood == Mood::Sleep, now);
    pose.confetti = play == Play::Mood && scene == &act::party && now - sceneAt < 6500;
    sparkle(pose, now);
    return pose;
  }
};
