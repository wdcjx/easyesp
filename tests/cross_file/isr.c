/* V1 跨文件回归（ISR 侧）：ISR 在本文件，g_state 定义在 globals.c */
#include "freertos/FreeRTOS.h"

void IRAM_ATTR button_isr(void)
{
    g_state = 1;   /* R2：跨文件非 volatile 全局，ISR 访问必须报 */
}
