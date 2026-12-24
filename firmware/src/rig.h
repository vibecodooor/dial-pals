#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include "cast.h"
#include "day.h"

// Joint angles in degrees, offsets in artwork pixels. Positive tilt turns the crown to the right,
// positive ears lift, and nod, rise and feet move up.
enum Joint { Tilt, HeadX, Nod, EarL, EarR, Sway, Rise, Chest, FootL, FootR, ArmL, ArmR, Tail, Joints };

struct Spark {
  enum Kind : uint8_t { None, Heart, Zed } kind = None;
  int16_t x = 0, y = 0;
  uint8_t size = 0, glow = 0;
  bool operator==(const Spark &o) const {
    return kind == o.kind && x == o.x && y == o.y && size == o.size && glow == o.glow;
  }
};

// Someone small who drops by. He follows it with his eyes.
struct Guest {
  enum Kind : uint8_t { None, Butterfly, Firefly, Leaf, Flake } kind = None;
  int16_t x = 0, y = 0;
  uint8_t wing = 0;
};

struct Pose {
  static constexpr int one = 16, sparkles = 5;
  int index = 0;
  int16_t joint[Joints] = {};
  int16_t lift = 0, height = 0; // Artwork offset and clearance above the ground.
  int16_t touchX = 0, touchY = 0, dragX = 0, dragY = 0;
  bool confetti = false;
  Spark spark[sparkles] = {};
  Guest guest;
  uint8_t snack = 0; // Bites left.
  Hat hat = Hat::None;
  int16_t bobX = 0, bobY = 0; // The bobble on the hat lags behind his head.
};

// Maps a screen pixel back to the artwork through the joint chain: feet stay planted, the torso
// bends between ankle and chin, the head pivots on the neck, and each ear pivots on its root.
// Every weight is continuous, so neighbouring stitches stay neighbours.
struct Rig {
  static constexpr float scale = 8 / 9.f, degree = .0174533f;
  const Anatomy &a;
  float j[Joints], lift, touchX, touchY, dragX, dragY, ankle, inverseTorso;
  struct Lever { // An upright ear, or a tail.
    float x = 0, y = 0, u = 0, v = 0, angle = 0; // Root, direction divided by the length, and turn.
    float wide = 0;
  } ear[2], tail;

  explicit Rig(const Pose &pose) : a(cast.anatomy[pose.index]) {
    for (int i = 0; i < Joints; ++i)
      j[i] = pose.joint[i] / float(Pose::one);
    lift = pose.lift / float(Pose::one);
    ankle = std::max(a.bottom - 28, a.chin + 16);
    const float torso = ankle - a.chin;
    inverseTorso = 1.f / torso;
    j[HeadX] = std::clamp(j[HeadX], -8.f, 8.f);
    j[Sway] = std::clamp(j[Sway], -14.f, 14.f);
    j[Chest] = std::clamp(j[Chest], -8.f, 8.f);
    j[Rise] = std::clamp(j[Rise], -.4f * torso, .4f * torso);
    j[Tilt] = std::clamp(j[Tilt], -10.f, 10.f) * degree;
    const float room = 10.5f - std::abs(j[Tilt]) * 50;
    j[Nod] = std::clamp(j[Nod], -room, room);
    const bool freeArms = a.flags & Anatomy::FreeArms, profile = a.flags & Anatomy::Profile;
    for (int arm : {ArmL, ArmR})
      j[arm] = freeArms ? std::clamp(j[arm], -2.f, 7.f) : 0;
    // In profile a hanging ear lies on the shoulder. Lifted further it would take the arm along.
    const bool upright = cast.head->ears == Cast::Ears::Upright;
    for (int i : {0, 1}) {
      float &turn = j[EarL + i];
      turn = (upright ? std::clamp(turn * .7f, -10.f, 15.f) : std::clamp(turn, -12.f, profile ? 14.f : 24.f)) *
             (profile && !upright ? .0105f : degree);
      if (upright && a.earX[i])
        ear[i] = lever(a.earX[i], a.earY[i], a.earU[i], a.earV[i], i ? -turn : turn, a.earW[i]);
    }
    if (a.tailX)
      tail = lever(a.tailX, a.tailY, a.tailU, a.tailV, std::clamp(j[Tail], -12.f, 12.f) * degree, 0);
    for (int foot : {FootL, FootR})
      j[foot] = std::clamp(j[foot], 0.f, 6.f);
    touchX = artX(pose.touchX);
    touchY = artY(pose.touchY);
    dragX = std::clamp(pose.dragX / float(Pose::one), -6.f, 6.f);
    dragY = std::clamp(pose.dragY / float(Pose::one), -6.f, 6.f);
  }
  // Where a point of the artwork is on the screen. The inverse of map().
  void place(float u, float v, float &x, float &y) const {
    x = u / scale + 71.5f;
    y = 265.5f - lift - (201.5f - v) / scale;
    for (int i = 0; i < 4; ++i) {
      float atU, atV;
      map(x, y, atU, atV);
      x += (u - atU) / scale;
      y += (v - atV) / scale;
    }
  }
  static float ease(float t) {
    t = std::clamp(t, 0.f, 1.f);
    return t * t * (3 - 2 * t);
  }
  static float artX(float x) { return (x - 71.5f) * scale - .5f; }
  float artY(float y) const { return 201.5f - (265.5f - lift - y) * scale; }
  int screenY(float v) const { return int(std::floor(265.5f - lift - (201.5f - v) / scale)); }

  void map(float x, float y, float &u, float &v) const {
    u = artX(x);
    v = artY(y);
    const float k = 1 - ((u - touchX) * (u - touchX) + (v - touchY) * (v - touchY)) * (1.f / 900);

    const float up = std::clamp((ankle - v) * inverseTorso, 0.f, 1.f);
    const float spine = ease(up), belly = 4 * up * (1 - up);
    const float sole = ease((v - ankle + 2) * (1.f / 14)), right = ease((u - a.foot + 4) / 8);
    u -= j[Sway] * spine;
    u -= (u - 96) * j[Chest] * .01f * belly;
    v += j[Rise] * spine + (j[FootL] * (1 - right) + j[FootR] * right) * sole;

    const Cast::Header &h = *cast.head;
    const float arm = j[u < 96 ? ArmL : ArmR];
    if (arm && v > h.armTop && v < h.armBottom) {
      const float hand = ease((std::abs(u - 96) - h.armOut) * (1.f / 17)) * ease((v - h.armTop) * (1.f / 27)) *
                         ease((h.armBottom - v) * (1.f / 18));
      u -= (u < 96 ? -arm : arm) * hand;
      v += .65f * arm * hand;
    }
    if (tail.angle)
      wag(u, v);

    const float head = ease((a.chin + 24 - v) * (1.f / 28)), dx = u - 96, dy = v - a.chin;
    u += head * (j[Tilt] * dy - j[HeadX]);
    v += head * (j[Nod] - j[Tilt] * dx);

    if (h.ears == Cast::Ears::Upright) {
      for (const Lever &e : ear)
        if (e.angle)
          perk(e, u, v);
    } else if (a.earX[0] && u < a.earX[0]) {
      dangle(j[EarL], a.earX[0] - u, a.earY[0], a.earW[0], 1, u, v);
    } else if (a.earX[1] && u > a.earX[1]) {
      dangle(j[EarR], u - a.earX[1], a.earY[1], a.earW[1], -1, u, v);
    }
    if (k > 0) {
      u -= dragX * k * k;
      v -= dragY * k * k;
    }
  }

private:
  static Lever lever(float x, float y, float u, float v, float angle, float wide) {
    const float inverse = 1 / std::max(1.f, u * u + v * v);
    return {x, y, u * inverse, v * inverse, angle, wide > 0 ? std::sqrt(u * u + v * v) / wide : 0};
  }
  static void turn(float angle, float dx, float dy, float &u, float &v) {
    const float cosine = 1 - angle * angle * .5f;
    u += dx * (cosine - 1) + dy * angle;
    v += dy * (cosine - 1) - dx * angle;
  }
  // An upright ear turns around its root. Fur between the ears stays where it is.
  static void perk(const Lever &e, float &u, float &v) {
    const float dx = u - e.x, dy = v - e.y, along = dx * e.u + dy * e.v;
    if (along <= -.15f)
      return;
    const float across = std::abs(dx * e.v - dy * e.u) * e.wide;
    if (across < 2.7f) // The skin around it follows softly, so that no fur folds.
      turn(e.angle * ease((along + .15f) * 1.4f) * ease((2.7f - across) * .55f), dx, dy, u, v);
  }
  // The tail swings where it shows. Near the cheek above it stays behind him.
  void wag(float &u, float &v) const {
    const float side = tail.u < 0 ? -1 : 1, out = (u - tail.x) * side;
    if (out <= 0)
      return;
    const float tip = tail.y + a.tailV;
    turn(tail.angle * ease(out * (1.f / 22)) * ease((v - tip + 8) * (1.f / 26)), u - tail.x, v - tail.y, u, v);
  }
  // A lifted ear leaves empty space behind. The arm under it holds still.
  static void dangle(float angle, float out, int root, int gap, int side, float &u, float &v) {
    const float hang = ease((v - root + 18) * (1.f / 18)), above = ease((gap + 12 - v) * (1.f / 14));
    const float raise = angle * out * hang;
    const float swing = angle * (v - root) * hang * ease((gap + 12 - v) * (1.f / 24)) * ease(out * (1.f / 12));
    u += side * std::min(swing, std::max(0.f, out - 4)); // Stop short of the cheek.
    v = raise > 0 ? std::min(v + raise, std::max(v, float(gap))) : v + raise * above;
  }
};
