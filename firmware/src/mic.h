#pragma once
#ifdef ARDUINO
#include <driver/i2s_pdm.h>
#endif

struct Mic {
  static constexpr size_t capacity = 32000 * 60;
  uint8_t *audio = nullptr;
  size_t used = 0;
  bool active = false;
  int level = 0;

#ifdef ARDUINO
  i2s_chan_handle_t channel = nullptr;

  bool start() {
    if (!audio)
      audio = static_cast<uint8_t *>(ps_malloc(capacity));
    if (!audio || used || active)
      return false;
    i2s_chan_config_t chan = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0, I2S_ROLE_MASTER);
    chan.dma_frame_num = 256;
    chan.dma_desc_num = 8;
    if (i2s_new_channel(&chan, nullptr, &channel) != ESP_OK)
      return false;
    i2s_pdm_rx_config_t pdm{};
    pdm.clk_cfg = I2S_PDM_RX_CLK_DEFAULT_CONFIG(16000);
    pdm.slot_cfg = I2S_PDM_RX_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_MONO);
    pdm.gpio_cfg.clk = GPIO_NUM_45;
    pdm.gpio_cfg.din = GPIO_NUM_46;
    if (i2s_channel_init_pdm_rx_mode(channel, &pdm) != ESP_OK ||
        i2s_channel_enable(channel) != ESP_OK) {
      i2s_del_channel(channel);
      return false;
    }
    active = true;
    return true;
  }
  void pump() {
    if (!active || used >= capacity)
      return;
    size_t n = 0;
    i2s_channel_read(channel, audio + used, std::min(capacity - used, size_t(4096)), &n, 0);
    if (n >= 2) {
      auto samples = reinterpret_cast<const int16_t *>(audio + used);
      int amplitude = 0;
      for (size_t i = 0; i < n / 2; i++)
        amplitude += std::abs(int(samples[i]));
      level =
          std::max(level * 7 / 8, std::min(10, int(std::sqrt(float(amplitude) / (n / 2) / 10))));
    }
    used += n;
  }
#endif
  void stop(bool keep) {
    if (active) {
#ifdef ARDUINO
      i2s_channel_disable(channel);
      i2s_del_channel(channel);
#endif
      active = false;
      level = 0;
    }
    if (!keep) {
      if (used)
        memset(audio, 0, used);
      used = 0;
    }
  }
};
