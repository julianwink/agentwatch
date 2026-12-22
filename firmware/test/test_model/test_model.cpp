#include <unity.h>
#include <string.h>
#include "model.h"

void setUp() {}
void tearDown() {}

void test_parse_valid_snapshot() {
  Model m;
  TEST_ASSERT_TRUE(m.parse("{\"s\":[{\"n\":\"alpha\",\"st\":\"perm\",\"d\":\"Bash: ls\",\"t\":5},{\"n\":\"beta\",\"st\":\"work\",\"t\":70}]}", 1000));
  TEST_ASSERT_EQUAL(2, m.n);
  TEST_ASSERT_EQUAL_STRING("alpha", m.s[0].name);
  TEST_ASSERT_TRUE(m.s[0].st == St::Perm);
  TEST_ASSERT_EQUAL_STRING("Bash: ls", m.s[0].detail);
  TEST_ASSERT_EQUAL_STRING("beta", m.s[1].name);
  TEST_ASSERT_TRUE(m.s[1].st == St::Work);
  TEST_ASSERT_EQUAL_STRING("", m.s[1].detail);
  TEST_ASSERT_EQUAL_UINT32(1000 - 70000u + 0u, m.s[1].t0);
}

void test_parse_invalid_keeps_model() {
  Model m;
  TEST_ASSERT_TRUE(m.parse("{\"s\":[{\"n\":\"a\",\"st\":\"done\",\"t\":1}]}", 10));
  TEST_ASSERT_FALSE(m.parse("{bad", 20));
  TEST_ASSERT_EQUAL(1, m.n);
  TEST_ASSERT_EQUAL_UINT32(10, m.lastRx);
}

void test_parse_truncates_long_name() {
  Model m;
  TEST_ASSERT_TRUE(m.parse("{\"s\":[{\"n\":\"abcdefghijklmnopqrstuvwxyz0123\",\"st\":\"work\",\"t\":0}]}", 0));
  TEST_ASSERT_EQUAL(24, strlen(m.s[0].name));
}

void test_waiting_order_perm_first() {
  Model m;
  TEST_ASSERT_TRUE(m.parse("{\"s\":[{\"n\":\"a\",\"st\":\"work\",\"t\":0},{\"n\":\"b\",\"st\":\"done\",\"t\":0},{\"n\":\"c\",\"st\":\"perm\",\"t\":0}]}", 0));
  uint8_t out[8];
  TEST_ASSERT_EQUAL(1, m.waiting(out, 0));  // perm shown exclusively, done waits
  TEST_ASSERT_EQUAL(2, out[0]);
  TEST_ASSERT_TRUE(m.parse("{\"s\":[{\"n\":\"a\",\"st\":\"done\",\"t\":0},{\"n\":\"b\",\"st\":\"ask\",\"ti\":\"Compare payment providers\",\"t\":0},{\"n\":\"c\",\"st\":\"done\",\"t\":0}]}", 0));
  TEST_ASSERT_TRUE(m.s[1].st == St::Ask);
  TEST_ASSERT_EQUAL_STRING("Compare payment providers", m.s[1].title);
  TEST_ASSERT_EQUAL_STRING("", m.s[0].title);
  TEST_ASSERT_EQUAL(1, m.waiting(out, 0));
  TEST_ASSERT_EQUAL(1, out[0]);
  TEST_ASSERT_TRUE(m.parse("{\"s\":[{\"n\":\"a\",\"st\":\"done\",\"t\":0},{\"n\":\"b\",\"st\":\"work\",\"t\":0},{\"n\":\"c\",\"st\":\"done\",\"t\":0}]}", 0));
  TEST_ASSERT_EQUAL(2, m.waiting(out, 0));
  TEST_ASSERT_EQUAL(0, out[0]);
  TEST_ASSERT_EQUAL(2, out[1]);
  // done older than 2 min drops back into the list
  TEST_ASSERT_TRUE(m.parse("{\"s\":[{\"n\":\"a\",\"st\":\"done\",\"t\":119},{\"n\":\"b\",\"st\":\"done\",\"t\":120}]}", 200000));
  TEST_ASSERT_EQUAL(1, m.waiting(out, 200000));
  TEST_ASSERT_EQUAL(0, out[0]);
  TEST_ASSERT_EQUAL(0, m.waiting(out, 201000));
}

void test_offline_after_15s() {
  Model m;
  TEST_ASSERT_TRUE(m.parse("{\"s\":[]}", 1000));
  TEST_ASSERT_TRUE(m.offline(16001));
  TEST_ASSERT_FALSE(m.offline(16000));
}

void test_dark_after_5_min_silence() {
  Model m;
  TEST_ASSERT_FALSE(m.dark(300000));  // boot, never heard from the Mac
  TEST_ASSERT_TRUE(m.dark(300001));
  TEST_ASSERT_TRUE(m.parse("{\"s\":[]}", 400000));
  TEST_ASSERT_FALSE(m.dark(400000));
  TEST_ASSERT_FALSE(m.dark(700000));
  TEST_ASSERT_TRUE(m.dark(700001));
  // Mac display asleep: dark at once, back on with the next normal message
  TEST_ASSERT_TRUE(m.parse("{\"s\":[],\"off\":1}", 800000));
  TEST_ASSERT_TRUE(m.dark(800000));
  TEST_ASSERT_TRUE(m.parse("{\"s\":[]}", 801000));
  TEST_ASSERT_FALSE(m.dark(801000));
}

void test_lock_flag() {
  Model m;
  TEST_ASSERT_FALSE(m.macLocked);
  TEST_ASSERT_TRUE(m.parse("{\"s\":[],\"lock\":1}", 1000));
  TEST_ASSERT_TRUE(m.macLocked);
  TEST_ASSERT_FALSE(m.dark(1000));  // locked alone keeps the backlight on
  TEST_ASSERT_TRUE(m.parse("{\"s\":[]}", 2000));
  TEST_ASSERT_FALSE(m.macLocked);
}

void test_not_offline_before_first_rx() {
  Model m;
  TEST_ASSERT_FALSE(m.offline(999999));
}

void test_format_age() {
  char b[16];
  formatAge(59, b, sizeof b);   TEST_ASSERT_EQUAL_STRING("now", b);
  formatAge(60, b, sizeof b);   TEST_ASSERT_EQUAL_STRING("1 min", b);
  formatAge(3599, b, sizeof b); TEST_ASSERT_EQUAL_STRING("59 min", b);
  formatAge(3600, b, sizeof b); TEST_ASSERT_EQUAL_STRING("1 h", b);
}

void test_hello_and_defaults() {
  TEST_ASSERT_TRUE(isHello("?"));
  TEST_ASSERT_TRUE(isHello("?\r"));
  TEST_ASSERT_FALSE(isHello("??"));
  Model m;
  TEST_ASSERT_TRUE(m.parse("{\"s\":[{\"n\":\"a\",\"st\":\"weird\",\"t\":0}]}", 0));
  TEST_ASSERT_TRUE(m.s[0].st == St::Work);
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_parse_valid_snapshot);
  RUN_TEST(test_parse_invalid_keeps_model);
  RUN_TEST(test_parse_truncates_long_name);
  RUN_TEST(test_waiting_order_perm_first);
  RUN_TEST(test_offline_after_15s);
  RUN_TEST(test_lock_flag);
  RUN_TEST(test_not_offline_before_first_rx);
  RUN_TEST(test_dark_after_5_min_silence);
  RUN_TEST(test_format_age);
  RUN_TEST(test_hello_and_defaults);
  return UNITY_END();
}
