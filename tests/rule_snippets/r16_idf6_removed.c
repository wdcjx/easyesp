/* R16: ESP-IDF 6.x 已删除 / 弃用的旧名（仅 --idf-version 6+ 时报出；对照 v6.1.1 源码） */
#include <driver/i2s.h>
#include <esp_spiram.h>
static uint8_t s_buf[4] EXT_RAM_ATTR;

void app_main(void)
{
    i2s_port_t port = 0;                          /* R16：类型已删除 */
    (void)port;
    uart_write_data(0, (const char *)s_buf, 4);   /* R16：函数已删除 */
    tcpip_adapter_init();                         /* R16：组件已删除 */
    esp_sleep_get_wakeup_cause();                 /* R16：已弃用 */
    pxTaskGetStackStart(0);                       /* R16：已弃用 */
    twai_driver_install(0, 0, 0);                 /* R16：legacy 驱动，已弃用（整份头文件 #warning） */
}
