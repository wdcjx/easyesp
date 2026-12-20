/* R16 反例：这些名字在 v6.1.1 里仍然有效，--idf-version 6 下不得报 R16。 */
#include <driver/i2c_master.h>
#include <esp_intr_types.h>
#include <esp_psram.h>
#include "esp_hmac.h"
static uint8_t s_buf[4] EXT_RAM_BSS_ATTR;

void app_main(void)
{
    esp_sleep_get_wakeup_causes();                /* 复数形式：不是被弃用的 esp_sleep_get_wakeup_cause */
    esp_sleep_enable_ext1_wakeup_io(1, ESP_EXT1_WAKEUP_ANY_LOW);
    esp_hmac_calculate(HMAC_KEY0, s_buf, 4, s_buf);   /* 没删也没标弃用 */
    uart_write_bytes(0, (const char *)s_buf, 4);
    ESP_LOG_BUFFER_HEX("tag", s_buf, 4);
}
