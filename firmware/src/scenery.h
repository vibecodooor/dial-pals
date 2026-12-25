#pragma once
#include <array>
#include <memory>
#include "brush.h"
#include "day.h"

// A colour that can still be mixed and lit before it becomes a pixel.
struct Colour {
  float r = 0, g = 0, b = 0;
  constexpr Colour() = default;
  constexpr Colour(float r, float g, float b) : r(r), g(g), b(b) {}
  constexpr Colour(int c) : r(c >> 16 & 255), g(c >> 8 & 255), b(c & 255) {}
  constexpr Colour to(Colour o, float t) const { return {r + (o.r - r) * t, g + (o.g - g) * t, b + (o.b - b) * t}; }
  constexpr Colour lit(float k) const { return {r * k, g * k, b * k}; }
  static int byte(float v) { return std::clamp(int(v), 0, 255); }
  uint16_t pixel() const { return Brush::rgb(byte(r) << 16 | byte(g) << 8 | byte(b)); }
};

// The little world he lives in. It is painted ahead when the hour or the season changes, so it may
// take its time: rolling hills with light on their crests, soft clouds, trees and stars.
struct Scenery {
  static constexpr int W = Brush::W;
  struct Hour {
    Colour top, middle, horizon, glow;
    float sun;     // How much of its own colour the land keeps.
    float shimmer; // Strength of the glow behind the hills.
    float stars;
    Colour tint;
  };
  static constexpr Hour hours[] = {
      {0x1c2350, 0x6d4a78, 0xe79a86, 0xffd0a0, .62f, .75f, .30f, 0x8a6a9a},  // Dawn
      {0x1a5cab, 0x3f8ed0, 0x9ed2ee, 0xe9f7ff, 1.f, .55f, 0, 0x9cc8e8},      // Day
      {0x20235c, 0x7b4470, 0xf08a5c, 0xffc07a, .60f, .85f, .35f, 0x8a5a7a},  // Dusk
      {0x0b1238, 0x1d2a63, 0x46589e, 0x7f8fd8, .42f, .40f, .85f, 0x33407c},  // Evening
      {0x060a20, 0x0e1840, 0x22346c, 0x5268b0, .30f, .30f, 1.f, 0x1b2654},   // Night
  };
  struct Land {
    Colour far, middle, near, crest, tree;
  };
  static constexpr Land lands[] = {
      {0x9db6dc, 0xc3d6f0, 0xe6f0fc, 0xffffff, 0x2f5e63},  // Winter
      {0x6ba08c, 0x6fb06a, 0x7cc25c, 0xd4f08a, 0x3f7f52},  // Spring
      {0x5c9a7e, 0x57a05c, 0x64ae4e, 0xc0e676, 0x2f6f4a},  // Summer
      {0xa07a72, 0xb9804e, 0xc98a42, 0xffcf7e, 0x8f5a34},  // Autumn
  };

  // Every colour gets a little grain, because 16 bits show bands in a soft light.
  static uint16_t grained(Colour c, int x, int y) {
    static constexpr uint8_t grain[16] = {0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5};
    const float d = grain[(y & 3) * 4 + (x & 3)] * .5f;
    return std::clamp(int(c.r + d), 0, 255) >> 3 << 11 | std::clamp(int(c.g + d * .5f), 0, 255) >> 2 << 5 |
           std::clamp(int(c.b + d), 0, 255) >> 3;
  }
  static float smooth(float t) {
    t = std::clamp(t, 0.f, 1.f);
    return t * t * (3 - 2 * t);
  }
  static float farHill(int x) { return 226 + 9 * std::sin(x * .021f + 1.1f) + 5 * std::sin(x * .047f + .4f); }
  static float middleHill(int x) { return 243 - 11 * std::sin(x * .0165f + .35f) + 3 * std::sin(x * .05f); }
  static float nearHill(int x) { return 257 + (x - 180) * (x - 180) * .00125f; }

  // Soft round light, strongest in the middle.
  static void halo(uint16_t *to, float x, float y, float r, Colour c, float alpha) {
    const uint16_t colour = c.pixel();
    const int x0 = std::max(0, int(x - r)), x1 = std::min(W - 1, int(x + r) + 1);
    for (int j = std::max(0, int(y - r)); j <= std::min(W - 1, int(y + r) + 1); ++j)
      for (int i = x0; i <= x1; ++i) {
        const float d = 1 - ((i - x) * (i - x) + (j - y) * (j - y)) / (r * r);
        if (d > 0)
          to[j * W + i] = Brush::over(colour, to[j * W + i], alpha * d * d);
      }
  }
  static void star(uint16_t *to, float x, float y, float size, Colour c, float alpha) {
    halo(to, x, y, size * 3.2f, c, alpha * .28f);
    Brush::disc(to, x, y, size * .62f, c.pixel(), alpha);
    if (size > 1.4f)
      for (int k = 1; k < size * 3; ++k) // A fine cross of light.
        for (auto [u, v] : {std::pair{k, 0}, {-k, 0}, {0, k}, {0, -k}}) {
          uint16_t &p = to[(int(y) + v) * W + int(x) + u];
          p = Brush::over(c.pixel(), p, alpha * .75f * (1 - k / (size * 3)));
        }
  }
  // Puffs with light from above and a flat belly.
  static void cloud(uint16_t *to, float x, float y, float r, Colour light, Colour shade, float alpha) {
    struct Puff {
      float x, y, r;
    };
    static constexpr Puff puffs[] = {{-1.5f, .28f, .52f}, {-.8f, -.08f, .72f}, {.05f, -.34f, .92f}, {.9f, -.02f, .70f}, {1.6f, .30f, .48f}};
    const int x0 = std::max(0, int(x - 2.2f * r)), x1 = std::min(W - 1, int(x + 2.2f * r));
    for (int j = std::max(0, int(y - 1.4f * r)); j <= std::min(W - 1, int(y + .85f * r)); ++j)
      for (int i = x0; i <= x1; ++i) {
        const float u = (i - x) / r, v = (j - y) / r;
        float body = 0;
        for (const Puff &p : puffs) {
          const float d = 1 - ((u - p.x) * (u - p.x) + (v - p.y) * (v - p.y)) / (p.r * p.r);
          if (d > 0)
            body += d;
        }
        const float cover = smooth(body * 2.4f) * smooth((.72f - v) * 3.2f);
        if (cover > 0)
          to[j * W + i] = Brush::over(shade.to(light, smooth(.62f - v * .75f)).pixel(), to[j * W + i], cover * alpha);
      }
  }
  // A fir with drooping branches, light on its left side, and snow in winter.
  static void fir(uint16_t *to, float x, float foot, float size, Colour c, bool snowy, bool festive, float bright) {
    Brush::line(to, x, foot, x, foot - size * .3f, size * .055f + .4f, c.lit(.45f).pixel(), 1);
    const float high = size * 1.02f;
    for (int j = std::max(0, int(foot - size * 1.2f)); j <= std::min(W - 1, int(foot - size * .14f)); ++j) {
      const float t = (j - (foot - size * 1.2f)) / high; // 0 at the tip, 1 at the lowest branch.
      if (t < 0 || t > 1)
        continue;
      const float tier = t * 4.2f, inside = tier - std::floor(tier);
      const float half = size * (.03f + .37f * t * (.62f + .42f * inside));
      for (int i = std::max(0, int(x - half - 1)); i <= std::min(W - 1, int(x + half + 1)); ++i) {
        const float side = (i - x) / half, sag = inside - .16f * std::abs(side);
        const float cover = std::clamp(half + .5f - std::abs(i - x), 0.f, 1.f);
        if (cover <= 0)
          continue;
        Colour here = c.lit(1.22f - .24f * side - .34f * smooth((.5f - inside) * 2));
        if (snowy && sag > .42f)
          here = here.to(Colour(0xf4f9ff).lit(bright * (1 - .14f * side)), .9f * smooth((sag - .42f) * 2.6f));
        to[j * W + i] = Brush::over(here.pixel(), to[j * W + i], cover);
      }
    }
    static constexpr int bulbs[] = {0xffd166, 0xff5d73, 0x7ef0d0, 0xffd166, 0xff8a5c, 0x8fb8ff, 0xffd166, 0xff5d73};
    for (int i = 0; festive && i < 8; ++i) {
      const float t = .24f + i * .098f, y = foot - size * 1.2f + t * high, u = x + (i % 2 ? .19f : -.17f) * size * t * (i % 3 ? 1.3f : .5f);
      halo(to, u, y, size * .11f + 2, bulbs[i], .55f);
      Brush::disc(to, u, y, size * .018f + .7f, Colour(bulbs[i]).to(0xffffff, .45f).pixel(), 1);
    }
    if (festive)
      star(to, x, foot - size * 1.21f, size * .035f + 1, 0xffe08a, 1);
  }
  static void roundTree(uint16_t *to, float x, float foot, float size, Colour c) {
    Brush::line(to, x, foot, x, foot - size * .5f, size * .045f + .5f, Colour(0x6a4630).to(c, .3f).pixel(), 1);
    for (auto [u, v, r, k] : {std::array{-.20f, .52f, .26f, .80f}, {.22f, .50f, .25f, .66f}, {0.f, .74f, .32f, 1.f}, {-.09f, .82f, .19f, 1.18f}})
      ball(to, x + u * size, foot - v * size, r * size, c.lit(k));
  }
  static void moon(uint16_t *to, float x, float y, float r) {
    halo(to, x, y, r * 3.2f, 0xcfdcff, .5f);
    Brush::shape(to, x, y, r + 1, r + 1, Colour(0xf3f0dc).pixel(), 1, [&](float u, float v) {
      const float away = std::sqrt((u - r * .5f) * (u - r * .5f) + (v + r * .32f) * (v + r * .32f));
      return std::max(std::sqrt(u * u + v * v) - r, r * .82f - away);
    });
  }
  // A soft ball with light from the upper left.
  static void ball(uint16_t *to, float x, float y, float r, Colour c) {
    Brush::shape(to, x, y, r + 1, r + 1, c.pixel(), 1, [&](float u, float v) { return std::sqrt(u * u + v * v) - r; });
    halo(to, x - r * .35f, y - r * .4f, r * .8f, c.to(0xffffff, .5f), .45f);
  }

  static void land(uint16_t *to, const World &w, bool alone) {
    const Hour &hour = hours[int(w.phase)];
    const Land &land = lands[w.season & 3];
    const auto seen = [&](Colour c, float mist) { return hour.tint.lit(.8f).to(c, hour.sun).to(hour.horizon, mist); };
    const Colour far = seen(land.far, .42f), middle = seen(land.middle, .16f), near = seen(land.near, 0);
    const Colour crest = seen(land.crest, 0).to(hour.glow, .25f);
    struct Ridge {
      float far, middle, near;
    };
    const auto ridge = std::make_unique<Ridge[]>(W);
    for (int x = 0; x < W; ++x)
      ridge[x] = {farHill(x), middleHill(x), nearHill(x)};
    const auto rows = [&](int from, int end) {
      for (int y = from; y < end; ++y) {
        const float t = y * (1.f / 236), low = std::max(0.f, t * 2 - 1);
        const Colour sky = t < .5f ? hour.top.to(hour.middle, smooth(t * 2)) : hour.middle.to(hour.horizon, std::min(1.f, low * low * .4f + low * .6f));
        for (int x = 0; x < W; ++x) {
          const float r2 = float((x - 180) * (x - 180) + (y - 180) * (y - 180));
          Colour c = sky;
          const float gx = (x - 180) * (1.f / 150), gy = (y - 238) * (1.f / 70), g = 1 / (1 + 1.6f * (gx * gx + gy * gy));
          c = c.to(hour.glow, g * g * hour.shimmer * .8f);
          if (y > 205) {
            const float a = y - ridge[x].far + .5f;
            if (a > 0)
              c = c.to(far.to(hour.horizon, std::min(.45f, a * .012f)), std::min(1.f, a));
            const float b = y - ridge[x].middle + .5f;
            if (b > 0)
              c = c.to(crest.to(middle, std::min(1.f, .45f + b * .05f)).lit(1.04f - std::min(.26f, b * .009f)), std::min(1.f, b));
            const float d = y - ridge[x].near + .5f;
            if (d > 0) {
              const float px = (x - 180) * (1.f / 118), py = (y - 276) * (1.f / 32), pool = std::max(0.f, 1 - px * px - py * py);
              const Colour floor = near.lit(1 - std::min(.42f, d * .0052f)).to(crest, .34f * pool);
              c = c.to(crest.to(floor, std::min(1.f, .1f + d * .22f)), std::min(1.f, d));
            }
          }
          if (r2 > 21000) // The picture gets calmer towards the rim, like a view through a lens.
            c = c.lit(1 - std::min(.5f, (r2 - 21000) * (1.f / 26000)));
          to[y * W + x] = grained(c, x, y);
        }
      }
    };
    alone ? rows(0, W) : dial::cores.split(0, W, 24, rows);
  }

  // "Alone" stays on the core that calls it, because only the loop may ask the other one for help.
  static void paint(uint16_t *to, const World &w, bool alone) {
    const Hour &hour = hours[int(w.phase)];
    const Land &ground = lands[w.season & 3];
    const bool winter = w.season == Winter, white = winter || w.festive;
    land(to, w, alone);
    for (int i = 0; hour.stars > 0 && i < 40; ++i) {
      const int x = 30 + (i * 79 + i * i * 7) % 300, y = 34 + (i * 67) % 178;
      if ((x - 180) * (x - 180) + (y - 180) * (y - 180) > 25000 || y > 214)
        continue;
      const float fade = std::min(1.f, (222 - y) * .012f);
      star(to, x, y, i % 9 == 0 ? 1.9f : i % 3 == 0 ? 1.2f : .8f, i % 4 ? 0xdfe9ff : 0xffe9c4, hour.stars * fade * (.55f + .45f * (i % 5) / 4));
    }
    const bool dim = w.phase == Phase::Evening || w.phase == Phase::Night;
    const Colour light = dim ? hour.horizon.lit(1.25f) : Colour(0xffffff).to(hour.glow, .35f), shade = hour.middle.to(hour.horizon, .55f);
    const float solid = dim ? .28f : w.phase == Phase::Day ? .92f : .72f;
    cloud(to, 72, 122, 21, light, shade, solid);
    cloud(to, 291, 92, 17, light, shade, solid * .9f);
    cloud(to, 268, 172, 10, light, shade, solid * .6f);

    const auto seen = [&](Colour c, float mist) { return hour.tint.lit(.8f).to(c, hour.sun).to(hour.horizon, mist); };
    const float bright = .45f + .55f * hour.sun;
    {
      struct Tree {
        float x, size, mist;
      };
      static constexpr Tree trees[] = {{34, 26, .34f}, {112, 17, .46f}, {126, 13, .50f}, {244, 15, .48f}, {331, 24, .34f}, {60, 44, .10f}, {303, 54, .04f}, {86, 30, .18f}, {276, 27, .22f}};
      int i = 0;
      for (const Tree &t : trees) {
        const float foot = (t.mist > .3f ? farHill(int(t.x)) + 6 : middleHill(int(t.x)) + 8);
        const bool leafy = !white && (i % 3 != 1);
        if (leafy)
          roundTree(to, t.x, foot, t.size * .92f, seen(w.season == Autumn && i % 2 ? Colour(0xd8713a) : w.season == Spring && i % 4 == 0 ? Colour(0xf0a8c4) : ground.tree.to(ground.middle, .25f), t.mist));
        else
          fir(to, t.x, foot, t.size, seen(white ? Colour(0x2f6560) : ground.tree, t.mist), white, w.festive && t.size > 40, bright);
        ++i;
      }
    }
    // Small things that grow or lie around in front.
    for (int i = 0; i < 13; ++i) {
      const int x = 40 + i * 23 + (i * 13) % 11, y = int(nearHill(x)) + 9 + (i * 7) % 15;
      if (std::abs(x - 180) < 72)
        continue;
      if (winter) {
        halo(to, x, y, 2.5f, 0xffffff, .7f * bright);
      } else if (w.season == Spring) {
        const Colour petal = seen(i % 3 == 0 ? Colour(0xff9cc4) : i % 3 == 1 ? Colour(0xffffff) : Colour(0xc8a2ff), 0);
        Brush::line(to, x, y + 4, x, y, .5f, seen(0x4f9a48, 0).pixel(), 1);
        for (int k = 0; k < 5; ++k)
          Brush::disc(to, x + 1.7f * std::cos(k * 1.257f), y + 1.7f * std::sin(k * 1.257f), 1.1f, petal.pixel(), 1);
        Brush::disc(to, x, y, .9f, seen(0xffcf5a, 0).pixel(), 1);
      } else if (w.season == Summer) {
        for (int k = -2; k <= 2; ++k)
          Brush::line(to, x + k * 1.2f, y + 3, x + k * 2.3f, y - 4 + std::abs(k), .45f, seen(k % 2 ? 0x3f8a3c : 0x9ad65a, 0).pixel(), .9f);
      } else {
        const Colour leaf = seen(i % 3 == 0 ? Colour(0xe8863c) : i % 3 == 1 ? Colour(0xd05a3a) : Colour(0xf0b84a), 0);
        Brush::line(to, x - 2.4f, y + 1, x + 2.4f, y - 1.2f, 1.3f, leaf.pixel(), 1);
        Brush::line(to, x - 3.5f, y + 1.5f, x + 2, y - 1, .3f, leaf.lit(.6f).pixel(), .8f);
      }
    }
  }
};
