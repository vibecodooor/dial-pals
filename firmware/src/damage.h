#pragma once
#include "face.h"

// Repaint only the parts that moved since the last frame, at their old and new positions.
struct Damage {
  Patch last[Face::Slots];
  uint16_t dots[60] = {};
  unsigned laid = 0;

  template <class Mark> void update(Mark mark, const Face &face, bool full) {
    int turned = 0;
    for (int i = 0; i < 60; ++i)
      turned += dots[i] != face.dots[i];
    if (full || laid != face.laid || turned > 10) {
      mark(0, 0, Face::W - 1, Face::W - 1);
    } else {
      // On the dial, starting a separate display window costs more than a few thousand pixels.
      Patch windows[12];
      int count = 0;
      bool overflow = false;
      auto collect = [&](int x, int y, int r, int b) {
        Patch next{x, y, r, b, 0};
        for (int i = 0; i < count;) {
          const Patch &p = windows[i];
          Patch joined{std::min(next.left, p.left), std::min(next.top, p.top),
                       std::max(next.right, p.right), std::max(next.bottom, p.bottom), 0};
          if (area(joined) <= area(p) + area(next) + 3000) {
            next = joined;
            windows[i] = windows[--count];
          } else {
            ++i;
          }
        }
        if (count < 12)
          windows[count++] = next;
        else
          overflow = true;
      };
      if (face.strip >= 0)
        collect(0, Face::edge(face.strip), Face::W - 1, Face::edge(face.strip + 1) - 1);
      for (int i = 0; i < 60 && turned; ++i)
        if (dots[i] != face.dots[i]) {
          int x, y;
          Face::dot(i, x, y);
          collect(x - 4, y - 4, x + 4, y + 4);
        }
      for (int i = 0; i < Face::Slots; ++i)
        change(collect, last[i], face.patch[i]);
      if (overflow)
        mark(0, 0, Face::W - 1, Face::W - 1);
      else
        for (int i = 0; i < count; ++i) {
          const Patch &p = windows[i];
          mark(p.left, p.top, p.right, p.bottom);
        }
    }
    std::copy_n(face.patch, int(Face::Slots), last);
    std::copy_n(face.dots, 60, dots);
    laid = face.laid;
  }

private:
  static int area(const Patch &p) { return (p.right - p.left + 1) * (p.bottom - p.top + 1); }
  static bool shown(const Patch &p) { return p.right >= p.left && p.bottom >= p.top; }
  template <class Mark> static void change(Mark mark, const Patch &a, const Patch &b) {
    if (a.look == b.look && a.left == b.left && a.top == b.top && a.right == b.right &&
        a.bottom == b.bottom)
      return;
    const bool near = shown(a) && shown(b) && a.left <= b.right && b.left <= a.right &&
                      a.top <= b.bottom && b.top <= a.bottom;
    if (near) {
      mark(std::min(a.left, b.left), std::min(a.top, b.top), std::max(a.right, b.right),
           std::max(a.bottom, b.bottom));
    } else {
      for (const Patch *p : {&a, &b})
        if (shown(*p))
          mark(p->left, p->top, p->right, p->bottom);
    }
  }
};
