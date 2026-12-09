/* V5 回归：1ULL << 40 位掩码证据——esp32c3 上不存在 GPIO40（M2 VIOL） */
/* === EASYESP MANIFEST V1 ===
target: esp32c3
track: idf
pins:
- gpio: 4 func: relay
=== END MANIFEST === */
#include "driver/gpio.h"

void app_main(void)
{
    gpio_config_t io = {};
    io.pin_bit_mask = 1ULL << 40;   /* M2：c3 编号上限 21 */
}
