#pragma once
#define LGFX_USE_V1
#include <LovyanGFX.hpp>

// ESP32-S3 Super Mini + 1.9" ST7789 170x320 SPI module (Rinteea, pins GND VCC SCL SDA RES DC CS BLK).
// Wiring is 1:1 along the Super Mini's right pin row (5V, GND, 3V3, 13, 12, 11, 10, 9, 8):
//   GND->GND  VCC->3V3  SCL->13  SDA->12  RES->11  DC->10  CS->9  BLK->8
// Panel geometry (offset_x 35, invert, RGB) as for every 1.9" 170x320 ST7789 module — verify on hardware.
namespace pins {
constexpr int SCLK = 13;
constexpr int MOSI = 12;
constexpr int RST = 11;
constexpr int DC = 10;
constexpr int CS = 9;
constexpr int BL = 8;
}  // namespace pins

class LGFX : public lgfx::LGFX_Device {
  lgfx::Panel_ST7789 _panel;
  lgfx::Bus_SPI _bus;
  lgfx::Light_PWM _light;

 public:
  LGFX() {
    {
      auto cfg = _bus.config();
      cfg.spi_host = SPI2_HOST;
      cfg.spi_mode = 0;
      cfg.freq_write = 40000000;  // GPIO matrix routing: 40 MHz is the safe maximum
      cfg.freq_read = 16000000;
      cfg.spi_3wire = false;
      cfg.use_lock = true;
      cfg.dma_channel = SPI_DMA_CH_AUTO;
      cfg.pin_sclk = pins::SCLK;
      cfg.pin_mosi = pins::MOSI;
      cfg.pin_miso = -1;
      cfg.pin_dc = pins::DC;
      _bus.config(cfg);
      _panel.setBus(&_bus);
    }
    {
      auto cfg = _panel.config();
      cfg.pin_cs = pins::CS;
      cfg.pin_rst = pins::RST;
      cfg.pin_busy = -1;
      cfg.panel_width = 170;
      cfg.panel_height = 320;
      cfg.offset_x = 35;
      cfg.offset_y = 0;
      cfg.offset_rotation = 0;
      cfg.readable = false;
      cfg.invert = true;
      cfg.rgb_order = false;
      cfg.dlen_16bit = false;
      cfg.bus_shared = false;
      _panel.config(cfg);
    }
    {
      auto cfg = _light.config();
      cfg.pin_bl = pins::BL;
      cfg.invert = false;
      cfg.freq = 12000;
      cfg.pwm_channel = 7;
      _light.config(cfg);
      _panel.setLight(&_light);
    }
    setPanel(&_panel);
  }
};
