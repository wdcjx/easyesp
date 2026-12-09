// V7 回归：C++ 方法尾部 const（NimBLE/BLE 回调常带），函数识别不得失效
#include "freertos/FreeRTOS.h"

class MyCallbacks {
public:
    void onWrite(void *pChar) const override {
        vTaskDelay(100);   // R14：任务上下文回调内阻塞
    }
};
