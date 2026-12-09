// V4 回归：.h 头文件直接传入也必须被检查（内联 ISR/回调常见于组件头文件）
#pragma once
#include "freertos/FreeRTOS.h"
#include "esp_log.h"

static inline void isr_in_header(void)
{
    ESP_LOGI("h", "in header");   /* R5：应被报出（docstring 宣称检查 .h） */
}
