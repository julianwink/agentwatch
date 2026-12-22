#pragma once
#include <stddef.h>
#include <stdint.h>

enum class St { Work, Done, Perm, Ask };  // Ask = AskUserQuestion pending

struct Session {
  char name[25];
  char detail[41];
  char title[53];  // terminal tab title (Claude Code ai-title / /rename)
  St st;
  uint32_t t0;  // millis() - t*1000 at receipt
};

struct Model {
  Session s[8];
  uint8_t n = 0;
  uint32_t lastRx = 0;
  bool everRx = false;
  bool macScreenOff = false;  // "off":1 from the daemon: Mac display asleep
  bool macLocked = false;     // "lock":1 from the daemon: Mac locked, sessions hidden

  bool parse(const char* line, uint32_t nowMs);
  bool offline(uint32_t nowMs) const;
  // Backlight off: Mac display asleep, or nothing from the Mac for 5 min (lid closed, USB still powered).
  bool dark(uint32_t nowMs) const;
  // Sessions to show in the alert view. Perm/Ask (needs the user) shown exclusively;
  // Done only when nothing needs an answer, and only for its first 2 min
  // (after that it stays a green dot in the list).
  uint8_t waiting(uint8_t out[8], uint32_t nowMs) const;
};

void formatAge(uint32_t seconds, char* out, size_t len);
bool isHello(const char* line);
