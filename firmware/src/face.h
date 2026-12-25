#pragma once
#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstring>
#include "brush.h"
#include "ink.h"
#include "motion.h"
#include "phase.h"
#include "scenery.h"

struct Patch {
  int left = 0, top = 0, right = -1, bottom = -1;
  uint32_t look = 0;
};
// What is written on the scene, and whether there is a button to talk.
struct Dock {
  char title[48] = "", caption[96] = "";
  int half = 0; // Half the width of the caption's glass. Zero hides it.
  bool talk = false;
  uint32_t look() const {
    uint32_t sum = 2166136261u + half * 2 + talk;
    for (const char *text : {title, caption})
      for (const char *c = text; *c; ++c)
        sum = (sum ^ uint8_t(*c)) * 16777619u;
    return sum;
  }
};

struct Face {
  uint16_t *pixels;
  uint16_t *art;      // One unpacked drawing. Low byte: colour. High byte: how much of it, 0 to 32.
  uint16_t *backdrop; // Sky, ground and resting ring without anything that moves.
  uint16_t *stage;    // The backdrop with the caption's glass and the button to talk.
  int unpacked = -1;
  World world;
  unsigned scenery = 0; // Counts changes of the backdrop.
  Dock docked;
  static constexpr int W = 360, mostRows = 240;
  static constexpr int night = 0x090d24, snow = 0xfff9eb, ice = 0x9be6ef;
  static constexpr int coral = 0xff5366, gold = 0xffcf5a, mint = 0x63efd1, blue = 0x788eff;

  // Moving parts report where they were painted. Damage compares them with the previous frame.
  static constexpr int pieces = 14, motes = 6, helpers = 3;
  enum Slot {
    Body, Ground, GlintLeft, GlintRight, Bars, Docked, Named, Hats, Visitor, Snack, Sparks,
    Paper = Sparks + Pose::sparkles, Air = Paper + pieces, Flock = Air + motes, Slots = Flock + helpers
  };
  Patch patch[Slots];
  uint16_t dots[60];
  int wide = 0, high = 0; // Size of the drawing.
  int16_t minX[mostRows], maxX[mostRows]; // Where each row of it has any colour.
  uint8_t blockMin[mostRows / 8], blockMax[mostRows / 8]; // The same for eight rows at once.
  int firstRow = 0, lastRow = 0, near = 0, far = 0; // And for all of it.
  struct Strip {
    int16_t from = 0, to = 0;
  } covered[W / 8]; // Where he covered each strip of eight rows.

  static constexpr uint16_t rgb(int c) { return Brush::rgb(c); }
  static int mix(int a, int b, int part) {
    int out = 0;
    for (int shift : {16, 8, 0})
      out |= (((a >> shift & 255) * part + (b >> shift & 255) * (16 - part)) / 16) << shift;
    return out;
  }
  void note(Slot slot, int left, int top, int right, int bottom, uint32_t look) {
    patch[slot] = {std::max(left, 0), std::max(top, 0), std::min(right, W - 1),
                   std::min(bottom, W - 1), look};
  }
  void span(int x, int y, int width, int color) {
    if (y < 0 || y >= W || width <= 0)
      return;
    auto row = pixels + y * W;
    std::fill(row + std::clamp(x, 0, W), row + std::clamp(x + width, 0, W), rgb(color));
  }
  void box(int x, int y, int w, int h, int c) {
    for (int j = 0; j < h; ++j)
      span(x, y + j, w, c);
  }
  void oval(int x, int y, int w, int h, int c) {
    const uint16_t color = rgb(c);
    const float rx = w + .5f, ry = h + .5f, least = std::min(rx, ry);
    for (int j = -h; j <= h; ++j) {
      const float up = 1 - j * j / (ry * ry);
      const int inner = int(rx * std::sqrt(std::max(0.f, up - 1.6f / least))) - 1;
      if (inner > 0)
        span(x - inner, y + j, 2 * inner + 1, c);
      if (y + j < 0 || y + j >= W)
        continue;
      for (int i = std::max(0, inner + (inner > 0)); i <= w; ++i) {
        const float cover = .5f + (1 - std::sqrt(i * i / (rx * rx) + j * j / (ry * ry))) * least;
        for (int side : {-1, 1})
          if (const int at = x + side * i; cover > 0 && at >= 0 && at < W && (i || side > 0))
            pixels[(y + j) * W + at] = Brush::over(color, pixels[(y + j) * W + at], cover);
      }
    }
  }
  void glint(int x, int y, int r, int c) {
    for (int j = -r; j <= r; ++j) {
      int k = (r - std::abs(j)) * (r - std::abs(j)) / r;
      span(x - k, y + j, 2 * k + 1, c);
    }
  }
  void heart(int x, int y, int r, int c, float alpha) {
    const float size = r * 1.9f;
    Brush::shape(pixels, x, y, r * 1.3f + 1, r * 1.1f + 1, rgb(c), alpha, [&](float i, float j) {
      const float u = std::abs(i) / size, v = .55f - j / size;
      if (u + v > 1)
        return (std::hypot(u - .25f, v - .75f) - .35355f) * size;
      const float m = .5f * std::max(u + v, 0.f), a = u * u + (v - 1) * (v - 1), b = (u - m) * (u - m) + (v - m) * (v - m);
      return std::sqrt(std::min(a, b)) * (u > v ? size : -size);
    });
    Brush::disc(pixels, x - r * .5f, y - r * .42f, r * .2f, 0xffff, alpha * .55f);
  }
  void zed(int x, int y, int r, int c, float alpha) {
    const float thick = .7f + r * .1f;
    Brush::shape(pixels, x, y, r + 2, r + 2, rgb(c), alpha, [&](float i, float j) {
      return std::min({Brush::rod(i, j, -r, -r, r, -r, thick), Brush::rod(i, j, r, -r, -r, r, thick), Brush::rod(i, j, -r, r, r, r, thick)});
    });
  }
  static constexpr int captionY = 296, captionR = 15, talkY = 333, talkR = 18;
  static void microphone(uint16_t *to, float x, float y, uint16_t color, float alpha) {
    Brush::line(to, x, y - 6, x, y - 1, 3.4f, color, alpha);
    Brush::shape(to, x, y - 1, 9, 9, color, alpha, [](float u, float v) {
      return v < 0 ? 1.f : std::abs(std::sqrt(u * u + v * v) - 7) - .9f;
    });
    Brush::line(to, x, y + 6.5f, x, y + 9, .9f, color, alpha);
  }

  // ---- Scenery ----

  // Painting the land takes the dial half a second. A worker does it ahead of time while everything
  // goes on, and then the new land fades in over the old one, one strip of it with every picture.
  // Without a worker it is painted at once.
  enum class Change : uint8_t { None, Asked, Painted, Fading };
  static constexpr int fadeSteps = 32, strips = 6, fadeEnd = fadeSteps * strips, fadePace = 14;
  static constexpr int edge(int i) { return i < strips ? i * 56 : W; } // Where strip i begins.
  uint16_t *coming; // The next backdrop while it is painted, and the last one while it fades away.
  World next;
  std::atomic<Change> change{Change::None};
  std::atomic<bool> glazing{false}; // The worker is reading the backdrop.
  bool worker = false;
  int faded = fadeEnd, strip = -1; // How many strips went one step on, and which one just did.
  uint32_t fadedAt = 0;

  static void draft(uint16_t *to, const World &w, bool alone) {
    Scenery::paint(to, w, alone);
    for (int i = 0; i < 60; ++i) {
      int x, y;
      dot(i, x, y);
      Brush::disc(to, x, y, i % 5 ? 1.1f : 2, 0xffff, i % 5 ? .30f : .62f);
    }
  }
  // The worker calls this again and again.
  void paintAhead() {
    if (change != Change::Asked)
      return;
    draft(coming, next, worker);
    change = Change::Painted;
  }

  // Sun and moon move on their own, and the piece of sky behind them is kept.
  static constexpr int orbR = 29;
  uint16_t *hidden; // What the sun or moon covers.
  int orbX = -1, orbY = 0;
  template <class Copy> void behindOrb(Copy copy) {
    for (int y = std::max(0, orbY - orbR); y < std::min(W, orbY + orbR); ++y) {
      const int from = std::max(0, orbX - orbR), end = std::min(W, orbX + orbR);
      copy(backdrop + y * W + from, hidden + (y - orbY + orbR) * 2 * orbR, (end - from) * 2);
    }
  }
  void moveOrb(const World &w) {
    if (orbX >= 0)
      behindOrb([](uint16_t *sky, uint16_t *kept, size_t bytes) { std::memcpy(sky, kept, bytes); });
    // Around midnight the microphone is in the way. The moon waits beside it and goes on behind it.
    const float a = std::clamp((w.orb * 6 - 720) * .0043633f, -2.94f, 2.94f), x = 180 + 166 * std::sin(a), y = 180 - 166 * std::cos(a);
    orbX = std::lround(x), orbY = std::lround(y);
    behindOrb([](uint16_t *sky, uint16_t *kept, size_t bytes) { std::memcpy(kept, sky, bytes); });
    if (w.light) {
      Scenery::halo(backdrop, x, y, 26, 0xffe7a8, .8f);
      Scenery::ball(backdrop, x, y, 7.5f, 0xffc94d);
    } else {
      Scenery::moon(backdrop, x, y, 8.5f);
    }
    world.orb = w.orb, world.light = w.light;
    scenery = scenery + 1;
  }
  // Brings the scenery up to date. Returns whether the whole picture starts again from it.
  bool follow(const World &w, uint32_t now) {
    strip = -1;
    if (!scenery) {
      draft(backdrop, w, false);
      world = w;
      moveOrb(w);
      lay();
      return true;
    }
    if (change == Change::Fading && now - fadedAt >= fadePace) {
      strip = faded % strips;
      fadedAt = now;
      if (++faded == fadeEnd)
        change = Change::None;
      lay(edge(strip), edge(strip + 1));
    }
    if (glazing)
      return false; // The sky and the whole backdrop must stay put until the glass is ready.
    const bool moved = change != Change::Fading && !w.sameSky(world); // While the land fades, the sun waits.
    if (moved)
      moveOrb(w);
    if (change == Change::None && !w.sameLand(world)) {
      next = w;
      change = Change::Asked;
      if (!worker)
        paintAhead();
    }
    if (change == Change::Painted) {
      if (w.sameLand(next)) {
        std::swap(backdrop, coming);
        orbX = -1; // What was kept belongs to the other picture.
        world = next;
        moveOrb(w);
        faded = 0;
        fadedAt = now;
        change = Change::Fading;
      } else {
        change = Change::None; // The clock was set again in the meantime.
      }
    }
    if (moved)
      lay();
    return moved;
  }
  // These rows of the stage and of the picture, as the scenery alone makes them.
  HOT void ground(int from, int end) {
    for (int y = from; y < end; ++y) {
      const int row = y * W, step = (faded + strips - 1 - std::min(y / edge(1), strips - 1)) / strips;
      if (step == fadeSteps) {
        std::memcpy(stage + row, backdrop + row, W * 2);
        continue;
      }
      for (int i = row; i < row + W; ++i) {
        const uint32_t c = blend(spread(coming[i]), spread(backdrop[i]), step);
        stage[i] = c | c >> 16;
      }
    }
  }
  void lay(int from, int end) {
    dial::cores.split(from, end, 15, [&](int first, int last) {
      ground(first, last);
      std::memcpy(pixels + first * W, stage + first * W, (last - first) * W * 2);
    });
    noTitle |= from <= titleY;
    noDock |= end > dockTop;
  }
  unsigned laid = 0; // Counts how often the whole picture started again.
  void lay() {
    lay(0, W);
    std::fill(dots, dots + 60, 0);
    ++laid;
  }
  HOT void restore(int l, int t, int r, int b) {
    for (int y = t; y <= b; ++y)
      std::memcpy(pixels + y * W + l, stage + y * W + l, (r - l + 1) * 2);
  }
  // Writing and glass stay as they are for a long time, so they are part of the stage.
  static constexpr int titleY = 25, dockTop = captionY - captionR - 1, dockBottom = talkY + talkR + 2;
  Ink name, words; // The letters of title and caption. They are only set again when the text changes.
  bool noTitle = true, noDock = true; // The scenery there is new, and nothing is written on it yet.
  void dress(const Dock &dock) {
    static_assert(titleY + 24 <= edge(1) && dockTop >= edge(strips - 1)); // No strip cuts through the writing.
    const bool title = strcmp(docked.title, dock.title), caption = strcmp(docked.caption, dock.caption);
    const bool glass = caption || docked.half != dock.half || docked.talk != dock.talk;
    docked = dock;
    if (title)
      name.label(dock.title, titleY, 200);
    if (caption)
      words.label(dock.caption, captionY - 10, 226);
    if (title || noTitle)
      write(titleY, titleY + 24, noTitle, [&] { name.lay(stage, 0, 0, rgb(ice), 1, 0, name.deep); });
    if (glass || noDock)
      write(dockTop, dockBottom + 1, noDock, [&] {
        if (dock.talk) {
          Brush::drop(stage, 180, talkY, talkR, talkR, 0xffff, .16f);
          microphone(stage, 180, talkY, 0xffff, .95f);
        }
        if (dock.half)
          Brush::drop(stage, 180, captionY, dock.half, captionR, rgb(night), .62f);
        words.lay(stage, 0, 0, rgb(snow), 1, 0, words.deep);
      });
  }
  template <class Letters> void write(int from, int end, bool &bare, Letters letters) {
    if (!bare)
      dial::cores.split(from, end, 12, [&](int first, int last) { ground(first, last); });
    letters();
    bare = false;
    restore(0, from, W - 1, end - 1);
  }

  // ---- Things he wears and meets ----

  static uint16_t over(uint16_t front, uint16_t back, int alpha) {
    const uint32_t c = blend(spread(back), spread(front), alpha * 2);
    return c | c >> 16;
  }
  Patch stamp(const Sprite &s, int x, int y) {
    for (int j = std::max(0, -y); j < std::min(s.height, W - y); ++j)
      for (int i = std::max(0, -x); i < std::min(s.width, W - x); ++i)
        if (const int alpha = s.alpha[j * s.width + i]) {
          uint16_t &dest = pixels[(y + j) * W + x + i];
          const uint16_t color = s.colour[j * s.width + i];
          dest = alpha == 16 ? color : over(color, dest, alpha);
        }
    return {x, y, x + s.width - 1, y + s.height - 1, 0};
  }
  // Keep the part of a row where both neighbours lie on the sprite.
  static void clip(int at, int step, int size, int &first, int &end) {
    const int limit = (size - 1) * 65536;
    if (step < 0)
      at = limit - 1 - at, step = -step;
    if (at >= limit || (!step && at < 0)) {
      end = 0;
      return;
    }
    if (!step)
      return;
    if (at < 0)
      first = std::max(first, (step - 1 - at) / step);
    end = std::min(end, (limit - at + step - 1) / step);
  }
  // Draw a sprite with its point (px, py) at (x, y), turned by a small angle.
  Patch pin(const Sprite &s, float px, float py, float x, float y, float cs, float sn, bool flip) {
    const float side = flip ? -1 : 1;
    float x0 = x, x1 = x, y0 = y, y1 = y;
    for (float cu : {-px, s.width - px})
      for (float cv : {-py, s.height - py}) {
        const float dx = side * cu * cs - cv * sn, dy = side * cu * sn + cv * cs;
        x0 = std::min(x0, x + dx), x1 = std::max(x1, x + dx);
        y0 = std::min(y0, y + dy), y1 = std::max(y1, y + dy);
      }
    const int left = std::max(0, int(x0)), right = std::min(W - 1, int(x1) + 1);
    const int top = std::max(0, int(y0)), bottom = std::min(W - 1, int(y1) + 1);
    const int32_t du = side * cs * 65536, dv = -sn * 65536;
    auto rows = [&](int odd) {
      int l = W, t = W, r = -1, b = -1;
      for (int j = top + odd; j <= bottom; j += 2) {
        int32_t u = (px + side * ((left - x) * cs + (j - y) * sn)) * 65536;
        int32_t v = (py - (left - x) * sn + (j - y) * cs) * 65536;
        int first = 0, end = right - left + 1;
        clip(u, du, s.width, first, end);
        clip(v, dv, s.height, first, end);
        if (first >= end)
          continue;
        u += first * du, v += first * dv;
        uint16_t *dest = pixels + j * W + left + first;
        for (int i = left + first; i < left + end; ++i, u += du, v += dv, ++dest) {
          const int ui = u >> 16, vi = v >> 16;
          const int at = vi * s.width + ui, fu = u >> 12 & 15, fv = v >> 12 & 15;
          const uint8_t *q = s.alpha + at;
          const int cover = q[0] + q[1] + q[s.width] + q[s.width + 1];
          if (!cover)
            continue;
          if (cover == 64) {
            *dest = s.colour[at + (fu > 7) + (fv > 7) * s.width];
            l = std::min(l, i), r = std::max(r, i), t = std::min(t, j), b = j;
            continue;
          }
          const int alpha = ((q[0] * (16 - fu) + q[1] * fu) * (16 - fv) +
                             (q[s.width] * (16 - fu) + q[s.width + 1] * fu) * fv + 128) >> 8;
          if (!alpha)
            continue;
          const int solid = at + (fu > 7) + (fv > 7) * s.width;
          *dest = over(s.colour[s.alpha[solid] ? solid : at], *dest, alpha);
          l = std::min(l, i), r = std::max(r, i), t = std::min(t, j), b = j;
        }
      }
      return Patch{l, t, r, b, 0};
    };
    Patch even, odd;
    dial::cores.together([&] { even = rows(0); }, [&] { odd = rows(1); });
    return {std::min(even.left, odd.left), std::min(even.top, odd.top),
            std::max(even.right, odd.right), std::max(even.bottom, odd.bottom), 0};
  }
  void hat(const Pose &pose, const Rig &rig) {
    if (pose.hat == Hat::None)
      return;
    const bool flip = !(rig.a.flags & Anatomy::FacesLeft);
    const float slant = rig.a.hatTurn * Rig::degree, du = 16 * std::cos(slant), dv = 16 * std::sin(slant);
    float x, y, lx, ly, rx, ry;
    rig.place(rig.a.hatX, rig.a.hatY, x, y);
    rig.place(rig.a.hatX - du, rig.a.hatY - dv, lx, ly);
    rig.place(rig.a.hatX + du, rig.a.hatY + dv, rx, ry);
    const float size = std::hypot(rx - lx, ry - ly), cs = (rx - lx) / size, sn = (ry - ly) / size;
    const Sprite worn = cast.item(pose.hat == Hat::Santa ? Item::Santa : pose.hat == Hat::Nightcap ? Item::Nightcap : Item::Party);
    Patch p = pin(worn, worn.px, worn.py, x, y, cs, sn, flip);
    const Sprite ball = cast.item(pose.hat == Hat::Nightcap ? Item::Goldball : Item::Snowball);
    const float tx = flip ? -worn.tx : worn.tx, ty = worn.ty;
    const int bx = std::lround(x + tx * cs - ty * sn) + pose.bobX - ball.width / 2;
    const int by = std::lround(y + tx * sn + ty * cs) + pose.bobY - ball.height / 2;
    const Patch q = stamp(ball, bx, by);
    uint32_t exact[4];
    const float seat[4] = {x, y, cs, sn};
    Look look;
    std::memcpy(exact, seat, sizeof(exact));
    for (uint32_t value : {uint32_t(pose.hat), uint32_t(flip), uint32_t(bx), uint32_t(by), exact[0], exact[1], exact[2], exact[3]})
      look.add(value);
    note(Hats, std::min(p.left, q.left), std::min(p.top, q.top), std::max(p.right, q.right),
         std::max(p.bottom, q.bottom), look.sum);
  }
  void snack(const Pose &pose) {
    if (!pose.snack)
      return;
    const Rig rig(pose);
    float fx, fy;
    rig.place(96, rig.a.chin + 12, fx, fy);
    const int x = std::lround(fx), y = std::lround(fy), r = 13;
    const int skin = world.season == Winter ? 0xd9924e : world.season == Summer ? coral
                     : world.season == Spring ? 0x9adf62 : 0xe8463c;
    for (int j = -r; j <= r; ++j)
      for (int i = -r; i <= r; ++i) {
        const int d = i * i + j * j;
        if (d > r * r)
          continue;
        bool gone = false;
        for (int b = pose.snack; b < 4; ++b) {
          const int cx = b == 3 ? 8 : b == 2 ? -8 : 0, cy = b == 1 ? 2 : -10;
          gone |= (i - cx) * (i - cx) + (j - cy) * (j - cy) < 81;
        }
        if (gone || y + j < 0 || y + j >= W)
          continue;
        const bool icing = world.season == Winter ? d > 64 && d < 110
                                                  : (i * 5 + j * 3 + 90) % 11 == 0 && d < 90;
        pixels[(y + j) * W + x + i] = rgb(d > 144 ? mix(skin, night, 10) : icing ? snow : skin);
      }
    if (world.season != Winter && pose.snack > 2)
      glint(x + 3, y - r - 2, 4, 0x6cc85a);
    note(Snack, x - r, y - r - 7, x + r, y + r, x * 512u + y * 8u + pose.snack);
  }
  void visitor(const Guest &g) {
    if (g.kind == Guest::None)
      return;
    const int x = g.x, y = g.y, open = 2 + (g.wing > 2 ? 1 : g.wing) * 3;
    if (g.kind == Guest::Butterfly) {
      for (int side : {-1, 1}) {
        oval(x + side * (open + 1), y - 4, open, 6, 0xffb0d8);
        oval(x + side * (open + 1), y - 4, std::max(1, open - 3), 3, gold);
        oval(x + side * open, y + 4, std::max(1, open - 1), 4, 0xe070c0);
      }
      box(x - 1, y - 7, 2, 14, 0x2a1a3a);
    } else if (g.kind == Guest::Firefly) {
      oval(x, y, 7 + g.wing % 2, 7 + g.wing % 2, 0x4a4a20);
      oval(x, y, 4, 4, 0xc8b040);
      oval(x, y, 2, 2, 0xffffb0);
    } else if (g.kind == Guest::Leaf) {
      for (int j = -7; j <= 7; ++j) {
        const int k = (7 - std::abs(j)) * open / 8;
        span(x - k + j / 2, y + j, 2 * k + 1, g.wing % 2 ? 0xe8863c : 0xd86a30);
      }
      box(x, y - 5, 1, 12, 0x7a3a20);
    } else {
      glint(x, y, 9, snow);
      for (int k = -5; k <= 5; ++k) {
        box(x + k, y + k, 1, 1, ice);
        box(x + k, y - k, 1, 1, ice);
      }
    }
    note(Visitor, x - 18, y - 11, x + 18, y + 11, x * 4096u + y * 8u + g.wing);
  }
  // Snow in winter, fireflies on summer nights. Each one moves on its own beat, so a frame repaints
  // only one or two of them.
  void weather(uint32_t ms, bool snowing) {
    const bool sparks = world.season == Summer && int(world.phase) >= int(Phase::Evening);
    for (int i = 0; i < motes && (snowing || (sparks && i < 4)); ++i) {
      const uint32_t beat = (ms + i * 27) / 160;
      const int x = 48 + (i * 53) % 262 + std::lround((snowing ? 8 : 20) * std::sin(swing(beat, .112f) + i * 2));
      const int y = snowing ? 30 + int(beat * (2 + i % 3) + i * 71) % 262
                            : 120 + (i * 37) % 120 + std::lround(16 * std::sin(swing(beat, .08f) + i));
      const int r = snowing ? 2 + i % 2 : 1 + int(beat / 5 + i) % 3;
      oval(x, y, r, r, snowing ? 0xe4eeff : gold);
      note(Slot(Air + i), x - r, y - r, x + r, y + r, x * 512u + y * 4u + r);
    }
  }
  // Darkens the ground under someone, most in the middle.
  void shade(int x, int y, int rx, int ry, float alpha) {
    const uint32_t dark = Brush::spread(rgb(0x0a1030));
    const int most = alpha * 32, across = 65536 * 48 * alpha / (rx * rx), down = 65536 * 48 * alpha / (ry * ry);
    for (int j = -ry; j <= ry; ++j) {
      uint16_t *row = pixels + (y + j) * W + x;
      for (int i = 0, left = int(65536 * 48 * alpha) - j * j * down; i <= rx; ++i) {
        const int part = std::min(most, (left - i * i * across) >> 16);
        if (part <= 0)
          break;
        for (int at = -i;; at = i) {
          const uint32_t c = blend(spread(row[at]), dark, part);
          row[at] = c | c >> 16;
          if (at == i)
            break;
        }
      }
    }
  }
  // One little helper stands beside him for every subagent at work. A tap makes one jump for joy.
  void flock(uint32_t ms, int count) {
    for (int i = 0; i < std::min(count, int(helpers)); ++i) {
      const Sprite who = cast.item(Item(int(Item::HelperA) + i));
      const int t = (ms + i * 830) % 2500, glad = std::min<uint32_t>(ms - greeted[i], 1100);
      const int up = greeted[i] && glad < 1100 ? (glad % 550) * (550 - glad % 550) / (glad < 550 ? 2700 : 5400)
                     : t < 440                 ? t * (440 - t) / 4400
                                               : 0;
      const int x = helperX[i], foot = helperY[i];
      shade(x, foot - 1, 17, 4, .42f - up * .008f);
      Patch p = stamp(who, x - who.width / 2, foot - who.height - up);
      note(Slot(Flock + i), std::min(p.left, x - 17), p.top, std::max(p.right, x + 17), foot + 4, 1 + up);
    }
  }
  uint32_t greeted[helpers] = {};

  // A drawing is a list of runs for every row: nothing, solid colour, or colour with its cover.
  void unpack(int index) {
    if (unpacked == index)
      return;
    unpacked = index;
    wide = cast.head->width, high = cast.head->height;
    std::memset(art, 0, wide * high * 2);
    std::fill_n(minX, mostRows, mostRows);
    std::fill_n(maxX, mostRows, -1);
    const uint8_t *in = cast.drawing(index);
    firstRow = *in++;
    lastRow = firstRow + *in++ - 1;
    near = wide, far = 0;
    for (int y = firstRow; y <= lastRow; ++y) {
      uint16_t *row = art + y * wide;
      int x = 0, start = wide, end = 0;
      while (const uint8_t op = *in++) {
        const int kind = op >> 6, size = (op & 63) + (kind == 3 ? 63 : 0);
        if (kind) {
          start = std::min(start, x), end = x + size;
          if (kind == 2)
            for (int i = 0; i < size; ++i, in += 2)
              row[x + i] = in[0] | in[1] << 8;
          else
            for (int i = 0; i < size; ++i)
              row[x + i] = *in++ | 32 << 8;
        }
        x += size;
      }
      if (end <= start)
        continue;
      for (int above = std::max(y - 1, 0); above <= y; ++above) { // Blending looks one row ahead.
        minX[above] = std::min<int>(minX[above], std::max(0, start - 1));
        maxX[above] = std::max<int>(maxX[above], std::min(wide - 2, end - 1));
      }
      near = std::min(near, start), far = std::max(far, end - 1);
    }
    for (int i = 0; i < mostRows / 8; ++i) {
      blockMin[i] = std::clamp<int>(*std::min_element(minX + i * 8, minX + i * 8 + 8), 0, 255);
      blockMax[i] = std::clamp<int>(*std::max_element(maxX + i * 8, maxX + i * 8 + 8), 0, 255);
    }
  }

  // Blends four texels. Doubled coverage near their centres keeps the drawing crisp while slow
  // movement still glides below one pixel.
  static uint32_t spread(uint32_t c) { return Brush::spread(c); }
  static uint32_t blend(uint32_t a, uint32_t b, uint32_t part) { return Brush::blend(a, b, part); }
  static uint32_t crisp(int32_t at) {
    int part = ((at >> 10) & 63) - 16;
    return part < 0 ? 0 : part > 32 ? 32 : part;
  }

  static constexpr int cell = 8, left = 48, columns = 33;

  HOT Patch band(const Rig &rig, int top, int first, int end) {
    struct Node {
      int32_t u, v;
    } above[columns + 1], below[columns + 1];
    const float detail = cast.head->detail * 256.f; // Units of the stage to 65536ths of a texel.
    auto place = [&](Node *line, int row) {
      for (int i = 0; i <= columns; ++i) {
        float u, v;
        rig.map(left + i * cell, top + row * cell, u, v);
        line[i] = {int32_t(u * detail), int32_t(v * detail)};
      }
    };
    int x0 = W, y0 = W, x1 = -1, y1 = -1;
    const uint32_t *const ink = cast.ink;
    const int wide = this->wide, lastBlock = (high - 1) / 8;
    const unsigned rows = high - 1;
    place(below, first);
    for (int row = first; row < end; ++row) {
      std::copy_n(below, columns + 1, above);
      place(below, row + 1);
      int near = W, far = 0;
      for (int i = 0; i < columns; ++i) {
        const Node &a = above[i], &b = above[i + 1], &c = below[i], &d = below[i + 1];
        const int low = std::min(std::min(a.u, b.u), std::min(c.u, d.u)) >> 16;
        const int most = std::max(std::max(a.u, b.u), std::max(c.u, d.u)) >> 16;
        const int v0 = std::max<int>(0, std::min(std::min(a.v, b.v), std::min(c.v, d.v)) >> 19);
        const int v1 = std::min<int>(lastBlock, std::max(std::max(a.v, b.v), std::max(c.v, d.v)) >> 19);
        bool any = false;
        for (int q = v0; q <= v1; ++q)
          any |= most + 1 >= blockMin[q] && low <= blockMax[q] + 1;
        if (!any)
          continue;
        bool hit = false;
        for (int j = 0; j < cell; ++j) {
          uint16_t *dest = pixels + (top + row * cell + j) * W + left + i * cell;
          int32_t u = a.u + (c.u - a.u) / cell * j, v = a.v + (c.v - a.v) / cell * j;
          const int32_t du = (b.u + (d.u - b.u) / cell * j - u) / cell;
          const int32_t dv = (b.v + (d.v - b.v) / cell * j - v) / cell;
          for (int k = 0; k < cell; ++k, u += du, v += dv, ++dest) {
            const int ui = u >> 16;
            const unsigned vi = v >> 16;
            if (vi >= rows || ui < minX[vi] || ui > maxX[vi])
              continue;
            const uint16_t *p = art + vi * wide + ui;
            const uint32_t fu = crisp(u), fv = crisp(v);
            uint32_t c;
            if (!((fu | fv) & 31)) { // Exactly on one texel.
              const uint32_t t = p[(fu >> 5) + (fv >> 5) * wide], cover = t >> 8;
              if (!cover)
                continue;
              c = ink[t & 255];
              if (cover < 32)
                c = blend(spread(*dest), c, cover);
            } else {
              const uint32_t q0 = p[0], q1 = p[1], q2 = p[wide], q3 = p[wide + 1], both = fu * fv >> 5;
              uint32_t w0 = 32 + both - fu - fv, w1 = fu - both, w2 = fv - both, w3 = both;
              if (q0 & q1 & q2 & q3 & 32 << 8) {
                c = ink[q0 & 255] * w0 + ink[q1 & 255] * w1 + ink[q2 & 255] * w2 + ink[q3 & 255] * w3;
              } else { // The scene shines through at his edge.
                w0 = w0 * (q0 >> 8) >> 5, w1 = w1 * (q1 >> 8) >> 5, w2 = w2 * (q2 >> 8) >> 5, w3 = w3 * (q3 >> 8) >> 5;
                const uint32_t rest = 32 - w0 - w1 - w2 - w3;
                if (rest == 32)
                  continue;
                c = ink[q0 & 255] * w0 + ink[q1 & 255] * w1 + ink[q2 & 255] * w2 + ink[q3 & 255] * w3 + spread(*dest) * rest;
              }
              c = (c + 0x02008010) >> 5 & 0x07e0f81f;
            }
            *dest = c | c >> 16;
            hit = true;
          }
        }
        if (hit) {
          near = std::min(near, left + i * cell);
          far = left + (i + 1) * cell;
          x0 = std::min(x0, left + i * cell);
          x1 = std::max(x1, left + i * cell + cell - 1);
          y0 = std::min(y0, top + row * cell);
          y1 = top + row * cell + cell - 1;
        }
      }
      covered[top / cell + row] = {int16_t(near), int16_t(far)};
    }
    return {x0, y0, x1, y1, 0};
  }

  // ---- Two cores ----

  int share = 128; // Part of his rows for the second core, out of 256.
  uint32_t paintMicros = 0;

  void body(const Pose &pose) {
#ifdef ARDUINO
    const uint32_t start = micros();
#endif
    unpack(pose.index);
    const Rig rig(pose);
    const float unit = 256.f / cast.head->detail;
    const int top = std::max(0, rig.screenY(firstRow * unit - 26) & ~7);
    const int rows = (std::min(W, rig.screenY(lastRow * unit + 4) + cell) - top) / cell;
    const int mid = rows * share / 256;
    Patch upper, lower;
    const int late = dial::cores.together([&] { upper = band(rig, top, 0, mid); },
                                         [&] { lower = band(rig, top, mid, rows); });
    hat(pose, rig); // The brim can lie over both halves.
    // Move rows towards the core that finished first.
    share = std::clamp(share - (late > 500) * 4 + (late < -500) * 4, 104, 168);
#ifdef ARDUINO
    paintMicros = micros() - start;
#endif
    Look look;
    look.add(pose.index);
    look.add(pose.lift);
    for (int value : pose.joint)
      look.add(value);
    if (pose.dragX || pose.dragY)
      for (int value : {pose.touchX, pose.touchY, pose.dragX, pose.dragY})
        look.add(value);
    note(Body, std::min(upper.left, lower.left), std::min(upper.top, lower.top),
         std::max(upper.right, lower.right), std::max(upper.bottom, lower.bottom), look.sum);
  }

  void draw(uint32_t ms, Mood mood, unsigned progress, const Pose &pose, const Dock &dock,
            const Day &day) {
    const int accent = mood == Mood::Need                            ? gold
                       : mood == Mood::Failed || mood == Mood::Voice ? coral
                       : mood == Mood::Sleep                         ? blue
                                                                     : mint;
    const World around = day.world(ms);
    if (!follow(around, ms))
      dial::cores.together([&] { shear(W / cell / 2, W / cell); }, [&] { shear(0, W / cell / 2); });
    dress(dock);
    std::fill(covered, covered + W / cell, Strip{});
    std::fill(patch, patch + Slots, Patch{});
    note(Docked, 30, dockTop, W - 31, dockBottom, dock.look());
    note(Named, 60, titleY, W - 61, titleY + 23, dock.look());
    const bool comet = !progress && (mood == Mood::Working || mood == Mood::Busy);
    for (int i = 0; i < 60; ++i) {
      const bool lit = progress ? unsigned(i) * 100 < progress * 60
                                : comet && (i + 60 - (ms / 65) % 60) % 60 < 5;
      const uint16_t color = lit ? rgb(progress ? coral : accent) : 0;
      if (!lit && !dots[i])
        continue;
      int x, y;
      dot(i, x, y);
      restore(x - 4, y - 4, x + 4, y + 4);
      if (lit)
        oval(x, y, 4, 4, progress ? coral : accent);
      dots[i] = color;
    }
    if (pose.confetti)
      for (int i = 0; i < pieces; ++i) {
        const int x = 45 + (i * i * 53 + i * 97) % 270 + std::lround(5 * std::sin(swing(ms, .003f) + i)), y = (ms / (6 + i % 4) + i * 137) % 360;
        const int color = i % 4 == 0 ? coral : i % 4 == 1 ? mint : i % 4 == 2 ? gold : blue;
        const float turn = swing(ms, .0021f) * (i % 2 ? 1 : -1) + i, cs = std::cos(turn), sn = std::sin(turn);
        const float wide = 1.f + 2.6f * std::abs(std::sin(swing(ms, .006f) + i * 2)); // It tumbles and shows its edge.
        Brush::shape(pixels, x, y, 8, 8, rgb(color), 1, [&](float u, float v) {
          return std::max(std::abs(u * cs + v * sn) - wide, std::abs(v * cs - u * sn) - 5.5f);
        });
        note(Slot(Paper + i), x - 8, y - 8, x + 9, y + 9, color + ms);
      }
    else
      weather(ms, day.snowing(ms));
    const int air = std::clamp(int(pose.height), 0, 60), sway = pose.joint[Sway] / (3 * Pose::one);
    shade(180 + sway, 268, 66 - air / 3, 9 - air / 16, .62f - air * .005f);
    note(Ground, 180 + sway - 66, 259, 180 + sway + 66, 277, 1 + air * 64 + sway + 32);
    flock(ms, day.helpers);
    body(pose);
    snack(pose);

    if (int(around.phase) >= int(Phase::Dusk) || around.phase == Phase::Dawn) {
      const int twinkle = std::lround(1.5f * std::sin(swing(ms, .0021f)));
      glint(66, 148, 7 + twinkle, accent);
      note(GlintLeft, 57, 139, 75, 157, accent + twinkle * 7);
      glint(291, 196, 6 - twinkle, gold);
      note(GlintRight, 282, 187, 300, 205, 8 + twinkle);
    }
    for (int i = 0; i < Pose::sparkles; ++i) {
      const Spark &s = pose.spark[i];
      if (s.kind == Spark::None)
        continue;
      const int r = s.size, edge = r + r / 3 + 3;
      if (s.kind == Spark::Heart)
        heart(s.x, s.y, r, coral, s.glow / 16.f);
      else
        zed(s.x, s.y, r, 0xdff6ff, s.glow / 16.f);
      note(Slot(Sparks + i), s.x - edge, s.y - edge, s.x + edge, s.y + edge, s.x + s.y * 512u + s.glow * 1048576u + s.kind);
    }
    visitor(pose.guest);
    if (mood == Mood::Working || mood == Mood::Busy) {
      uint32_t look = accent;
      for (int i = -2; i <= 2; ++i) {
        const int h = 4 + int(3 * std::sin(swing(ms, .007f) + i));
        Brush::line(pixels, 180 + i * 8, 272 - h, 180 + i * 8, 272 + h, 1.8f, rgb(accent), 1);
        look = look * 31 + h;
      }
      note(Bars, 160, 260, 200, 284, look);
    }
  }
  // Takes him away again, row by row.
  HOT void shear(int from, int end) {
    for (int i = 0; i < Slots; ++i)
      if (i != Body && i != Docked && i != Named)
        restore(patch[i].left, std::max(patch[i].top, from * cell), patch[i].right, std::min(patch[i].bottom, end * cell - 1));
    for (int i = from; i < end; ++i)
      if (covered[i].to > covered[i].from)
        restore(covered[i].from, i * cell, covered[i].to - 1, i * cell + cell - 1);
  }
  // The page is gone. Start again from the plain scenery, which had time to fade in behind the glass.
  void fresh() {
    if (change == Change::Fading) {
      faded = fadeEnd;
      change = Change::None;
    }
    lay();
    std::fill(patch, patch + Slots, Patch{});
    std::fill(covered, covered + W / cell, Strip{});
  }

  static void dot(int i, int &x, int &y) {
    struct Point { int x, y; };
    static const auto ring = [] {
      std::array<Point, 60> points{};
      for (int n = 0; n < 60; ++n) {
        const float a = n * 0.104719755f;
        points[n] = {180 + int(166 * std::sin(a)), 180 - int(166 * std::cos(a))};
      }
      return points;
    }();
    x = ring[i].x;
    y = ring[i].y;
  }
};
