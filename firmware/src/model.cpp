#include "model.h"

#include <ArduinoJson.h>
#include <stdio.h>
#include <string.h>

static void copyStr(char* dst, size_t cap, const char* src) {
  if (!src) src = "";
  strncpy(dst, src, cap - 1);
  dst[cap - 1] = '\0';
}

bool Model::parse(const char* line, uint32_t nowMs) {
  if (!line) return false;
  JsonDocument doc;
  if (deserializeJson(doc, line) != DeserializationError::Ok) return false;
  if (!doc["s"].is<JsonArrayConst>()) return false;

  Session tmp[8];
  uint8_t cnt = 0;
  for (JsonObjectConst o : doc["s"].as<JsonArrayConst>()) {
    if (cnt >= 8) break;
    if (o.isNull()) continue;
    Session& s = tmp[cnt];
    copyStr(s.name, sizeof s.name, o["n"] | "");
    copyStr(s.detail, sizeof s.detail, o["d"] | "");
    copyStr(s.title, sizeof s.title, o["ti"] | "");
    const char* st = o["st"] | "work";
    s.st = !strcmp(st, "perm")  ? St::Perm
         : !strcmp(st, "ask")  ? St::Ask
         : !strcmp(st, "done") ? St::Done
                               : St::Work;
    uint32_t t = o["t"] | 0u;
    s.t0 = nowMs - t * 1000u;
    cnt++;
  }
  for (uint8_t i = 0; i < cnt; i++) s[i] = tmp[i];
  n = cnt;
  macScreenOff = doc["off"] | 0;
  macLocked = doc["lock"] | 0;
  lastRx = nowMs;
  everRx = true;
  return true;
}

bool Model::offline(uint32_t nowMs) const {
  return everRx && (uint32_t)(nowMs - lastRx) > 15000u;
}

bool Model::dark(uint32_t nowMs) const {
  return (everRx && macScreenOff) || (uint32_t)(nowMs - (everRx ? lastRx : 0u)) > 300000u;
}

uint8_t Model::waiting(uint8_t out[8], uint32_t nowMs) const {
  uint8_t k = 0;
  for (uint8_t i = 0; i < n; i++) if (s[i].st == St::Perm || s[i].st == St::Ask) out[k++] = i;
  if (k) return k;
  for (uint8_t i = 0; i < n; i++)
    if (s[i].st == St::Done && (uint32_t)(nowMs - s[i].t0) < 120000u) out[k++] = i;
  return k;
}

void formatAge(uint32_t seconds, char* out, size_t len) {
  if (seconds < 60) snprintf(out, len, "now");
  else if (seconds < 3600) snprintf(out, len, "%u min", (unsigned)(seconds / 60));
  else snprintf(out, len, "%u h", (unsigned)(seconds / 3600));
}

bool isHello(const char* line) {
  return line && line[0] == '?' && (line[1] == '\0' || (line[1] == '\r' && line[2] == '\0'));
}
