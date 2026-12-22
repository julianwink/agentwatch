#include <Arduino.h>

#include "docs_gen.h"
#include "lgfx_board.h"
#include "model.h"
#include "render.h"

static LGFX lcd;
static LGFX_Sprite canvas(&lcd);
static Model model;

static char lineBuf[2048];  // daemon sends at most 1536 B per line
static size_t lineLen = 0;
static bool discarding = false;

static int txFree = 0;  // free TX ring space when idle (set in setup)

// Send a large reply without losing bytes. Right after a reset HWCDC does not
// regard the host as connected yet and then overwrites queued data instead of
// blocking, so hand over one USB packet at a time and wait until it is gone.
static void sendBlob(const char* data, size_t len) {
  for (size_t i = 0; i < len; i += 64) {
    Serial.write((const uint8_t*)data + i, len - i < 64 ? len - i : 64);
    uint32_t t0 = millis();
    while (Serial.availableForWrite() < txFree) {
      if (millis() - t0 > 500) return;  // host stopped reading
      delay(1);
    }
  }
}

static void handleLine(const char* line) {
  if (!line[0]) return;  // empty line (probe flush): ignore
  if (isHello(line)) {
    Serial.println("{\"hello\":\"agentwatch\",\"v\":2,\"docs\":\"https://github.com/julianwink/agentwatch\"}");
    return;
  }
  if (!strcmp(line, "help")) {  // full README, for humans and AI assistants
    sendBlob(kDocs, kDocsLen);
    Serial.println();
    Serial.println("--- end ---");
    return;
  }
  if (!strcmp(line, "install")) {  // Mac scripts + bootstrap, see README "Using the device on another Mac"
    sendBlob(kInstall, kInstallLen);
    return;
  }
  model.parse(line, millis());
}

static void pollSerial() {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\n') {
      if (!discarding) {
        lineBuf[lineLen] = '\0';
        handleLine(lineBuf);
      }
      lineLen = 0;
      discarding = false;
    } else if (c == '\r') {
      continue;
    } else if (!discarding) {
      if (lineLen < sizeof lineBuf - 1) lineBuf[lineLen++] = c;
      else { discarding = true; lineLen = 0; }
    }
  }
}

void setup() {
  Serial.setRxBufferSize(2048);  // HWCDC default 256 B drops bytes while rendering
  Serial.begin(115200);
  txFree = Serial.availableForWrite();
  lcd.init();
  lcd.setRotation(1);  // landscape; try 3 if USB is not on the left
  lcd.setBrightness(255);  // 200 looked too dim on the 1.9" module
  lcd.fillScreen(TFT_BLACK);
  canvas.setPsram(true);
  canvas.setColorDepth(16);
  bool ok = canvas.createSprite(320, 170) != nullptr;
  if (!ok) {
    canvas.setPsram(false);  // 108 KB fits internal RAM
    ok = canvas.createSprite(320, 170) != nullptr;
  }
  if (!ok) {
    lcd.setTextColor(TFT_RED);
    lcd.drawString("no memory", 10, 10, &fonts::Font2);
    for (;;) delay(1000);
  }
}

void loop() {
  pollSerial();
  static uint32_t last = 0;
  uint32_t now = millis();
  if (now - last >= 33) {
    last = now;
    static bool lit = true;
    bool wantLit = !model.dark(now);
    if (wantLit != lit) {
      lit = wantLit;
      lcd.setBrightness(lit ? 255 : 0);
    }
    if (lit) {
      renderFrame(canvas, model, now);
      canvas.pushSprite(0, 0);
    }
  }
}
