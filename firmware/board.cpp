// The Waveshare ESP32-S3-Knob-Touch-LCD-1.8: display, touch, knob, motor and backlight.
// Based on Dial Kit by mikebrits, MIT License. See licenses/dial-kit.txt.
#include "board.h"
#include "src/cores.h"
#include <Arduino.h>
#include <Wire.h>
#include <hal/usb_serial_jtag_ll.h>
#include <Arduino_GFX_Library.h>
#include <driver/spi_master.h>
#include <soc/gpio_reg.h>
#include <atomic>
#include "panel.h"

// ---- Pins ----
static const int LCD_CS = 14, LCD_SCK = 13, LCD_D0 = 15, LCD_D1 = 16, LCD_D2 = 17, LCD_D3 = 18;
static const int LCD_RST = 21, LCD_BL = 47;
static const int I2C_SDA = 11, I2C_SCL = 12;
static const int TP_INT = 9, TP_RST = 10;
static const int ENC_A = 8, ENC_B = 7;
static const uint8_t TOUCH_ADDR = 0x15, HAPTIC_ADDR = 0x5A;
static const uint8_t HAPTIC_CLAMP = 70;  // motor drive level (DRV2605 overdrive clamp), see hapticInit
static const int W = 360;

// ---- Display ----
// Arduino_GFX sends the panel's start-up sequence and sets the drawing window. The pixels go through
// an SPI device of our own that streams them by DMA. The bus is "shared" so that Arduino_GFX does
// not lock it for itself.
Arduino_DataBus *bus = new Arduino_ESP32QSPI(LCD_CS, LCD_SCK, LCD_D0, LCD_D1, LCD_D2, LCD_D3, true);
Arduino_TFT *panel = new Arduino_ST77916(bus, LCD_RST, 0, true, W, W, 0, 0, 0, 0,
                                         st77916_knob_init_operations, sizeof(st77916_knob_init_operations));
static const int BUF_LINES = 60;
static const int PIXEL_CLOCK = 80000000;  // Commands stay at 40 MHz.
static uint8_t *strips[2];

static bool hapticOk = false;
static int brightness = 80;
static std::atomic<int32_t> encDelta{0};

static int clampi(int v, int lo, int hi) { return v < lo ? lo : (v > hi ? hi : v); }

static bool i2cWrite(uint8_t addr, uint8_t reg, uint8_t val) {
  Wire.beginTransmission(addr);
  Wire.write(reg);
  Wire.write(val);
  return Wire.endTransmission() == 0;
}

static int i2cRead(uint8_t addr, uint8_t reg) {
  Wire.beginTransmission(addr);
  Wire.write(reg);
  if (Wire.endTransmission(false) != 0) return -1;
  if (Wire.requestFrom(addr, (uint8_t)1) != 1) return -1;
  return Wire.read();
}

static void hapticInit() {
  if (i2cRead(HAPTIC_ADDR, 0x00) < 0) return;
  i2cWrite(HAPTIC_ADDR, 0x01, 0x00);
  int fb = i2cRead(HAPTIC_ADDR, 0x1A);
  if (fb >= 0) i2cWrite(HAPTIC_ADDR, 0x1A, (uint8_t)(fb | 0x80));  // LRA mode
  int c3 = i2cRead(HAPTIC_ADDR, 0x1D);
  if (c3 >= 0) i2cWrite(HAPTIC_ADDR, 0x1D, (uint8_t)(c3 | 0x01));  // open-loop LRA
  i2cWrite(HAPTIC_ADDR, 0x03, 6);
  // Drive the motor at about half the chip's default level (140). At full
  // strength each click pulls the supply down enough to dim the backlight
  // for a moment, which shows as a flicker.
  i2cWrite(HAPTIC_ADDR, 0x17, HAPTIC_CLAMP);
  hapticOk = true;
}

// Up to 8 sequence slots (effect ids; 0x80|n = wait n*10 ms).
static void hapticSeq(const uint8_t *seq, int n, bool skipIfBusy) {
  if (!hapticOk) return;
  if (skipIfBusy && i2cRead(HAPTIC_ADDR, 0x0C) > 0) return;
  i2cWrite(HAPTIC_ADDR, 0x0C, 0);
  for (int i = 0; i < 8; i++) i2cWrite(HAPTIC_ADDR, 0x04 + i, i < n ? seq[i] : 0);
  i2cWrite(HAPTIC_ADDR, 0x0C, 1);
}
static void hapticTap() { static const uint8_t s[] = {4}; hapticSeq(s, 1, false); }

static void touchInit() {
  pinMode(TP_INT, INPUT_PULLUP);
  pinMode(TP_RST, OUTPUT);
  digitalWrite(TP_RST, HIGH); delay(10);
  digitalWrite(TP_RST, LOW); delay(10);
  digitalWrite(TP_RST, HIGH); delay(50);
  i2cWrite(TOUCH_ADDR, 0xFE, 0x01);  // no auto-sleep
  i2cWrite(TOUCH_ADDR, 0xFA, 0x60);  // report position continuously
}

// A bus error is not a lifted finger. It must never end a touch.
static int touchContacts(int &x, int &y) {
  Wire.beginTransmission(TOUCH_ADDR);
  Wire.write(0x02);
  if (Wire.endTransmission(false) != 0) return -1;
  if (Wire.requestFrom(TOUCH_ADDR, (uint8_t)5) != 5) return -1;
  uint8_t n = Wire.read();
  uint8_t xh = Wire.read(), xl = Wire.read(), yh = Wire.read(), yl = Wire.read();
  x = ((xh & 0x0F) << 8) | xl;
  y = ((yh & 0x0F) << 8) | yl;
  return n & 0x0F;
}

// Knob: a clockwise click pulses A low, anticlockwise pulses B low.
static void encoderTask(void *) {
  uint8_t lowA = 0, lowB = 0;
  for (;;) {
    bool a = digitalRead(ENC_A), b = digitalRead(ENC_B);
    if (!a) { if (lowA < 255) lowA++; } else { if (lowA) encDelta++; lowA = 0; }
    if (!b) { if (lowB < 255) lowB++; } else { if (lowB) encDelta--; lowB = 0; }
    vTaskDelay(1);
  }
}

static spi_device_handle_t dmaDev;
static spi_transaction_ext_t dmaTrans[8];
static int dmaQueued = 0;
static const size_t DMA_CHUNK = 16384;  // the bus was set up for at most ~16 KB per transfer

// Runs when a DMA transfer finishes. The last chunk of a strip ends the write.
static void dmaDone(spi_transaction_t *t) {
  if (t->user) REG_WRITE(GPIO_OUT_W1TS_REG, 1UL << LCD_CS);  // CS high
}

static bool dmaInit() {
  spi_device_interface_config_t cfg = {};
  cfg.command_bits = 8;
  cfg.address_bits = 24;
  cfg.mode = 0;
  cfg.clock_source = SPI_CLK_SRC_DEFAULT;
  cfg.clock_speed_hz = PIXEL_CLOCK;
  cfg.spics_io_num = -1;  // CS is driven by hand, like Arduino_GFX does
  cfg.flags = SPI_DEVICE_HALFDUPLEX;
  cfg.queue_size = 8;
  cfg.post_cb = dmaDone;
  return spi_bus_add_device(SPI2_HOST, &cfg, &dmaDev) == ESP_OK;
}

static void dmaDrain() {
  spi_transaction_t *done;
  while (dmaQueued) {
    spi_device_get_trans_result(dmaDev, &done, portMAX_DELAY);
    dmaQueued--;
  }
}

// Queues pixels for the window that is open. The buffer has to stay untouched until dmaDrain().
static void streamDma(uint8_t *p, size_t left) {
  REG_WRITE(GPIO_OUT_W1TC_REG, 1UL << LCD_CS);  // CS low for the pixel stream
  for (int n = 0; left; n++) {
    size_t len = left > DMA_CHUNK ? DMA_CHUNK : left;
    spi_transaction_ext_t &t = dmaTrans[n];
    memset(&t, 0, sizeof(t));
    if (n == 0) {
      t.base.flags = SPI_TRANS_MODE_QIO;
      t.base.cmd = 0x32;       // quad pixel write
      t.base.addr = 0x003C00;  // "memory write continue"
    } else {
      t.base.flags = SPI_TRANS_MODE_QIO | SPI_TRANS_VARIABLE_CMD | SPI_TRANS_VARIABLE_ADDR |
                     SPI_TRANS_VARIABLE_DUMMY;  // plain continuation, no command
    }
    t.base.tx_buffer = p;
    t.base.length = len * 8;
    t.base.user = (void *)(uintptr_t)(len == left);  // last chunk of this strip
    spi_device_queue_trans(dmaDev, &t.base, portMAX_DELAY);
    dmaQueued++;
    p += len;
    left -= len;
  }
}

HOT static void copySwapped(uint32_t *to, const uint32_t *from, int words) {
  for (; words > 0; --words) {
    const uint32_t x = *from++;
    *to++ = (x >> 8 & 0x00ff00ff) | (x & 0x00ff00ff) << 8;
  }
}

// Sends a part of a 360 x 360 picture to the display. While one strip is on the wire, both cores copy
// the next one out of the slow memory.
void dial::push(const uint16_t *picture, int left, int top, int right, int bottom) {
  static int turn = 0;
  left = clampi(left, 0, W - 1) & ~1, top = clampi(top, 0, W - 1) & ~1;
  right = clampi(right, 0, W - 1) | 1, bottom = clampi(bottom, 0, W - 1) | 1;
  if (right < left || bottom < top) return;
  const int w = right - left + 1, high = W * BUF_LINES / w;
  for (int y = top; y <= bottom; y += high) {
    const int rows = std::min(high, bottom + 1 - y);
    uint8_t *strip = strips[turn ^= 1];
    dial::cores.split(0, rows, 8, [&](int from, int end) {
      for (int j = from; j < end; ++j)
        copySwapped((uint32_t *)(strip + j * w * 2), (const uint32_t *)(picture + (y + j) * W + left), w / 2);
    });
    dmaDrain();
    if (y == top) {
      panel->startWrite();
      panel->writeAddrWindow(left, top, w, bottom - top + 1);
      panel->endWrite();
    }
    streamDma(strip, (size_t)w * rows * 2);
  }
}

static bool lit = false;
void dial::setBrightness(int percent) {
  brightness = clampi(percent, 5, 100);
  if (lit) ledcWrite(LCD_BL, brightness * 255 / 100);
}

void dial::buzz() {
  if (!hapticOk) hapticInit();
  hapticTap();
}

void dial::purr() {
  if (!hapticOk) hapticInit();
  static const uint8_t soft[] = {9, 0x84, 9, 0x84, 9, 0x84, 9};
  hapticSeq(soft, sizeof(soft), true);
}

// Serial.begin() clears the notice of a packet that came in while the chip was starting. Nobody would
// ever read that packet, and it would hold back everything the computer sends after it.
static void dropStalePacket() {
  uint8_t stale[64];
  usb_serial_jtag_ll_read_rxfifo(stale, sizeof(stale));
}

void setup() {
  Serial.setRxBufferSize(4096);  // A whole text can arrive between two pictures, up to 2400 bytes and its announcement.
  Serial.begin(115200);
  dropStalePacket();
  ledcAttach(LCD_BL, 5000, 8);
  ledcWrite(LCD_BL, 0);
  if (!panel->begin(40000000)) Serial.println("# error: display init failed");
  panel->fillScreen(0x0000);

  Wire.begin(I2C_SDA, I2C_SCL, 400000);
  touchInit();
  pinMode(ENC_A, INPUT_PULLUP);
  pinMode(ENC_B, INPUT_PULLUP);
  xTaskCreatePinnedToCore(encoderTask, "enc", 2048, nullptr, 5, nullptr, 0);

  if (!dmaInit()) Serial.println("# error: display transfers not available");
  for (auto &strip : strips)
    strip = (uint8_t *)heap_caps_malloc(W * BUF_LINES * 2, MALLOC_CAP_INTERNAL | MALLOC_CAP_DMA);
  dial::cores.start();
  app::begin();
  dmaDrain();
  delay(20);
  lit = true;  // Only now there is a picture to look at.
  dial::setBrightness(brightness);
}

void loop() {
  static uint32_t last = 0;
  if (millis() - last >= 5 || app::due(millis())) {
    last = millis();
    static int x = 0, y = 0;
    static uint32_t heard = 0;
    static bool down = false;
    const int contacts = touchContacts(x, y);
    if (contacts >= 0) down = contacts > 0, heard = last;
    else if (last - heard > 500) down = false;  // The touch chip is gone. Everything else goes on.
    app::step({millis(), x, y, down, encDelta.exchange(0)});
  }
  delay(1);
}
