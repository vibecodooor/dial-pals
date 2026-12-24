#pragma once
#include <cstdint>
#include <cstdlib>
#include "cast.h"

// Touch regions, padded for a fingertip.
enum class Zone { Open, Head, EarL, EarR, Body, Voice, Icon, Text, Choice, FriendA, FriendB, FriendC };
enum class Layer { Scene, Page, Listening };

// Where the little helpers stand.
constexpr int helperX[] = {274, 86, 315}, helperY[] = {272, 272, 266};

inline Zone zoneAt(int x, int y, Layer layer = Layer::Scene, int helpers = 0) {
  const bool voice = y >= 311 && std::abs(x - 180) <= 42; // Hardly larger than the button, because fingers turn the knob here.
  if (layer != Layer::Scene)
    return voice ? Zone::Voice : y >= 270 && y < 313 ? Zone::Choice : y < 78 && std::abs(x - 180) < 62 ? Zone::Icon : Zone::Text;
  if (y >= 288)
    return voice ? Zone::Voice : Zone::Open;
  int nearest = -1;
  for (int i = 0; i < helpers && y >= 214; ++i)
    if (const int beside = std::abs(x - helperX[i]); beside < 34 && (nearest < 0 || beside < std::abs(x - helperX[nearest])))
      nearest = i;
  if (nearest >= 0)
    return Zone(int(Zone::FriendA) + nearest);
  const Cast::Header &h = *cast.head;
  const int beside = std::abs(x - h.headX);
  if (y >= h.earTop && y <= h.earBottom && beside >= h.earInner && beside <= h.earOuter)
    return x < h.headX ? Zone::EarL : Zone::EarR;
  const float dx = float(x - h.headX) / h.headRX, dy = float(y - h.headY) / h.headRY;
  if (dx * dx + dy * dy <= 1)
    return Zone::Head;
  return std::abs(x - 180) <= h.bodyHalf && y >= h.bodyTop && y <= h.bodyBottom ? Zone::Body : Zone::Open;
}
inline bool onHim(Zone z) { return z == Zone::Head || z == Zone::EarL || z == Zone::EarR || z == Zone::Body; }

enum class Action { None, Tap, Talk, Cancel, Pet, Release, Confirm, Dismiss, Aloud, Next, Back, Swap, Friend };

// The first contact decides what a touch may become. On him it is petting. On a page a short touch
// presses what is under it, a stroke up or down turns the leaf and a stroke sideways throws it away.
// While he listens every touch ends the recording, however long or shaky. Only far sideways throws it away.
struct Gesture {
  enum Phase { Up, Pressed, Dragging, Petting, Sliding, Ignored } phase = Up;
  Zone origin = Zone::Open;
  Layer layer = Layer::Scene;
  int x = 0, y = 0, slid = 0, helpers = 0; // How many helpers are there to be touched.
  uint32_t since = 0, stroked = 0, turned = 0;
  bool soothed = false;
  static constexpr unsigned press = 900, relanding = 400, swap = 1100, grip = 700;
  static constexpr int start = 18, throwAway = 64;

  // Whatever finger is down now was not meant for what has just appeared.
  void enter(Layer next) {
    if (next != layer && phase != Up)
      phase = Ignored;
    layer = next;
  }

  Action update(uint32_t now, bool down, int px, int py, int clicks) {
    const auto before = phase;
    if (clicks)
      turned = now;
    if (!down) {
      phase = Up;
      if (before == Petting) {
        soothed = true;
        stroked = now;
        return Action::Release;
      }
      if (before == Sliding && std::abs(slid) > throwAway)
        return layer == Layer::Listening ? Action::Cancel : Action::Dismiss;
      if (layer == Layer::Listening)
        return before == Up || before == Ignored ? Action::None : Action::Talk;
      return before == Pressed && !clicks && now - since < press ? tapped() : Action::None;
    }
    const Zone zone = zoneAt(px, py, layer, helpers);
    if (phase == Up) {
      since = now;
      x = px, y = py, slid = 0;
      origin = zone;
      phase = Pressed;
      // A finger that lifts between strokes often lands beside him.
      const bool again = soothed && now - stroked < relanding && layer == Layer::Scene;
      soothed = false;
      if (!clicks && (again || onHim(zone))) {
        phase = Petting;
        return Action::Pet;
      }
    }
    if (clicks && layer != Layer::Listening) {
      phase = Ignored;
      return before == Petting ? Action::Release : Action::None;
    }
    const int dx = px - x, dy = py - y;
    if (phase == Pressed && dx * dx + dy * dy > start * start) {
      phase = Dragging;
      if (layer != Layer::Scene) {
        phase = std::abs(dx) > std::abs(dy) ? Sliding : layer == Layer::Listening ? Dragging : Ignored;
        if (phase == Ignored && layer == Layer::Page)
          return dy < 0 ? Action::Next : Action::Back;
      }
    }
    if (phase == Pressed && origin == Zone::Open && now - since >= swap) {
      phase = Ignored; // A long press beside him calls somebody else.
      return Action::Swap;
    }
    if (phase == Sliding)
      slid = dx;
    if (phase == Dragging && onHim(zone)) {
      phase = Petting;
      return Action::Pet;
    }
    return Action::None;
  }

private:
  Action tapped() const {
    switch (origin) {
    case Zone::Voice: return turned && since - turned < grip ? Action::None : Action::Talk; // Fingers that turn the knob touch the edge.
    case Zone::Choice: return Action::Confirm;
    case Zone::Icon: return Action::Aloud;
    case Zone::Text: return Action::Next;
    case Zone::FriendA:
    case Zone::FriendB:
    case Zone::FriendC: return Action::Friend;
    default: return Action::Tap;
    }
  }
};
