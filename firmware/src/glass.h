#pragma once
#include "face.h"

// A round lens of frosted glass over the scene. Everything that only depends on the scenery is
// worked out ahead of time on the second core. A page that opens repaints just the ring that moves.
struct Glass {
  static constexpr int W = Face::W, radius = 174, bevel = 18, shade = 7;
  static constexpr int cells = 90, step = W / cells;
  static constexpr int bubbleY = 43, bubbleR = 29;
  static constexpr size_t frameBytes = W * W * 2, softBytes = cells * cells * 3 * 2;

  // The glass in the light of one lamp.
  struct Pane {
    int lamp;
    uint16_t *sheet = nullptr; // The softened scene, edge to edge.
    uint16_t *still = nullptr; // Scene, sheet, rim and bubble of a page at rest.
    std::atomic<unsigned> scenery{0};
  };
  Face &face;
  Pane panes[2] = {{Face::mint}, {Face::gold}};
  uint8_t *soft = nullptr; // Two layers of cells x cells x 3 for the blur.

  explicit Glass(Face &f) : face(f) {}

  // ---- The frosted sheet ----

  static int level(float v) { return v < 0 ? 0 : v > 255 ? 255 : int(v); }
  void box(const uint8_t *from, uint8_t *to, int along, int across) {
    constexpr int reach = 5, size = 2 * reach + 1;
    for (int line = 0; line < cells; ++line)
      for (int c = 0; c < 3; ++c) {
        const uint8_t *in = from + line * across + c;
        uint8_t *out = to + line * across + c;
        int sum = 0;
        for (int i = -reach; i <= reach; ++i)
          sum += in[std::clamp(i, 0, cells - 1) * along];
        for (int i = 0; i < cells; ++i) {
          out[i * along] = (sum + size / 2) / size;
          sum += in[std::min(i + reach + 1, cells - 1) * along] - in[std::max(i - reach, 0) * along];
        }
      }
  }
  void melt(const Pane &pane) {
    uint8_t *a = soft, *b = soft + cells * cells * 3;
    for (int y = 0; y < cells; ++y)
      for (int x = 0; x < cells; ++x) {
        int sum[3] = {};
        for (int j = 0; j < step; ++j)
          for (int i = 0; i < step; ++i) {
            const uint16_t p = face.backdrop[(y * step + j) * W + x * step + i];
            sum[0] += p >> 11 << 3, sum[1] += (p >> 5 & 63) << 2, sum[2] += (p & 31) << 3;
          }
        for (int c = 0; c < 3; ++c)
          a[(y * cells + x) * 3 + c] = sum[c] / (step * step);
      }
    for (int pass = 0; pass < 2; ++pass) {
      box(a, b, 3, cells * 3);
      box(b, a, cells * 3, 3);
    }
    // Richer colour, less light, and two soft lamps so that the glass has depth.
    const float lamp[3] = {float(pane.lamp >> 16 & 255), float(pane.lamp >> 8 & 255), float(pane.lamp & 255)};
    for (int y = 0; y < cells; ++y)
      for (int x = 0; x < cells; ++x) {
        uint8_t *p = a + (y * cells + x) * 3;
        const float u = (x - 45) / 45.f, v = (y - 45) / 45.f, grey = p[0] * .3f + p[1] * .59f + p[2] * .11f;
        const float cool = std::exp(-((u + .5f) * (u + .5f) + (v + .75f) * (v + .75f)) * 2.2f);
        const float warm = std::exp(-((u - .45f) * (u - .45f) + (v - .95f) * (v - .95f)) * 2.6f);
        static constexpr float base[3] = {9, 13, 31}, ice[3] = {120, 170, 235};
        for (int c = 0; c < 3; ++c)
          p[c] = level((grey + (p[c] - grey) * 1.4f) * .58f + base[c] + cool * .20f * ice[c] + warm * .17f * lamp[c]);
      }
    spreadOut(a, pane.sheet);
  }
  static void spreadOut(const uint8_t *cell, uint16_t *sheet) {
    static constexpr uint8_t grain[16] = {0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5};
    for (int y = 0; y < W; ++y) {
      const int fy = std::max(0, y * 2 + 1 - step), row = std::min(fy / (2 * step), cells - 2);
      const int py = std::min(fy - row * 2 * step, 2 * step);
      const uint8_t *top = cell + row * cells * 3, *low = top + cells * 3;
      for (int x = 0; x < W; ++x) {
        const int fx = std::max(0, x * 2 + 1 - step), at = std::min(fx / (2 * step), cells - 2);
        const int px = std::min(fx - at * 2 * step, 2 * step), i = at * 3;
        auto channel = [&](int c) { // Eight times too bright twice, which leaves room for the grain.
          return (top[i + c] * (2 * step - px) + top[i + 3 + c] * px) * (2 * step - py) +
                 (low[i + c] * (2 * step - px) + low[i + 3 + c] * px) * py;
        };
        const int d = grain[(y & 3) * 4 + (x & 3)] * 32;
        sheet[y * W + x] = std::min(31, (channel(0) + d) >> 9) << 11 |
                           std::min(63, (channel(1) + d / 2) >> 8) << 5 | std::min(31, (channel(2) + d) >> 9);
      }
    }
  }
  void prepare(Pane &pane) {
    const unsigned wanted = face.scenery;
    melt(pane);
    rows(pane.still, pane.sheet, nullptr, {180, 180, float(radius), float(bevel)}, 0, W);
    Brush::drop(pane.still, 180, bubbleY, bubbleR, bubbleR, 0xffff, .16f);
    pane.scenery = wanted;
  }
  bool stale(const Pane &pane) const { return pane.scenery != face.scenery; }

  // The worker gives each lamp back as soon as its whole picture is ready.
  void prepareAhead() {
    if (!face.glazing)
      return;
    for (Pane &p : panes)
      prepare(p);
    face.glazing = false;
  }

  Pane &pane(int lamp) {
    Pane &p = panes[lamp == panes[1].lamp];
#ifdef ARDUINO
    while (worker && stale(p))
      delay(1);
#endif
    if (!worker && stale(p))
      prepare(p);
    return p;
  }
#ifdef ARDUINO
  TaskHandle_t worker = nullptr;
  void start() {
    auto work = [](void *ctx) {
      auto &self = *static_cast<Glass *>(ctx);
      for (;;) {
        ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
        self.prepareAhead();
        self.face.paintAhead();
      }
    };
    if (xTaskCreatePinnedToCore(work, "glass", 4096, this, 1, &worker, 0) != pdPASS)
      worker = nullptr;
    face.worker = worker != nullptr;
  }
  unsigned requested = 0;
  void update() {
    if (!worker)
      return;
    if (requested != face.scenery) {
      requested = face.scenery;
      face.glazing = true;
    } else if (face.change != Face::Change::Asked) {
      return;
    }
    xTaskNotifyGive(worker);
  }
#else
  static constexpr bool worker = false;
#endif

  // ---- The lens ----

  struct Lens {
    float x, y, r, deep; // Centre, radius, and how far the edge bends the light.
  };
  // What each row holds after the last frame: scene, ring, sheet, ring, scene. "Soiled" is the part
  // that something else painted over.
  struct Row {
    int16_t out0 = 0, in0 = 0, in1 = 0, out1 = W, soil0 = W, soil1 = 0;
  } row[W];

  struct Area {
    int left = 0, top = 0, right = W - 1, bottom = W - 1;
    Area with(Area other) const {
      return {std::max(0, std::min(left, other.left)), std::max(0, std::min(top, other.top)),
              std::min(W - 1, std::max(right, other.right)), std::min(W - 1, std::max(bottom, other.bottom))};
    }
  } painted;

  void forget() {
    std::fill(row, row + W, Row{});
    painted = {}; // The first frame replaces the whole scene.
  }
  void soil(int left, int top, int right, int bottom) {
    painted = painted.with({left, top, right, bottom});
    for (int y = std::max(0, top); y <= std::min(W - 1, bottom); ++y) {
      row[y].soil0 = std::min<int>(row[y].soil0, std::max(0, left));
      row[y].soil1 = std::max<int>(row[y].soil1, std::min(W, right + 1));
    }
  }
  // Copies [a, b) except where [va, vb) is already right and clean.
  HOT static void mend(uint16_t *to, const uint16_t *from, int a, int b, int va, int vb, const Row &old) {
    auto put = [&](int p, int q) {
      p = std::max(p, a), q = std::min(q, b);
      if (q > p)
        std::memcpy(to + p, from + p, (q - p) * 2);
    };
    if (vb <= va)
      return put(a, b);
    put(a, va);
    put(vb, b);
    put(std::max<int>(old.soil0, va), std::min<int>(old.soil1, vb));
  }
  HOT void rows(uint16_t *to, const uint16_t *sheet, Row *state, Lens lens, int from, int end) const {
    const float far = lens.r + shade, near = lens.r - lens.deep;
    auto cut = [&](float r, float dy, int &a, int &b) {
      const float flat = r * r - dy * dy;
      a = b = std::clamp(int(lens.x), 0, W);
      if (r <= 0 || flat <= 0)
        return;
      const float half = std::sqrt(flat);
      a = std::clamp(int(lens.x - half) + 1, 0, W);
      b = std::clamp(int(lens.x + half) + 1, a, W);
    };
    for (int y = from; y < end; ++y) {
      const float dy = y - lens.y;
      int out0, out1, in0, in1;
      cut(far, dy, out0, out1);
      cut(near, dy, in0, in1);
      const Row old = state ? state[y] : Row{};
      const int at = y * W;
      mend(to + at, face.backdrop + at, 0, out0, 0, old.out0, old);
      mend(to + at, face.backdrop + at, out1, W, old.out1, W, old);
      mend(to + at, sheet + at, in0, in1, old.in0, old.in1, old);
      rim(to + at, sheet + at, lens, y, out0, in0);
      rim(to + at, sheet + at, lens, y, in1, out1);
      if (state)
        state[y] = {int16_t(out0), int16_t(in0), int16_t(in1), int16_t(out1), W, 0};
    }
  }
  // Light bends at the edge, collects in a thin line and leaves a small shadow outside. The distance
  // comes from the square of the radius, which spares a root for every pixel.
  HOT void rim(uint16_t *to, const uint16_t *sheet, const Lens &lens, int y, int from, int end) const {
    const float dy = y - lens.y, flat = lens.r * lens.r - dy * dy, inverse = 1 / lens.r, half = .5f * inverse;
    const float bend = 1 / std::max(1.f, lens.deep);
    const uint16_t *scene = face.backdrop + y * W;
    for (int x = from; x < end; ++x) {
      const float dx = x - lens.x, s = (flat - dx * dx) * half, t = s + s * s * half;
      if (t <= -.5f) {
        const float away = 1 + t * (1.f / shade);
        const int part = away > 0 ? int(13.4f * away * away + .5f) : 0;
        const uint32_t c = Brush::blend(Brush::spread(scene[x]), 0, part);
        to[x] = c | c >> 16;
        continue;
      }
      const float away = inverse * (1 + t * inverse), nx = dx * away, ny = dy * away;
      const float lit = nx * Brush::lightX + ny * Brush::lightY, cube = lit * lit * lit, hi = lit > 0 ? cube : -.5f * cube;
      const float u = std::max(0.f, 1 - t * bend);
      uint32_t c = Brush::spread(sheet[x]);
      if (const int part = int(u * u * 24 + .5f)) {
        const float pull = 58 * u * u;
        const int sx = std::clamp(int(x - nx * pull), 0, W - 1), sy = std::clamp(int(y - ny * pull), 0, W - 1);
        c = Brush::blend(c, Brush::spread(face.backdrop[sy * W + sx]), part);
      }
      if (t < .5f)
        c = Brush::blend(Brush::spread(scene[x]), c, int((t + .5f) * 32));
      const float glow = u * u * u * (.06f + .26f * hi), edge = 1 - std::abs(t - .9f) * .62f;
      const float white = edge > 0 ? glow + (1 - glow) * edge * (.20f + .75f * hi) : glow;
      c = Brush::blend(c, 0x07e0f81f, white >= 1 ? 32 : int(white * 32 + .5f));
      to[x] = c | c >> 16;
    }
  }
  void lens(uint16_t *to, const Pane &pane, float x, float y, float r) {
    const Lens at{x, y, std::max(3.f, r), std::min(11.f, r * .4f)};
    const float reach = at.r + shade + 1;
    const Area lens{int(x - reach), int(y - reach), int(x + reach), int(y + reach)};
    const Area dirty = painted.with(lens);
    painted = lens;
    dial::cores.split(dirty.top, dirty.bottom + 1, 24, [&](int from, int end) { rows(to, pane.sheet, row, at, from, end); });
  }
  void rest(uint16_t *to, const Pane &pane) {
    dial::cores.split(0, W, 24, [&](int from, int end) {
      std::memcpy(to + from * W, pane.still + from * W, (end - from) * W * 2);
    });
    forget();
  }
};
