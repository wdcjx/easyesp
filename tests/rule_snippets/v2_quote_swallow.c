/* V2 咬合回归：字符字面量 '"' 必须先于字符串处理，否则假字符串吞掉后续违规 */
#include "freertos/FreeRTOS.h"
#include "esp_log.h"

IRAM_ATTR void key_isr(void)
{
    char c = '"';
    vTaskDelay(1);            /* R3：无 FromISR 版本 */
    ESP_LOGI("t", "x");       /* R5：中断内禁止打印 */
}
