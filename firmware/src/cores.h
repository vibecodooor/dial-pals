#pragma once
#include <algorithm>
#include <atomic>
#ifdef ARDUINO
#include <Arduino.h>
#include <esp_attr.h>
#define HOT IRAM_ATTR  // Runs from fast memory instead of flash.
#else
#define HOT
#endif

namespace dial {
// Shares work between both cores of the dial. Call it only from the loop task. Without the second
// core, and in native tests, everything simply runs in order.
struct Cores {
#ifdef ARDUINO
  TaskHandle_t helper = nullptr;
  SemaphoreHandle_t ready = nullptr;
  void (*job)(void *) = nullptr;
  void *context = nullptr;

  void start() {
    ready = xSemaphoreCreateBinary();
    auto work = [](void *ctx) {
      auto &self = *static_cast<Cores *>(ctx);
      for (;;) {
        ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
        self.job(self.context);
        xSemaphoreGive(self.ready);
      }
    };
    if (!ready || xTaskCreatePinnedToCore(work, "helper", 4096, this, 2, &helper, 0) != pdPASS)
      helper = nullptr;
  }
#else
  static constexpr void *helper = nullptr;
#endif
  // Runs both at once. Returns how many microseconds later the first one was done.
  template <class First, class Second> int together(First first, Second second) {
    if (!helper) {
      first();
      second();
      return 0;
    }
#ifdef ARDUINO
    uint32_t done = 0;
    auto timed = [&] {
      first();
      done = micros();
    };
    context = &timed;
    job = [](void *ctx) { (*static_cast<decltype(timed) *>(ctx))(); };
    xTaskNotifyGive(helper);
    second();
    const uint32_t mine = micros();
    xSemaphoreTake(ready, portMAX_DELAY);
    return int(done - mine);
#endif
    return 0;
  }
  // Both cores take small pieces of [from, end) until nothing is left.
  template <class Each> void split(int from, int end, int step, Each each) {
    std::atomic<int> next{from};
    auto take = [&] {
      for (int at; (at = next.fetch_add(step)) < end;)
        each(at, std::min(at + step, end));
    };
    together(take, take);
  }
};
inline Cores cores;
}  // namespace dial
