#pragma once
#include <cstdint>
#include <cstdio>

// The time of day around him. The computer sends it about once a minute. Without it his own clock
// keeps counting from the last message.
enum class Phase : uint8_t { Dawn, Day, Dusk, Evening, Night };
enum class Hat : uint8_t { None, Santa, Nightcap, Party };
enum Season : uint8_t { Winter, Spring, Summer, Autumn };

struct Habit {
  uint8_t bright, dim; // Backlight awake and asleep, in percent.
  uint32_t awake;      // How long he stays up without company, in milliseconds.
  int sky, horizon, dot, tick;
};
constexpr Habit habits[] = {
    {55, 14, 600000, 0x141a44, 0x6b3a58, 0x4a3560, 0xd98aa0},  // Dawn
    {70, 20, 1500000, 0x0d2a58, 0x2b6c94, 0x2f5f8c, 0x8fd0f0}, // Day
    {60, 16, 900000, 0x1a1a48, 0x7c4238, 0x5a3a50, 0xf0a05a},  // Dusk
    {50, 12, 480000, 0x0a0f2c, 0x262a62, 0x2b2f62, 0x7a72c4},  // Evening
    {28, 6, 90000, 0x060918, 0x121a40, 0x1d2546, 0x3f4f86},    // Night
};

// What stands around him.
struct World {
  Phase phase = Phase::Evening;
  uint8_t season = Autumn, orb = 0; // The sun or moon goes round the ring once a day.
  bool light = false, festive = false;
  bool sameLand(const World &o) const { return phase == o.phase && season == o.season && festive == o.festive; }
  bool sameSky(const World &o) const { return orb == o.orb && light == o.light; }
};

struct Day {
  enum Flag { Quiet = 1, Advent = 2, Christmas = 4, NewYear = 8 };
  static constexpr int morning = 420, bedtime = 1350;
  int minute = 1200, rise = 420, set = 1080, season = Autumn, helpers = 0;
  unsigned flags = 0;
  bool here = true, known = false;
  uint32_t at = 0;

  // "minute sunrise sunset season flags here helpers"
  bool read(const char *text, uint32_t now) {
    int m, r, s, q, present, lambs;
    unsigned f;
    char extra;
    if (sscanf(text, "%4d %4d %4d %1d %2u %1d %1d %c", &m, &r, &s, &q, &f, &present, &lambs,
               &extra) != 7 ||
        m < 0 || m >= 1440 || r < 0 || r >= s || s >= 1440 || q < 0 || q > 3 || f > 15 ||
        present < 0 || present > 1 || lambs < 0 || lambs > 3)
      return false;
    minute = m, rise = r, set = s, season = q, flags = f, here = present, helpers = lambs;
    known = true;
    at = now;
    return true;
  }
  // Keep the part of the minute left over, even across a wrap of the millisecond clock.
  void advance(uint32_t now) {
    if (!known || now - at < 60000)
      return;
    const uint32_t elapsed = (now - at) / 60000;
    at += elapsed * 60000;
    minute += elapsed;
    if (minute >= 1440) {
      minute %= 1440;
      flags &= Quiet; // Only the computer knows the next holiday.
    }
  }
  int clock(uint32_t now) const { return (minute + (now - at) / 60000) % 1440; }
  bool light(uint32_t now) const { return clock(now) >= rise && clock(now) < set; }
  Phase phase(uint32_t now) const {
    const int t = clock(now);
    if (t >= bedtime || t < (known ? morning : rise - 40))
      return Phase::Night;
    return t < rise + 50 ? Phase::Dawn
           : t < set - 50 ? Phase::Day
           : t < set + 40 ? Phase::Dusk
                          : Phase::Evening;
  }
  const Habit &habit(uint32_t now) const { return habits[int(phase(now))]; }
  World world(uint32_t now) const {
    return {phase(now), uint8_t(season), uint8_t(clock(now) / 6), light(now),
            (flags & (Advent | Christmas)) != 0};
  }
  bool meal(uint32_t now) const {
    const int t = clock(now);
    return (t >= 420 && t < 540) || (t >= 710 && t < 820) || (t >= 1080 && t < 1170);
  }
  bool snowing(uint32_t now) const {
    return known && season == Winter && ((flags & Christmas) || clock(now) / 60 % 3 == 0);
  }
  // How long he has been asleep after so much time alone. Zero while he is up.
  uint32_t slept(uint32_t alone, uint32_t now, bool online) const {
    const bool company = online && here;
    const bool naps = (known || company) && phase(now) != Phase::Night;
    const uint32_t awake = naps || company ? habit(now).awake : 60000;
    if (naps)
      alone %= awake + (known ? 120000 : 300000);
    return alone > awake ? alone - awake : 0;
  }
  Hat hat(bool asleep, uint32_t now) const {
    return !known                                    ? Hat::None
           : flags & Christmas                       ? Hat::Santa
           : flags & NewYear                         ? Hat::Party
           : asleep && phase(now) == Phase::Night    ? Hat::Nightcap
           : (flags & Advent) && clock(now) / 60 % 2 ? Hat::Santa
                                                     : Hat::None;
  }
};
