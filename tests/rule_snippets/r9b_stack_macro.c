/* R9 宏栈深回归：#define STACK_SIZE 100 → 解析为 100，报 VIOL（<512） */
#include "freertos/FreeRTOS.h"
#define STACK_SIZE 100

void app_main(void)
{
    xTaskCreate(worker, "w", STACK_SIZE, NULL, 5, NULL);
}
