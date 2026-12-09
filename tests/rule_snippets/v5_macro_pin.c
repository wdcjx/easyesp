/* V5 回归：引脚宏 + analogRead 均须纳入实际使用集合（M4 WARN） */
/* === EASYESP MANIFEST V1 ===
target: esp32
track: arduino
pins:
- gpio: 13 func: button
=== END MANIFEST === */
#define LED_PIN 2

void setup(void)
{
    pinMode(LED_PIN, OUTPUT);      /* 2 经宏解析，未声明 */
    digitalWrite(LED_PIN, 1);
    int v = analogRead(34);        /* 34 经 analogRead 白名单，未声明 */
}
