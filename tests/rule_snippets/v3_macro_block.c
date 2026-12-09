/* V3 宏封装回归：#define 宏体含 printf，ISR 内调宏必须报（绕过字面匹配） */
#include <stdio.h>
#define LOG_IT(x) printf(x)

void IRAM_ATTR log_isr(void)
{
    LOG_IT("hit\n");   /* R5：经宏封装的阻塞/打印调用 */
}
