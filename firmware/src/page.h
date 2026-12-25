#pragma once
#include "glass.h"
#include "ink.h"
#include "layout.h"
#include "motion.h"
#include "text.h"

// A page of text on a sheet of glass that fills the screen. He shrinks into the bubble at the top
// and keeps reacting there. The glass grows out of him and folds back into him.
struct Page {
  using Spring = Motion::Spring;
  enum class Kind : uint8_t { Read, Choose, Listen };
  static constexpr uint32_t grace = 400; // A touch this soon after a new page was not meant for it.
  static constexpr uint32_t patience = 1500; // From then on a cross offers to give up waiting. A second tap on stop comes sooner.
  static constexpr int iconY = Glass::bubbleY, iconR = Glass::bubbleR, choiceY = 292, choiceR = 18, talkY = 333, talkR = 18;
  static constexpr int bars = 25;
  static constexpr uint16_t ink = Face::rgb(0x0b1430);

  Face &face;
  Glass glass;
  Layout layout;
  Ink title, choice, body;
  int choiceWidth = 0;
  unsigned written = 0; // Counts everything that was written, so that old writing is never kept.
  Kind kind = Kind::Read;
  bool open = false, settled = false, held = false, strong = false, aloud = false, speaking = false, follow = true;
  bool waiting = false; // The recording has ended and the computer is still finding the words.
  int id = 0, leaf = 0, count = 0, index = 0;
  uint32_t since = 0, turnedAt = 0, last = 0, heardAt = 0;
  int way = 0;
  Spring grow, slide, wide{60, 0};
  float finger = 0;
  uint32_t accent = Face::mint;
  uint8_t wave[bars] = {};
  char shown[Texts::longest + 1] = "";

  explicit Page(Face &f) : face(f), glass(f) {}

  bool visible() const { return open || moving || grow.x > .01f; }
  // Which page of the computer somebody can see and answer, or 0.
  int seen() const { return open && !waiting && kind != Kind::Listen ? id : 0; }
  bool accepts(uint32_t pressed) const { return open && int32_t(pressed - since) >= int32_t(grace); }

  // ---- What it says ----

  static constexpr int titleY = 76;
  int label(Ink &ink, const char *text, int y, int room) {
    ++written;
    return ink.label(text, y, room);
  }
  void turnTo(int next, int direction, uint32_t now) {
    leaf = std::clamp(next, 0, layout.count - 1);
    layout.open(shown, leaf);
    body.clear(180 - Ink::width / 2, layout.top - 2, Ink::height);
    ++written;
    for (int i = 0; i < layout.used; ++i) {
      const auto &l = layout.line[i];
      body.line(*layout.type->font, shown + l.from, l.size, l.y + (layout.type->pitch - layout.type->font->high) / 2);
    }
    way = direction;
    turnedAt = now;
  }
  bool flip(int direction, uint32_t now) {
    if (leaf + direction < 0 || leaf + direction >= layout.count)
      return false;
    turnTo(leaf + direction, direction, now);
    return true;
  }
  void write(const char *text, uint32_t now, bool calm) {
    if (*shown && !strcmp(shown, text))
      return;
    snprintf(shown, sizeof(shown), "%s", text);
    layout.set(shown);
    turnTo(calm ? layout.count - 1 : 0, calm ? 0 : 1, now);
  }
  // Returns true when this is a new page and not just another choice on the same one.
  bool show(int next, Kind as, const Texts &texts, uint32_t now) {
    const bool fresh = !open || next != id || kind == Kind::Listen;
    id = next;
    kind = as;
    if (fresh) {
      *shown = 0;
      begin(now);
    }
    label(title, texts.get('t'), titleY, 210);
    choiceWidth = label(choice, texts.get('c'), choiceY - 10, 190);
    write(texts.get('b'), now, false);
    return fresh;
  }
  void listen(const char *headline, uint32_t now) {
    kind = Kind::Listen;
    *shown = 0;
    memset(wave, 0, sizeof(wave));
    begin(now);
    label(title, headline, titleY, 210);
    write(tell(Say::GoAhead), now, true);
  }
  // What was understood so far stays. Without any words the page says that he has heard something.
  void wait(uint32_t now) {
    label(title, tell(Say::Moment), titleY, 210);
    if (!strcmp(shown, tell(Say::GoAhead)))
      write(tell(Say::GotIt), now, true);
    waiting = true;
    since = now;
  }
  bool tiring(uint32_t now) const { return waiting && now - since >= patience; }
  void begin(uint32_t now) {
    follow = true;
    waiting = false;
    if (!open)
      last = now;
    open = true;
    settled = false;
    since = now;
    finger = 0;
    held = false;
  }
  void hide() {
    open = held = false;
    settled = false;
  }

  // ---- Drawing ----

  // Where a part was painted in this frame.
  using Area = Glass::Area;
  static constexpr Area iconArea{118, 0, 242, 75}, titleArea{50, 76, 310, 95},
      bodyArea{14, 96, 348, 271}, choiceArea{54, 272, 306, 312},
      talkArea{158, 312, 202, 354};

  // One pose of him at any size. Four looks at the drawing for every pixel keep the fur calm, two
  // are enough while he flies. Where a look misses him the scene shines through.
  struct Small {
    float x, y, scale, middle, round, turn, cheek = 0;
  };
  template <int Looks> HOT void shrink(const Small &at, int left, int right, int from, int end) {
    const float detail = cast.head->detail / 256.f, box = detail / at.scale;
    const float cs = std::cos(at.turn) * box, sn = std::sin(at.turn) * box;
    const int32_t du = cs * 65536, dv = -sn * 65536, half = box * 16384;
    const unsigned wide = face.wide, high = face.high;
    constexpr int share = Looks == 4 ? 2 : 1;
    for (int j = from; j < end; ++j) {
      const float dy = j - at.y;
      int x0 = left, x1 = right;
      if (dy > 0 && at.round > 0) {
        const float flat = 1 - dy * dy / (at.round * at.round);
        if (flat <= 0)
          break;
        const float reach = std::max(at.round, at.cheek) * std::sqrt(flat); // Full cheeks may peek out of the bubble.
        x0 = std::max(x0, int(at.x - reach) + 1), x1 = std::min(x1, int(at.x + reach));
      }
      const float dx = x0 - at.x;
      int32_t u = (96.5f * detail + dx * cs + dy * sn) * 65536, v = ((at.middle + .5f) * detail + dy * cs - dx * sn) * 65536;
      uint16_t *dest = face.pixels + j * Face::W + x0;
      for (int i = x0; i <= x1; ++i, u += du, v += dv, ++dest) {
        const unsigned u0 = (u - half) >> 16, u1 = (u + half) >> 16, v0 = (v - half) >> 16, v1 = (v + half) >> 16;
        if (u0 >= wide || u1 >= wide || v0 >= high || v1 >= high)
          continue;
        const uint16_t *above = face.art + v0 * wide, *below = face.art + v1 * wide;
        uint32_t sum = 0, cover = 0;
        auto look = [&](uint32_t t) {
          const uint32_t part = t >> 8 >> share;
          sum += cast.ink[t & 255] * part;
          cover += part;
        };
        look(above[u0]);
        look(below[u1]);
        if (Looks == 4)
          look(above[u1]), look(below[u0]);
        if (!cover)
          continue;
        const uint32_t c = (sum + Brush::spread(*dest) * (32 - cover) + 0x02008010) >> 5 & 0x07e0f81f;
        *dest = c | c >> 16;
      }
    }
  }
  Area small(const Pose &pose, const Small &at, float below, const Area &frame) {
    face.unpack(pose.index);
    const float unit = 256.f / cast.head->detail;
    const float reach = (std::max(96 - face.near * unit, face.far * unit - 96) + 6) * at.scale;
    const Area area{std::max(frame.left, int(at.x - reach)), std::max(frame.top, int(at.y - (at.middle - face.firstRow * unit + 8) * at.scale)),
                    std::min(frame.right, int(at.x + reach)), std::min(frame.bottom, int(at.y + (below - at.middle) * at.scale))};
    dial::cores.split(area.top, area.bottom + 1, 8, [&](int from, int end) {
      at.scale > .75f ? shrink<2>(at, area.left, area.right, from, end) : shrink<4>(at, area.left, area.right, from, end);
    });
    return area;
  }
  // He is in the bubble when p is 1 and stands in the scene when it is 0.
  Area icon(const Pose &pose, float x, float p, int volume) {
    const Anatomy &a = cast.anatomy[pose.index];
    const float q = std::min(1.f, p), head = a.chin - a.top, little = 58 / std::max(60.f, head + 8);
    const float scale = 1.125f + (little - 1.125f) * q;
    const float middle = (a.top + a.bottom) / 2.f + ((a.top + a.chin) / 2.f + 5 - (a.top + a.bottom) / 2.f) * q;
    const float standing = 265.5f - (201.5f - (a.top + a.bottom) / 2.f) * 1.125f;
    const float hop = pose.lift / float(Pose::one) * (1 - q * .6f);
    const float nod = pose.joint[Nod] / float(Pose::one) * scale, sway = (pose.joint[Sway] + pose.joint[HeadX]) / float(Pose::one) * scale;
    const float y = standing + (iconY - standing) * q - hop - nod - (speaking ? volume * .35f : 0) * q;
    const float below = a.bottom + 4 + (a.chin + 40 - a.bottom - 4) * q;
    Area frame{0, 0, Face::W - 1, Face::W - 1};
    if (q == 1) { // At rest only this part goes to the glass. A deep nod must not leave it.
      const int shift = int(x) - 180;
      frame = {std::max(0, iconArea.left + shift), iconArea.top, std::min(Face::W - 1, iconArea.right + shift), iconArea.bottom};
    }
    return small(pose, {180 + (x - 180) * q + sway, y, scale, middle, q > .9f ? iconR - 1.5f : 0,
                        pose.joint[Tilt] / float(Pose::one) * .0174533f * 1.4f, cast.head->cheek * scale + 2}, below, frame);
  }
  void sound(float x, int volume) { // It leaves him on both sides.
    for (int i = 0; aloud && i < 2; ++i)
      Brush::waves(face.pixels, x, iconY, 37 + i * 6, 7 + i * 3, Face::rgb(accent),
                   speaking ? std::min(1.f, .35f + .065f * std::max(0, volume - i * 3)) : .35f);
  }
  void pill(float x, float alpha) {
    Brush::drop(face.pixels, x, choiceY, wide.x, choiceR, strong ? Face::rgb(accent) : 0xffff, strong ? .86f : .17f, alpha);
    if (count > 1)
      for (int side : {-1, 1}) { // The knob turns through more choices.
        const float tip = x + side * (wide.x - 10), back = tip - side * 4;
        const uint16_t color = strong ? ink : 0xffff;
        Brush::line(face.pixels, tip, choiceY, back, choiceY - 4.5f, .8f, color, alpha * .65f);
        Brush::line(face.pixels, tip, choiceY, back, choiceY + 4.5f, .8f, color, alpha * .65f);
      }
    write(choice, choiceArea, std::lround(x) - 180, 0, strong ? ink : 0xffff, alpha);
  }
  void hearing(float x, float alpha) {
    for (int i = 0; i < bars; ++i) {
      const float fade = 1 - std::abs(i - bars / 2) / float(bars / 2 + 3);
      Brush::bar(face.pixels, x + (i - bars / 2) * 7, choiceY, 2.6f + wave[i] * 1.45f, 1.9f, Face::rgb(Face::coral),
                 alpha * (.35f + .65f * fade));
    }
  }
  void talk(float x, float alpha) {
    if (waiting) {
      if (!tiring(last))
        return;
      Brush::drop(face.pixels, x, talkY, talkR, talkR, 0xffff, .14f, alpha);
      for (int side : {-1, 1})
        Brush::line(face.pixels, x - 5, talkY - 5 * side, x + 5, talkY + 5 * side, 1.2f, 0xffff, alpha * .95f);
      return;
    }
    if (kind != Kind::Listen) {
      Brush::drop(face.pixels, x, talkY, talkR, talkR, 0xffff, .14f, alpha);
      Face::microphone(face.pixels, x, talkY, 0xffff, alpha * .95f);
      return;
    }
    Brush::drop(face.pixels, x, talkY, talkR, talkR, Face::rgb(Face::coral), .92f, alpha);
    Brush::shape(face.pixels, x, talkY, 8, 8, 0xffff, alpha, [](float u, float v) {
      const float a = std::max(std::abs(u) - 3.2f, 0.f), b = std::max(std::abs(v) - 3.2f, 0.f);
      return std::sqrt(a * a + b * b) - 2;
    });
  }
  void leaves(float x) {
    const int n = std::min(layout.count, 15);
    for (int i = 0; n > 1 && i < n; ++i) {
      const float turn = (i - (n - 1) / 2.f) * .075f;
      const bool on = i == leaf * n / layout.count;
      Brush::disc(face.pixels, x + 163 * std::cos(turn), 180 + 163 * std::sin(turn), on ? 3.2f : 2.2f, 0xffff, on ? .95f : .35f);
    }
  }
  enum Part { Icon, Title, Body, Choice, Talk, Parts };
  uint32_t looks[Parts] = {};
  unsigned scenery = 0;
  int lamp = 0;

  // Repaints one part of a page at rest, but only when it looks different from last time.
  template <class Mark, class Paint> void part(Part which, Area area, std::initializer_list<int> values, Mark mark, Paint paint) {
    Look look;
    for (int v : values)
      look.add(v);
    if (looks[which] == look.sum)
      return;
    looks[which] = look.sum;
    const uint16_t *still = glass.pane(lamp).still;
    dial::cores.split(area.top, area.bottom + 1, 24, [&](int from, int end) {
      for (int y = from; y < end; ++y)
        std::memcpy(face.pixels + y * Face::W + area.left, still + y * Face::W + area.left, (area.right - area.left + 1) * 2);
    });
    paint();
    mark(area.left, area.top, area.right, area.bottom);
  }

  template <class Mark> void draw(uint32_t now, const Pose &pose, int volume, uint32_t color, Mark mark) {
    const float dt = std::min<uint32_t>(now - last, 60) * .001f;
    last = now;
    accent = color;
    for (int i = 0; i < 4; ++i) {
      grow.advance(open ? 1 : 0, open ? 210 : 260, open ? 23 : 32, dt / 4);
      slide.advance(held ? finger : 0, held ? 900 : 220, held ? 60 : 24, dt / 4);
      wide.advance(std::clamp(choiceWidth / 2.f + (count > 1 ? 26 : 18), 46.f, 118.f), 260, 26, dt / 4);
    }
    if (!open && grow.x < .02f) {
      grow = slide = {0, 0};
      settled = moving = false;
      return;
    }
    if (now - heardAt >= 55) {
      heardAt = now;
      memmove(wave, wave + 1, bars - 1);
      wave[bars - 1] = std::min(10, volume);
    }
    const bool still = open && !held && std::abs(grow.x - 1) < .004f && std::abs(grow.v) < .05f && std::abs(slide.x) < .4f;
    const float p = still ? 1 : std::clamp(grow.x, 0.f, 1.04f), x = still ? 180 : 180 + slide.x;
    const Glass::Pane &pane = glass.pane(color);
    if (still && settled && (scenery != pane.scenery || lamp != pane.lamp))
      settled = false;
    if (!still) {
      if (settled || !moving || scenery != pane.scenery || lamp != pane.lamp)
        glass.forget();
      moving = true, settled = false;
      scenery = pane.scenery;
      lamp = pane.lamp;
      const Area last = glass.painted;
      move(pane, pose, x, p, volume, turned(now));
      const Area dirty = last.with(glass.painted);
      mark(dirty.left, dirty.top, dirty.right, dirty.bottom);
    } else {
      if (!settled) {
        glass.rest(face.pixels, pane);
        mark(0, 0, Face::W - 1, Face::W - 1);
        std::fill(looks, looks + Parts, 0);
        scenery = pane.scenery;
        lamp = pane.lamp;
        settled = true, moving = false;
      }
      part(Icon, iconArea, {pose.index, pose.lift / 6, pose.joint[Nod] / 6, (pose.joint[Sway] + pose.joint[HeadX]) / 6,
                            pose.joint[Tilt] / 5, aloud, speaking ? volume : 0}, mark, [&] {
        sound(180, volume);
        icon(pose, 180, 1, volume);
      });
      const float t = turned(now);
      part(Title, titleArea, {int(written)}, mark, [&] { write(title, titleArea, 0, 0, grey, 1); });
      part(Body, bodyArea, {int(written), int(t * 255)}, mark, [&] {
        leaves(180);
        write(body, bodyArea, 0, drift(t), 0xffff, way ? t : 1);
      });
      if (kind == Kind::Listen)
        part(Choice, choiceArea, {int(heardAt)}, mark, [&] { hearing(180, 1); });
      else
        part(Choice, choiceArea, {-1, int(wide.x * 4), strong, count > 1, int(written)}, mark, [&] { pill(180, 1); });
      part(Talk, talkArea, {int(kind), waiting, tiring(now)}, mark, [&] { talk(180, 1); });
    }
  }
  bool moving = false;
  static constexpr uint16_t grey = Face::rgb(0xa3b2d4);
  // New writing comes in from the side the finger or the voice went to.
  float turned(uint32_t now) const {
    const float t = std::min(1.f, (now - turnedAt) / 190.f);
    return 1 - (1 - t) * (1 - t);
  }
  int drift(float t) const { return way * int((1 - t) * 16 + .5f); }
  // While it drifts, a line may leave its area. What is outside is not drawn.
  void write(const Ink &ink, const Area &area, int dx, int dy, uint16_t color, float alpha) {
    const int above = std::max(0, area.top - ink.top - dy), below = std::min(ink.deep, area.bottom + 1 - ink.top - dy);
    dial::cores.split(above, below, 24, [&](int from, int end) { ink.lay(face.pixels, dx, dy, color, alpha, from, end); });
  }
  // The glass grows, shrinks or follows the finger.
  void move(const Glass::Pane &pane, const Pose &pose, float x, float p, int volume, float t) {
    glass.lens(face.pixels, pane, x, 196 - 16 * std::min(1.f, p), Glass::radius * std::min(1.015f, std::pow(p, .8f)));
    const int shift = int(x) - 180;
    auto soil = [&](const Area &a) { glass.soil(a.left + shift - 1, a.top, a.right + shift + 1, a.bottom); };
    if (const float alpha = std::clamp((p - .75f) * 4, 0.f, 1.f); alpha > 0) {
      if (p > .8f)
        leaves(x);
      write(body, bodyArea, shift, drift(t), 0xffff, alpha * (way ? t : 1));
      write(title, titleArea, shift, 0, grey, alpha);
      soil(bodyArea);
      soil(titleArea);
    }
    if (p > .55f) {
      Brush::drop(face.pixels, x, iconY, iconR, iconR, 0xffff, .16f, std::min(1.f, (p - .55f) * 3));
      soil(iconArea);
    }
    if (p > .9f)
      sound(x, volume);
    const Area him = icon(pose, x, p, volume);
    glass.soil(him.left, him.top, him.right, him.bottom);
    if (const float alpha = std::clamp((p - .7f) * 4, 0.f, 1.f); alpha > 0) {
      kind == Kind::Listen ? hearing(x, alpha) : pill(x, alpha);
      talk(x, alpha);
      soil(choiceArea);
      soil(talkArea);
    }
  }
};
