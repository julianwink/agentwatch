#include "render.h"

#include <math.h>
#include <string.h>

// Geometry/colours ported from window.drawScreen in mockup/agentwatch.html.
namespace {

constexpr int W = 320, H = 170, ROW = 34;
constexpr int COL = 64;  // width of the session-count column in the list view
constexpr float kPi = 3.14159265f;
constexpr char kRepoUrl[] = "https://github.com/julianwink/agentwatch#install";  // <= 53 chars: QR version 3

constexpr uint32_t BG = 0x0b0d10, INK = 0xe8e6e1, DIM = 0x6b7079, FAINT = 0x2a2e35;
constexpr uint32_t WORK = 0x8a919c, DONE = 0x3ddc84, PERM = 0xff4d4d, ASK = 0xd97757;
constexpr uint32_t BIG = 0x4a4f57, ROWLINE = 0x14171b;

uint16_t rgb(uint32_t c) {
  return lgfx::color565((c >> 16) & 0xff, (c >> 8) & 0xff, c & 0xff);
}

// c over BG with alpha a (0..1)
uint16_t over(uint32_t c, float a) {
  auto ch = [&](int sh) {
    float f = (float)((BG >> sh) & 0xff);
    float t = (float)((c >> sh) & 0xff);
    return (uint8_t)(f + (t - f) * a + 0.5f);
  };
  return lgfx::color565(ch(16), ch(8), ch(0));
}

// Pick a mono font whose em is close to the mockup's px size (scaled).
void setFont(LGFX_Sprite& g, float px, bool bold) {
  if (px <= 11.5f) {
    g.setFont(&fonts::Font0);
    g.setTextSize(px / 10.0f);
    return;
  }
  if (px <= 16.0f && !bold) {  // 12-13 px text: crisp 8x16 bitmap, unscaled (scaled GFX fonts break up)
    g.setFont(&fonts::AsciiFont8x16);
    g.setTextSize(1);
    return;
  }
  struct F { const lgfx::IFont* r; const lgfx::IFont* b; float em; };
  static const F fs[] = {
      {&fonts::FreeMono9pt7b, &fonts::FreeMonoBold9pt7b, 18.3f},
      {&fonts::FreeMono12pt7b, &fonts::FreeMonoBold12pt7b, 23.3f},
      {&fonts::FreeMono18pt7b, &fonts::FreeMonoBold18pt7b, 35.0f},
      {&fonts::FreeMono24pt7b, &fonts::FreeMonoBold24pt7b, 46.7f},
  };
  const F* pick = &fs[3];
  for (const F& f : fs) if (f.em >= px) { pick = &f; break; }
  g.setFont(bold ? pick->b : pick->r);
  g.setTextSize(px / pick->em);
}

// Truncate with "..." so the text fits in maxW.
void fitText(LGFX_Sprite& g, const char* text, int maxW, char* out, size_t cap) {
  strncpy(out, text, cap - 1);
  out[cap - 1] = '\0';
  if (g.textWidth(out) <= maxW) return;
  size_t len = strlen(out);
  while (len > 0) {
    len--;
    out[len] = '\0';
    char tmp[64];
    snprintf(tmp, sizeof tmp, "%s...", out);
    if (g.textWidth(tmp) <= maxW) { strncpy(out, tmp, cap - 1); out[cap - 1] = '\0'; return; }
  }
  strncpy(out, "...", cap);
}

// Split at the last space that keeps line 1 within maxW (current font).
// Line 2 gets the rest (caller truncates it). No space found: hard split.
void wrap2(LGFX_Sprite& g, const char* s, int maxW, char* l1, char* l2, size_t cap) {
  strncpy(l1, s, cap - 1); l1[cap - 1] = '\0'; l2[0] = '\0';
  if (g.textWidth(l1) <= maxW) return;
  size_t len = strlen(l1), fit = 0, lastSpace = 0;
  char tmp[64];
  for (size_t i = 1; i <= len && i < sizeof tmp; i++) {
    memcpy(tmp, l1, i); tmp[i] = '\0';
    if (g.textWidth(tmp) > maxW) break;
    fit = i;
    if (i < len && l1[i] == ' ') lastSpace = i;
  }
  size_t cut = lastSpace ? lastSpace : fit;
  if (!cut) return;
  const char* rest = l1 + cut;
  while (*rest == ' ') rest++;
  strncpy(l2, rest, cap - 1); l2[cap - 1] = '\0';
  l1[cut] = '\0';
}

void text(LGFX_Sprite& g, const char* s, int x, int y, textdatum_t d, uint32_t col, float px, bool bold = false) {
  setFont(g, px, bold);
  g.setTextDatum(d);
  g.setTextColor(rgb(col));
  g.drawString(s, x, y);
}

void center(LGFX_Sprite& g, const char* big, float bigPx, const char* small) {
  text(g, big, 160, 76, middle_center, BIG, bigPx, true);
  text(g, small, 160, 76 + (int)(bigPx / 2) + 10, middle_center, DIM, 10);
}

// QR code to the repo with a caption on the left. Used when there is nothing to show
// (no daemon on this Mac) or nothing that should be shown (Mac locked).
void drawQr(LGFX_Sprite& g, const char* sub, const char* l1, const char* l2, const char* l3) {
  text(g, "AGENTWATCH", 80, 40, middle_center, BIG, 20, true);
  text(g, sub, 80, 62, middle_center, DIM, 10);
  text(g, l1, 80, 108, middle_center, INK, 10);
  text(g, l2, 80, 124, middle_center, DIM, 10);
  text(g, l3, 80, 138, middle_center, DIM, 10);
  g.qrcode(kRepoUrl, 160, 10, 150, 3, true);  // 29 modules x 4 px, white 4-module margin
}

void drawAlert(LGFX_Sprite& g, const Model& m, uint32_t nowMs, const uint8_t* w, uint8_t k) {
  uint8_t i = (nowMs / 4000u) % k;
  const Session& s = m.s[w[i]];
  bool perm = s.st == St::Perm, ask = s.st == St::Ask, pulse = perm || ask;
  uint32_t col = perm ? PERM : ask ? ASK : DONE;
  const char* label = perm ? "NEEDS APPROVAL" : ask ? "QUESTION" : "DONE";

  float a = pulse ? 0.65f + 0.35f * cosf((float)(nowMs % 1600u) * (6.2831853f / 1600.0f)) : 1.0f;
  g.fillRect(0, 0, 6, H, over(col, a));

  // No detail line (command / "waiting for your prompt"): the label says enough.
  char buf[64];
  if (s.title[0]) {
    // label, terminal tab title (bold, up to 2 lines), repo
    char l1[64], l2[64];
    setFont(g, 18, true);
    wrap2(g, s.title, 290, l1, l2, sizeof l1);
    bool two = l2[0] != '\0';
    int y0 = two ? 28 : 40;
    g.fillCircle(22, y0, 4, rgb(col));
    text(g, label, 32, y0, middle_left, col, 11);
    text(g, l1, 18, y0 + 30, middle_left, INK, 18, true);
    if (two) {
      setFont(g, 18, true);
      fitText(g, l2, 290, buf, sizeof buf);
      text(g, buf, 18, y0 + 54, middle_left, INK, 18, true);
    }
    setFont(g, 12, false);
    fitText(g, s.name, 290, buf, sizeof buf);
    text(g, buf, 18, y0 + (two ? 82 : 58), middle_left, DIM, 12);
  } else {
    g.fillCircle(22, 58, 4, rgb(col));
    text(g, label, 32, 58, middle_left, col, 11);
    setFont(g, 26, true);
    fitText(g, s.name, 290, buf, sizeof buf);
    text(g, buf, 18, 92, middle_left, INK, 26, true);
  }

  char age[16];
  formatAge((nowMs - s.t0) / 1000u, age, sizeof age);
  snprintf(buf, sizeof buf, "%u active", (unsigned)m.n);
  text(g, buf, 18, 158, middle_left, DIM, 10);
  int sp = g.textWidth(" ");
  int x = 18 + g.textWidth(buf) + sp;
  g.fillCircle(x, 158, 1, rgb(DIM));  // middle dot (no non-ASCII glyph in GFX fonts)
  text(g, age, x + 1 + sp, 158, middle_left, DIM, 10);

  if (k > 1) {
    for (uint8_t j = 0; j < k; j++)
      g.fillCircle(306 - (k - 1 - j) * 10, 158, 3, rgb(j == i ? INK : FAINT));
  }
}

// Horizontal marquee offset for text wider than its box: hold, scroll at 20 px/s, hold, jump back.
int marquee(int overflow, uint32_t nowMs) {
  if (overflow <= 0) return 0;
  constexpr uint32_t HOLD = 2000, MS_PER_PX = 50;
  uint32_t run = (uint32_t)overflow * MS_PER_PX, t = nowMs % (HOLD + run + HOLD);
  if (t < HOLD) return 0;
  if (t < HOLD + run) return (int)((t - HOLD) / MS_PER_PX);
  return overflow;
}

void drawIdle(LGFX_Sprite& g, const Model& m, uint32_t nowMs) {
  g.fillRect(COL, 0, 1, H, rgb(FAINT));
  char buf[64];
  snprintf(buf, sizeof buf, "%u", (unsigned)m.n);
  text(g, buf, COL / 2, 74, middle_center, INK, 48, true);
  text(g, "ACTIVE", COL / 2, 108, middle_center, DIM, 10);

  bool loop = m.n > 4;
  int total = m.n * ROW;
  float y0 = loop ? -(float)(((uint64_t)nowMs * 7u / 1000u) % (uint64_t)total)
                  : (float)((H - total) / 2);
  g.setClipRect((COL + 1), 0, W - (COL + 1), H);
  int cnt = loop ? m.n * 2 : m.n;
  for (int j = 0; j < cnt; j++) {
    const Session& s = m.s[j % m.n];
    int y = (int)lroundf(y0 + j * ROW);
    if (y < -ROW || y > H) continue;
    g.fillRect((COL + 1), y + ROW - 1, W - (COL + 1), 1, rgb(ROWLINE));
    uint32_t col = s.st == St::Perm ? PERM : s.st == St::Ask ? ASK : s.st == St::Done ? DONE : WORK;
    uint16_t dot = s.st == St::Work ? over(col, 0.675f + 0.325f * cosf((float)(nowMs % 3000u) * (6.2831853f / 3000.0f))) : rgb(col);
    g.fillCircle((COL + 15), y + ROW / 2, 4, dot);

    char age[16];
    formatAge((nowMs - s.t0) / 1000u, age, sizeof age);
    text(g, age, 310, s.title[0] ? y + 25 : y + ROW / 2, middle_right, DIM, 10);  // with title: next to the repo
    setFont(g, 10, false);
    int ageW = g.textWidth(age);
    int maxW = 310 - ageW - 8 - (COL + 27);
    if (s.title[0]) {  // two lines: terminal tab title (full width), repo + age
      // title: full width, scrolls sideways when too long (no extra RAM, just a clip window)
      constexpr int TX = COL + 27, TW = 312 - TX;
      setFont(g, 12, false);
      int off = marquee(g.textWidth(s.title) - TW, nowMs);
      g.setClipRect(TX, y, TW, ROW);
      text(g, s.title, TX - off, y + 11, middle_left, INK, 12);
      g.setClipRect((COL + 1), 0, W - (COL + 1), H);
      setFont(g, 10, false);
      fitText(g, s.name, maxW, buf, sizeof buf);
      text(g, buf, (COL + 27), y + 25, middle_left, DIM, 10);
    } else {
      setFont(g, 13, false);
      fitText(g, s.name, maxW, buf, sizeof buf);
      text(g, buf, (COL + 27), y + ROW / 2, middle_left, INK, 13);
    }
  }
  g.clearClipRect();
}

}  // namespace

void renderFrame(LGFX_Sprite& spr, const Model& m, uint32_t nowMs) {
  spr.fillSprite(rgb(BG));
  if (!m.everRx) {
    // An installed Mac sends within seconds; still silent after 10 s = not set up here.
    if (nowMs < 10000u) return center(spr, "AGENTWATCH", 20, "waiting for Mac");
    return drawQr(spr, "waiting for Mac", "Not set up on this Mac?", "Scan for the install", "command.");
  }
  if (m.offline(nowMs)) return center(spr, "OFFLINE", 20, "no signal from Mac");
  if (m.macLocked) return drawQr(spr, "Mac locked", "Sessions hidden", "until you unlock", "the Mac.");
  if (m.n == 0) return center(spr, "0", 40, "no Claude session");
  uint8_t w[8];
  uint8_t k = m.waiting(w, nowMs);
  if (k) return drawAlert(spr, m, nowMs, w, k);
  drawIdle(spr, m, nowMs);
}
