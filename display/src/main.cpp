// The rig's status display: reads scripts/rig/rig.py's status lines and draws them (ui.cpp).
// Lines come from UART0, wired to the SBC's GPIO header, and from USB, for trying it at a desk:
//   scripts/rig/rig.py --button key --serial /dev/ttyACM0
#include <Arduino.h>

#include "board.hpp"
#include "status.hpp"
#include "ui.hpp"

namespace {

LGFX lcd;
LGFX_Sprite frame(&lcd);  // drawn whole, then sent: no flicker
Status status;
Link rigLink;
uint32_t heardAt = 0;

constexpr uint32_t LIVE_MS = 4000;  // rig.py sends every second
constexpr uint32_t FRAME_MS = 40;

#if ARDUINO_USB_CDC_ON_BOOT
HardwareSerial& uart = Serial0;  // Serial is the C3's own USB
#else
HardwareSerial& uart = Serial;  // UART0, shared with the board's USB-serial chip
#endif

struct LineReader {
  char buf[512];
  size_t n = 0;
  bool overflow = false;

  void feed(Stream& in) {
    while (in.available()) {
      char ch = in.read();
      if (ch == '\n') {
        buf[n] = '\0';
        if (!overflow && parseStatus(buf, status)) {
          heardAt = millis();
          rigLink.heard = true;
        }
        n = 0;
        overflow = false;
      } else if (ch != '\r') {
        if (n < sizeof buf - 1)
          buf[n++] = ch;
        else
          overflow = true;
      }
    }
  }
};

LineReader fromUart;
#if ARDUINO_USB_CDC_ON_BOOT
LineReader fromUsb;
#endif

}  // namespace

void setup() {
  uart.begin(LINK_BAUD, SERIAL_8N1, LINK_RX_PIN, LINK_TX_PIN);
#if ARDUINO_USB_CDC_ON_BOOT
  Serial.begin(115200);
#endif
  lcd.init();
  lcd.setRotation(PANEL_ROTATION);
  lcd.setBrightness(BRIGHTNESS);
  lcd.fillScreen(0u);
  if (!frame.createSprite(lcd.width(), lcd.height())) {
    frame.setColorDepth(8);  // half the memory, coarser colours
    frame.createSprite(lcd.width(), lcd.height());
  }
}

void loop() {
  fromUart.feed(uart);
#if ARDUINO_USB_CDC_ON_BOOT
  fromUsb.feed(Serial);
#endif
  static uint32_t drawnAt = 0;
  uint32_t now = millis();
  if (now - drawnAt < FRAME_MS) return;
  drawnAt = now;
  rigLink.ageMs = now - heardAt;
  rigLink.live = rigLink.heard && rigLink.ageMs < LIVE_MS;
  drawScreen(frame, status, rigLink, now);
  frame.pushSprite(0, 0);
}
