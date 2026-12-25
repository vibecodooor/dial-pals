#pragma once
#include <cstdint>
#include <cstring>

// A character is one read-only block of memory: drawings, measurements and a wardrobe. studio/pack.py
// writes it. All measurements are in units of the stage, 192 wide and 208 high. The soles stand on
// row 200 and the middle is column 96. A unit is 9/8 of a screen pixel.
struct Anatomy {
  enum Flag : uint8_t { FreeArms = 1, Profile = 2, FacesLeft = 4 };
  uint8_t top, cap;            // Row and column of the crown, without the ears.
  uint8_t chin, bottom, foot;  // Rows of the chin and the soles, and the column between the feet.
  uint8_t earX[2], earY[2];    // Where the ears grow, left and right in the picture. 0 hides one.
  int8_t earU[2], earV[2];     // From there to the tip.
  uint8_t earW[2];             // Half the width of an upright ear. Under a hanging ear: the first empty row.
  uint8_t hatX, hatY;          // Middle of the brim of a hat.
  int8_t hatTurn;              // Its slant in degrees, clockwise.
  uint8_t tailX, tailY;        // Where the tail comes out from behind him. 0 if there is nothing to wag.
  int8_t tailU, tailV;         // From there to the tip.
  uint8_t flags;
};
static_assert(sizeof(Anatomy) == 23);

struct Sprite {
  int width, height;
  int px, py; // The point that is pinned to him.
  int tx, ty; // From there to the bobble.
  const uint16_t *colour;
  const uint8_t *alpha; // 0 to 16.
};
enum class Item { Santa, Nightcap, Party, Snowball, Goldball, HelperA, HelperB, HelperC, Count };

struct Cast {
  enum class Ears : uint8_t { None, Hanging, Upright };
  struct Header {
    char magic[4];
    uint32_t bytes;
    char id[12], name[20];
    uint16_t width, height; // Of a drawing, in texels.
    uint16_t detail;        // Texels for one unit of the stage, times 256.
    uint8_t poses;
    Ears ears;
    uint8_t armTop, armBottom, armOut, spare; // Rows where the arms hang, and their distance from the middle.
    // Where a finger finds him, in screen pixels.
    int16_t headX, headY, headRX, headRY, earTop, earBottom, earInner, earOuter, bodyTop, bodyBottom, bodyHalf;
    int16_t cheek; // Half the width of his face at the mouth, in units of the stage.
    uint32_t palette, anatomy, drawings, wardrobe; // Offsets from the start of the block.
  };
  struct Entry {
    uint16_t width, height;
    int16_t px, py, tx, ty;
    uint32_t at; // Colours, then alpha.
  };
  static constexpr int fewest = 73, all = 88; // Older characters lack speech, sleep and some fun.

  const uint8_t *data = nullptr;
  const Header *head = nullptr;
  const Anatomy *anatomy = nullptr;
  uint32_t ink[256]; // The palette, with room between the channels for blending.

  static bool valid(const void *block) {
    const Header &h = *static_cast<const Header *>(block);
    return !memcmp(h.magic, "PAL1", 4) && h.poses >= fewest && h.width && h.width <= 216 && h.height && h.height <= 240 &&
           h.detail && memchr(h.id, 0, sizeof(h.id)) && memchr(h.name, 0, sizeof(h.name));
  }
  // An interrupted flash leaves a character that is only whole at its front. So every run of every drawing is
  // followed once, before anybody is allowed to move in.
  static bool whole(const void *block) {
    const auto *data = static_cast<const uint8_t *>(block);
    const Header &h = *static_cast<const Header *>(block);
    auto fits = [&](uint32_t at, uint32_t size) { return at <= h.bytes && size <= h.bytes - at; };
    if (!valid(block) || !fits(h.palette, 512) || !fits(h.anatomy, h.poses * sizeof(Anatomy)) || !fits(h.drawings, h.poses * 4) ||
        !fits(h.wardrobe, int(Item::Count) * sizeof(Entry)) || h.palette % 2 || h.drawings % 4 || h.wardrobe % 4)
      return false;
    for (int i = 0; i < int(Item::Count); ++i) {
      const Entry &e = reinterpret_cast<const Entry *>(data + h.wardrobe)[i];
      if (e.width > 360 || e.height > 360 || !fits(e.at, e.width * e.height * 3))
        return false;
    }
    for (int pose = 0; pose < h.poses; ++pose) {
      uint32_t at = reinterpret_cast<const uint32_t *>(data + h.drawings)[pose];
      if (!fits(at, 2) || data[at] + data[at + 1] > h.height)
        return false;
      const int rows = data[at + 1];
      at += 2;
      for (int row = 0, x = 0; row < rows;) {
        if (!fits(at, 1))
          return false;
        const uint8_t op = data[at++];
        const int kind = op >> 6, size = (op & 63) + (kind == 3 ? 63 : 0), bytes = kind == 2 ? 2 * size : kind ? size : 0;
        if (!op) {
          ++row, x = 0;
          continue;
        }
        x += size;
        if (x > h.width || !fits(at, bytes))
          return false;
        at += bytes;
      }
    }
    return true;
  }
  // Several characters one after another, as dial.py collects them. The first 16 bytes tell how long it is.
  template <class Add> static void each(const uint8_t *block, uint32_t size, Add add) {
    for (uint32_t at = 16; at + sizeof(Header) < size;) {
      const uint32_t bytes = reinterpret_cast<const Header *>(block + at)->bytes;
      if (!valid(block + at) || bytes < sizeof(Header) || bytes > size - at || !whole(block + at))
        return;
      add(block + at);
      at += (bytes + 15) & ~15u;
    }
  }
  bool open(const void *block) {
    if (!block || !valid(block))
      return false;
    data = static_cast<const uint8_t *>(block);
    head = reinterpret_cast<const Header *>(data);
    anatomy = reinterpret_cast<const Anatomy *>(data + head->anatomy);
    const auto *colours = reinterpret_cast<const uint16_t *>(data + head->palette);
    for (int i = 0; i < 256; ++i)
      ink[i] = (colours[i] | uint32_t(colours[i]) << 16) & 0x07e0f81f;
    return true;
  }
  bool rich() const { return head->poses >= all; }
  const uint8_t *drawing(int pose) const {
    return data + reinterpret_cast<const uint32_t *>(data + head->drawings)[pose];
  }
  Sprite item(Item which) const {
    const Entry &e = reinterpret_cast<const Entry *>(data + head->wardrobe)[int(which)];
    const uint8_t *at = data + e.at;
    return {e.width, e.height, e.px, e.py, e.tx, e.ty, reinterpret_cast<const uint16_t *>(at), at + e.width * e.height * 2};
  }
};
inline Cast cast; // Whoever lives in the dial right now.
