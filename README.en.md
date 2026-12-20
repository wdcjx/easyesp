# easyesp — ESP32 Embedded Development Skill for AI Agents

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Release](https://img.shields.io/github/v/release/wdcjx/easyesp)](https://github.com/wdcjx/easyesp/releases/latest)
![ESP32](https://img.shields.io/badge/ESP32-S3%20%7C%20C3-blue)
![Tracks](https://img.shields.io/badge/ESP--IDF%20%C3%97%20Arduino-2%20tracks-informational)
[![CI](https://github.com/wdcjx/easyesp/actions/workflows/ci.yml/badge.svg)](https://github.com/wdcjx/easyesp/actions/workflows/ci.yml)
[![clones](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fwdcjx%2Feasyesp%2Fmain%2Fdocs%2Ftraffic.json&query=%24.clones.total&label=total%20clones&color=brightgreen)](https://github.com/wdcjx/easyesp/blob/main/docs/traffic_summary.md)
[![unique cloners](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fwdcjx%2Feasyesp%2Fmain%2Fdocs%2Ftraffic.json&query=%24.clones.uniques&label=unique%20cloners&color=blue)](https://github.com/wdcjx/easyesp/blob/main/docs/traffic_summary.md)

[中文](README.md) | English

An ESP32 firmware-development knowledge skill for AI agents: **dual-track** (ESP-IDF 5.3.x primary + Arduino arduino-esp32 3.x secondary), **three-chip coverage** (classic ESP32 / ESP32-S3 / ESP32-C3), with a code-discipline checker and a knowledge-distillation loop; plus an **ESP-IDF 6.x migration map** (from the v6.1.1 source tree) and a **new-chip capability matrix** (C2/C5/C6/C61/H2/H21/P4, 36 capabilities × 13 chips).

Companion to the author's STM32 skill ([embed](https://github.com/wdcjx/Embedded-programming)): it upgrades "can generate code" into "generates code following veteran discipline and can self-check it statically". Versioned releases: [CHANGELOG](CHANGELOG.md) · [Releases](https://github.com/wdcjx/easyesp/releases). Once installed, the agent can upgrade itself on the single phrase "update easyesp skill" (see [Installation](#installation)).

> Status: documentation-aligned distillation (not board-verified; APIs aligned with ESP-IDF 5.3.x / arduino-esp32 3.x official docs) **plus** real-world project distillation (BLE HID, real-time control, IoT gateway, voice AI assistant (xiaozhi), MAX30102 heart-rate/SpO2, motor control & CAN (FOC wheel-legged), Mind+ educational robot (Ruilon ESP32-E), MicroPython commercial env controller, RS-485 Modbus RTU master, BLE + WeChat mini-program peripheral, POV bare-eye 3D fan display, ESP32-CAM dual-MCU cart, Wi-Fi NAT relay router, IoT watering controller, ESP-IDF camera streaming, haptic knob, multi-app handheld emulator, production flashing package, writer-robot motion platform, LTE SMS pager, Bemfa cloud switch — 21 project docs + I2S audio recipe aggregate + Ethernet RMII write-up + USB-OTG/TinyUSB official-repo deep read + ESP-NOW Mesh (FDRS) + production security + Matter/Thread + core dump forensics + ESP-DL edge AI + ESP_PM light sleep + esp_console REPL, + ESP-IDF 6.x migration map + new-chip capability boundary (v6.1.1 source tree and release notes), **52 docs in total**) and pitfall entries #36–81, #94–223, #227–256, #322–465. The project docs originate from source projects that were flashed and ran on real hardware (transcribed, not re-tested); #322–465 are official source-code deep reads. Every generation must state "not compiled or board-verified" and give a verification path (`idf.py build` → `flash` → `monitor`).

## Capabilities

**Code generation**

| Capability | Description |
|---|---|
| Complete project generation | Produces a full compilable project (main + CMakeLists + sdkconfig.defaults + partition table) from requirements (chip / module / peripherals / framework) |
| Dual-track framework | ESP-IDF 5.3.x primary (idf.py loop / component model / menuconfig / partition table); Arduino secondary (library management and 2.x→3.x migration) |
| Three-chip adaptation | Core/peripheral differences between classic ESP32 / ESP32-S3 / ESP32-C3 + pin-constraint checks (strapping / input-only / flash-pin / ADC channels) |
| Chip-family boundary | C6/C5/H2/H21/H4/C61/S31/P4: a 36-capability × 13-chip matrix, a per-chip strapping table and minimum versions per framework, all read from the v6.1.1 source; features not distilled are flagged — no fake support, no invented differences |
| IDF 6.x migration map | `idf-migration-v6.md`: old → new per domain (build / system / peripherals / storage / provisioning / security / network / wireless), changed defaults, migration order, patch-line behaviour changes (5.4–6.1.1); pitfalls #424–465 |

**Domain recipes** (references routed by scenario)

| Domain | Coverage |
|---|---|
| Peripherals | GPIO / UART / I2C (new driver) / SPI / LEDC (PWM, servo) / ADC (calibration) / gptimer / NVS / WS2812 |
| Networking & cloud | STA / AP event state machine / ESP-NOW / MQTT / HTTP / OTA (dual-partition rollback, brick-proof) |
| BLE | HID keyboard and media keys: init sequence, report descriptor, re-advertising after disconnect, both classic-BLE and NimBLE paths |
| Real-time control | Tick source / IMU calibration / complementary-filter attitude / PID / quadrotor mixing / arm-and-failsafe state machine |
| IoT gateway | Productionized PubSubClient / multi-environment config / command-envelope dispatch / power-loss replay |
| Voice AI | xiaozhi paradigm: board-abstraction factory / device state machine / WebSocket real-time audio protocol / brick-proof OTA |
| Sensors | MAX30102 heart-rate/SpO2: register init sequence / FIFO read / AMPD peak finding / R-ratio SpO2 |
| Motor control | TWAI (CAN) minimal loop / voltage-loop protocol / LQR gains / VMC wheel-leg / BLE remote vehicle |
| Educational robot | Mind+ graphical-programming extension library / MCPWM DC-motor H-bridge / PCNT quadrature encoder / FPV remote UART protocol / I2C scoreboard |
| MicroPython | asyncio service-oriented commercial firmware / Modbus master+slave / RS485 / MQTT+Home Assistant / Tuya TuyaLink direct / rule engine & alarms / W5500 dual-net / brick-proof OTA |
| RS-485 / Modbus master | RTU master from scratch: frame construction / CRC16 / exception codes / T3.5 timing / LUN multi-bus / ESP32 dual-track port (UART hardware RS485 mode vs manual DE) |
| BLE + WeChat mini-program peripheral | GATT single-characteristic command pipe / mini-program Bluetooth API chain / touchRead keys / CW timing and tolerance-window scoring / re-advertise fix / core 3.x migration |
| POV bare-eye 3D fan display | Polar-coordinate data model / WS2812 four-arm RMT driving / open-loop stepper sync and soft-start ramp / tjpgd streaming decode / offline video pre-decode / third-party MQTT cloud remote |
| ESP32-CAM dual-MCU coprocessor | AI-Thinker pin budget / esp_camera init paradigm / pseudo-MJPEG web stream / cross-MCU UART protocol / SoftAP field console / dead-code and protocol-drift evidence |
| Wi-Fi NAT relay router | APSTA dual-role / esp_netif_napt_enable data plane / minimal sdkconfig / channel-following constraint / infinite-reconnect semantics / README↔code deviation evidence |
| IoT watering control | Soil-moisture practical calibration (resistive/capacitive ADC tables) / L9110S truth table / four-step NTP-less time sync / device-side MQTT cmd-ack contract and LWT gap |
| IDF-track camera streaming | esp32-camera component & Kconfig / camera_config_t all fields / esp-wifi-connect web provisioning / true MJPEG three-part chunk + adaptive JPEG quality |
| Haptic knob with round display | SimpleFOC haptic algorithm (detent/dead-zone/out-of-range/idle correction/speed guard) / five haptic presets / LVGL GC9A01 round display + encoder ring menu / BLE media keys |
| Multi-app handheld emulator | OTA multi-application partition switching (launcher↔emulators) / SPI dirty-row display pipeline (DMA pool+checksum+scaling filter) / I2S external DAC / I2C gamepad / SDMMC 1-bit / ST7789V three-layer init |
| Production flashing package | Merged full-image layout and minimal partition table / Flash Download Tool batch flash with log audit / C3 GPIO11 VDD_SPI eFuse unlock / production SOP template |
| SPI display drivers | ILI9341/ST7789/ST7735/GC9A01 comparison and init skeletons / small-panel window offsets / color and endianness troubleshooting tree / dirty-row high-FPS pipeline / LVGL integration / esp_lcd component selection |
| Writer robot / closed-loop motion | L298N+MT6701 magnetic-encoder PID closed loop replacing stepper / lead-screw mm↔angle conversion / multi-turn unwrap / 16-byte binary command batch (GATT) / servo pen-lift / static-friction PWM compensation |
| LTE SMS / pager | AT command set vs URC event separation / complete SMS PDU send/receive (UCS2/7-bit/nibble swap) / concatenated-SMS UDH reassembly (dual IEI + LRU) / verification-code extraction and large display / dual-channel forwarding / AP+STA config page |
| Bemfa cloud / smart switch | Bemfa MQTT triple / SmartConfig ESPTOUCH provisioning loop / single-key multi-way selector state machine / NVS power-loss memory / cloud power switching (USB port / relay) |
| Smart-home Matter/Thread | esp-matter repo walkthrough: node/endpoint/attribute flow, C6 Thread commissioning, S3+H2 border router, RAM/flash budget |
| Edge AI deployment | ESP-DL `.espdl` quantized models: partition/rodata loading, quantization and operator limits, internal RAM + PSRAM budget, TFLite-Micro choice |
| Always-connected low power | ESP_PM DFS + auto light sleep: power-lock levels, peripheral constraints, Matter-compatible profile |
| Debug REPL | esp_console + linenoise: transports, command registration, argtable3, history persistence and production trimming |
| Low power | Three deep-sleep levels / wake sources / RTC memory / gpio_hold |

**Quality & troubleshooting**

| Capability | Description |
|---|---|
| Static discipline checks | `validate_esp_generated.py`: 16 rule classes — IRAM_ATTR / FromISR / critical-section direction / stack bytes / NVS-before-WiFi / BLE API in ISR / task-callback blocking / Arduino loop / MANIFEST pin declarations / legacy driver APIs (pitfall #101) / RS-485 DE timing (pitfall #120) |
| Doc symbol check | `verify_symbols.py`: every API name, Kconfig name and header path cited by the 52 domain docs and SKILL.md is checked against an ESP-IDF v5.3.1 tree pinned by commit (incl. the NimBLE / esp-mqtt submodules and the managed-component repos the docs cite), while the new names in the 6.x migration doc are checked against a v6.1.1 tree as well; any unverified name or stale exemption fails the run, and every exemption needs a reason |
| Real compile CI | `build.yml`: `espressif/idf:v5.3.1` container runs `idf.py build` on examples (esp32/S3/C3 targets) + arduino-cli 1.5.1 (core 3.3.12 pinned) on three boards; monthly cron catches upstream drift; the `idf-v6` job builds the same example (esp32/S3/C3/C6) in an `espressif/idf:v6.1.1` container |
| Supply-chain pinning | All actions in three workflows pinned to commit SHAs (arduino/setup-arduino-cli's `@v2` is a moving branch — pinned to v2.1.0); `.gitattributes` normalizes line endings; versions in `CHANGELOG.md` |
| Pin declaration manifest | A `/* === EASYESP MANIFEST V1 === */` block (target/pins) at the top of the main file; the checker verifies declaration↔code consistency: chip pin existence / one function per pin / all used pins declared |
| 465-entry pitfall list | Symptom→root-cause→fix three-column table: power / strapping / concurrency / networking / real-world projects / sensors / voice AI / motor control / production manual / educational robotics / MicroPython commercial / Modbus master / BLE mini-program / POV fan / ESP32-CAM cart / Wi-Fi NAT relay / IoT watering / camera IDF track / haptic knob / handheld emulator / production flashing / SPI displays / writer-robot motion / LTE SMS pager / Bemfa cloud / Ethernet / USB-OTG TinyUSB / ESP-NOW Mesh FDRS / production security / Matter Thread / core dump / edge AI ESP-DL / ESP_PM light sleep / esp_console REPL / ESP-IDF 6.x migration |
| Symptom quick reference | Guru Meditation dump / watchdog / reset reasons / Wi-Fi disconnect codes → three-step localization |
| Production readiness | Memory leaks & fragmentation / stack watermark / weak-network throttling / OTA production rules / 12-item pre-production checklist |
| Verification ladder & completion contract | Seven rungs: doc-aligned → static check → compiled → flashed → boot confirmed → functionally tested → field-verified; deliverables reported item by item (changes / checks actually run / device actions / observed behavior / assumptions); exact target confirmed and authorized before flashing or eFuse changes |

## Repository layout

| Path | Content |
|---|---|
| `SKILL.md` | Skill entry: mode routing, six-step workflow, 11 hard constraints, self-check list, project-archetype routing table |
| `package.json` + `cordis.patch.yml` + `lib/index.js` | DSH plugin package: `dsh.bundle.patch` registers a skill provider that reads the root `SKILL.md` with the package root as resource base (zero npm dependencies, no build step) |
| `references/` | 52 knowledge documents (full list below) |
| `templates/` | `main_idf.c` (IDF skeleton with EASYESP MANIFEST V1 pin block), `main_arduino.ino` (Arduino skeleton), `sdkconfig.defaults` (config baseline), `reference-skeleton.md` (standard reference-doc skeleton to copy) |
| `scripts/validate_esp_generated.py` | Discipline checker: IRAM_ATTR/FromISR/critical-section direction/stack bytes/NVS-before-WiFi/BLE API in ISR/BLE callback blocking/Arduino loop/MANIFEST pin-declaration checks etc.; must have zero `VIOLATION`s before delivery; pure Python stdlib, no third-party deps |
| `scripts/detect_esp_project.py` | Read-only project detector: target/flash/partition table/OTA/component deps/IDF·Arduino·MicroPython track/encoding/conflicts + validator command; output envelope shared with embed's detect_mcu_project.py |
| `scripts/check_eval_answer.py` | Mechanical answer-signal checker (byte-identical to embed): `answer_signals` substring/alternatives, `review_signals` for human review, `--self-test` |
| `scripts/verify_symbols.py` | Doc symbol check: API names / Kconfig names / header paths cited by references/*.md and SKILL.md against an ESP-IDF v5.3.1 tree (6.x names also against v6.1.1); scope and exemptions live in `scripts/verify_symbols.toml`; exit 0 all pass, 1 unverified names, 2 environment problem
| `scripts/fetch_verify_refs.py` | Fetches the reference source trees the check needs, pinned by commit (sparse checkout, ~132 MB); `--run` verifies right after fetching; retries on dropped connections and stops early if 3 trees in a row can't connect |
| `scripts/ci_check.py` | CI regression: 12 validator samples + cross-file manifest three-dir baseline + rule unit tests + evals.json contract + detector tests/smoke + resource-table/pitfall-numbering/doc-count + version and skill-contract assertions + symbol checker / fetch script unit tests |
| `examples/blink_uart_demo/` | Complete minimal compilable IDF project (blink + logging; idf.py build on three CI targets) |
| `examples/arduino_blink_uart/` | Arduino-track minimal sketch (blink + heartbeat; arduino-cli build on three boards) |
| `tests/bad_sample*.c*` | Deliberately violating negative samples (BLE, MANIFEST, RS-485 DE timing, esp_event blocking), used for checker self-tests |
| `tests/evals.json` | Skill behaviour contract (same schema as embed): 10 generation + 6 negative/boundary + 3 danger (erase/eFuse/Secure Boot) cases; `check_eval_answer.py` judges answer signals per case |
| `tests/test_detect_esp_project.py` | Detector unit tests: target/flash/partition overflow and overlap/target conflict/Arduino/MicroPython/encoding |
| `tests/rule_snippets/` + `tests/run_rule_tests.py` | Rule-level unit tests: one minimal snippet per rule, asserting the rule ID fires and no R0 (message wording vs RULE_TABLE mismatch alerts immediately); R16 runs with `--idf-version` 6 plus a contract that the default 5.3 mode never reports R16 |
| `tests/test_r16_against_tree.py` | R16 table self-check: every "removed / deprecated in 6.x" name in the validator is re-verified against a full ESP-IDF source tree (`--idf <tree>`) — removed names must have zero hits, deprecated ones must carry a deprecated attribute or a header-level `#warning`; re-run by the idf-v6 CI job whenever examples / tests / the validator change |
| `tests/manifest_ok/` `tests/project_conflict/` `tests/target_conflict/` | Cross-file aggregation samples: positive/negative cases for multi-component pin conflict (M5) and target conflict (M6) |
| `.github/` | CI workflows (ci.yml static regression + doc symbol check, build.yml real compilation), traffic recording (traffic-record.yml), issue templates (bug report / knowledge suggestion) |
| `ROADMAP.md` | Distillation progress and next-batch topics |
| `CONTRIBUTING.md` | Contribution guide: doc conventions, validator discipline, distillation workflow |

<details>
<summary><b>All 52 documents under references/</b> (plus index.md full index; click to expand)</summary>

| Document | Content |
|---|---|
| `index.md` | Full resource index (52 docs + templates/scripts/examples/tests "when to read" index, moved out of SKILL.md in v1.4.0) |
| `esp-idf-basics.md` | IDF project loop: layout / CMake component model / idf.py commands / menuconfig / partitions / logging |
| `arduino-track.md` | Arduino track: installation / library management / API mapping to IDF / applicability boundaries |
| `chip-boundary-new-chips.md` | New-chip capability boundary (from the v6.1.1 source): 36-capability × 13-chip matrix / per-chip strapping / minimum versions per framework / selection rules (source-level, not board-verified) |
| `chip-family-notes.md` | Three-chip differences: cores / peripherals / memory / USB / selection cheatsheet |
| `gpio-pinout-guide.md` | Pin allocation: strapping restrictions / input-only / flash pins / ADC channel mapping |
| `isr-and-concurrency-rules.md` | Interrupt discipline: IRAM_ATTR / FromISR / critical-section direction / volatile / queues |
| `freertos-on-esp32.md` | FreeRTOS: tasks / stack-bytes semantics / priorities / core binding / watchdogs |
| `peripheral-recipes.md` | Peripheral recipes: GPIO/UART/I2C/SPI/LEDC/ADC/NVS/gptimer/WS2812 |
| `multibutton-input-fsm.md` | Button input FSM (MultiButton v1.1.1): click/double-click/long-press/repeat classification, FSM deep read, dual-track integration, vendor decision |
| `wifi-networking.md` | Wi-Fi full stack: STA/AP/event maching/ESP-NOW/MQTT/HTTP/OTA rollback |
| `ble-hid-arduino.md` | BLE HID keyboard: init sequence / report descriptor / re-advertising after disconnect / 2.x-3.x migration |
| `realtime-control.md` | Real-time control: tick source / super-loop / IMU calibration / complementary filter / PID / mixing / safety state machine |
| `idf-migration-v6.md` | ESP-IDF 6.x migration map (official migration guides transcribed from the v6.1.1 source tree): per-domain fixes + changed defaults + migration order + patch-line behaviour changes (5.4–6.1.1); not compiled under 6.x except the CI example |
| `iot-gateway-patterns.md` | IoT gateway: multi-environment config / productionized PubSubClient / command dispatch / power-loss replay |
| `voice-assistant-xiaozhi.md` | Voice AI assistant (xiaozhi transcription): build / device state machine / WebSocket protocol / AFE audio pipeline / board factory / brick-proof OTA |
| `sensor-max30102.md` | MAX30102 heart-rate/SpO2: wiring / register init sequence / FIFO / AMPD heart rate / R-ratio SpO2 |
| `motor-control-foc.md` | Motor control & CAN: TWAI loop / voltage-loop protocol / LQR real-time K / VMC Jacobian / BLE remote vehicle |
| `mindplus-robot-ext.md` | Mind+ educational robot extension: extension-library structure / MCPWM motor H-bridge / PCNT encoder / FPV remote UART protocol / I2C scoreboard |
| `micropython-env-controller.md` | MicroPython commercial engineering paradigm (env-controller): asyncio service-oriented / Modbus master+slave / RS485 / MQTT+HA / Tuya TuyaLink / rule engine / W5500 / brick-proof OTA |
| `modbus-rtu-485.md` | RS-485 & Modbus RTU master from scratch (tiny485-mbrtu): protocol facts / CRC16 / ESP-IDF and Arduino dual-track port |
| `ble-weapp-morse-trainer.md` | BLE + WeChat mini-program peripheral (cw_esp32_ble_weapp): mini-program Bluetooth API chain / GATT single-characteristic command pipe / re-advertise fix / touchRead keys / CW timing and tolerance window / core 3.x migration |
| `pov-fan-display.md` | POV bare-eye 3D fan display: polar-coordinate data model / open-loop stepper sync & soft start / WS2812 four-arm RMT / tjpgd streaming decode / offline video pre-decode / third-party MQTT cloud remote / IDF 4.4→5.3 migration line |
| `esp32cam-stm32-bridge.md` | ESP32-CAM dual-MCU coprocessor: AI-Thinker pin budget / camera init paradigm / pseudo-MJPEG polling stream / cross-MCU UART protocol / dead-code and protocol-drift evidence |
| `wifi-nat-relay.md` | Wi-Fi NAT relay router: APSTA+NAT two-call data plane / minimal sdkconfig / channel following / README↔code deviation evidence |
| `watering-iot-mqtt.md` | IoT watering controller: soil-moisture calibration tables / L9110S truth table / four-step NTP-less time sync / device-side MQTT contract and semantic drift |
| `idf-camera-mjpeg.md` | IDF-track camera streaming: component & Kconfig table / camera_config_t fields / esp-wifi-connect provisioning / MJPEG adaptive quality / start-stop lifecycle |
| `lvgl-knob-haptics.md` | Haptic knob & LVGL round display: SimpleFOC haptic algorithm / five presets / task concurrency discipline / GC9A01 port / ring menu |
| `retrogo-s3-handheld.md` | Multi-app handheld emulator (retro-go ESP32-S3): OTA multi-app switching / SPI dirty-row display pipeline / I2S external DAC / SDMMC 1-bit / ST7789V init / BBPLL overclock |
| `production-flash-pack.md` | Production flashing package (ESP32-C3): merged image layout / C3 GPIO11 VDD_SPI eFuse unlock / FDT batch flash with log audit / production SOP |
| `display-recipes.md` | SPI display driver recipes (five-project aggregate): four-display comparison / init skeletons / dirty-row high-FPS pipeline / endianness troubleshooting tree / LVGL / esp_lcd selection |
| `writerbot-motion-platform.md` | Writer robot / closed-loop motion platform: L298N+MT6701+PID closed loop replacing stepper / lead-screw conversion / multi-turn unwrap / 16-byte command batch / NimBLE GATT three services / servo pen-lift |
| `sms-pager-lte.md` | LTE SMS pager (EDA-Pager): AT command set & URC handling / complete SMS PDU send/receive / concatenated-SMS UDH reassembly / verification-code extraction / dual-channel forwarding / 12 AT·PDU·Web security pitfalls |
| `bemfa-usb-switch.md` | Bemfa cloud smart switch (esp_usb_hub): Bemfa MQTT triple / SmartConfig provisioning loop / single-key multi-way selector / minimalist consumer-IoT template |
| `i2s-audio-recipes.md` | I2S audio recipes (four-project aggregate): hardware form comparison / old-vs-new driver full comparison + complete code / DMA watermark ms budgeting / recording recipes / voice-pipeline summary / three WAV pitfalls |
| `ethernet-rmii.md` | Ethernet dual route (pocket-dial): RMII full init + W5500 dual-board measured comparison + GPSPI divider evidence + L2 frame hook rules + 10 pitfalls |
| `usb-otg-tinyusb.md` | USB-OTG/TinyUSB dual stack (espressif/esp-usb deep read): esp_tinyusb v3 install fields + descriptor system (IAD composite/PID bitmap/default coverage) + CDC/MSC recipes + PM & remote wake + host-class driver cheatsheet + Type-C + v3 migration list + 12 pitfalls |
| `espnow-mesh-fdrs.md` | ESP-NOW Mesh (FDRS v2.0.1 deep read): event→action macro-routed gateway / LoRa+ESP-NOW dual transport / dual addressing / DataReading frame / time-sync arbitration / MQTT front-end bridge / porting lessons / 22 pitfalls |
| `secure-boot-flash-encryption.md` | Production security quartet (esp-idf examples/security + esp_secure_cert_mgr deep read): Secure Boot V2 chain / flash-encryption production commands / NVS encryption two routes / Key Manager RSA-DS / JTAG three-level disable & RMA / factory-provisioned certificate TLV / 20 pitfalls |
| `production-readiness.md` | Production engineering discipline: memory leaks & fragmentation / stack watermark / weak-network throttling / OTA rules / low-power layering / pre-production checklist |
| `power-and-sleep.md` | Low power: deep-sleep paradigm / wake sources / RTC memory / gpio_hold |
| `symptom-quickref.md` | Symptom quick reference: Guru Meditation/WDT/reset reasons/connection error codes → three-step localization; symptom→pitfall-number full mapping #1–465 |
| `known-pitfalls.md` | 465 pitfalls: ESP-IDF 6.x migration/ power/strapping/concurrency/network/real projects/sensors/voice AI/motor control/production manual/educational robotics/MicroPython commercial/Modbus master/BLE mini-program/POV fan/ESP32-CAM cart/Wi-Fi NAT relay/IoT watering/camera IDF track/haptic knob/handheld emulator/production flashing/SPI displays/writer-robot motion/LTE SMS pager/Bemfa cloud/Ethernet/USB-OTG TinyUSB/ESP-NOW Mesh FDRS/production security/Matter Thread/core dump/edge AI ESP-DL/ESP_PM light sleep/esp_console REPL — symptom→root cause→fix |
| `self-update.md` | Self-update handbook: host-directory discovery (codex/claude/dsh), per-install-form update commands (git pull / npx skills update / DSH reinstall), verification & version report, failure handling, boundaries |
| `idf-ble-nimble.md` | IDF-track NimBLE/GATT: chip matrix / integration lifecycle / table-driven services / count-start resource model / EXT_ADV / security binding / 13 pitfalls (esp-nimble official source deep read, not board-verified) |
| `ulp-riscv-coprocessor.md` | ULP-RISC-V (S2/S3) & LP core (C6): chip differences / development model / wake-source matrix / ULP APIs / build Kconfig / 13 pitfalls (official source deep read) |
| `classic-bt-a2dp.md` | Classic Bluetooth A2DP Sink (ESP32 only): capability matrix / init order / events & data flow / data_cb→ringbuf→I2S / latency reporting / 9 pitfalls (official source deep read) |
| `idf-camera-driver.md` | esp32-camera driver internals: layering / frame-buffer DMA / camera config matrix / JPEG dual semantics / probe-chain PID contention / 16 pitfalls (component source deep read) |

</details>

## Installation

Repository: https://github.com/wdcjx/easyesp

**Universal one-liner (Claude Code / Codex and other mainstream agent CLIs)**:

```bash
npx skills add wdcjx/easyesp
```

This path is already verified on the author's embed repository: it detects the skill name, brings along `references/`, `scripts/` (validator), `templates/` etc., and writes `skills-lock.json` for reproducible team installs.

**DeepSeek Harness (DSH)**: install as a plugin (recommended; registers the `easyesp` skill automatically):

```bash
dsh plugin --profile web add github:wdcjx/easyesp
```

Alternatively, use Sidebar → "Skill library" → paste the repository URL https://github.com/wdcjx/easyesp (auto-clone + hot reload), or place the whole `easyesp` folder under `~/.dsh/skills/easyesp`.

**Manual**: `git clone https://github.com/wdcjx/easyesp.git`, rename the folder to `easyesp`, and place it under `~/.claude/skills/` (or `~/.dsh/skills/`).

> Note: the install directory name must match `name: easyesp` in SKILL.md.

**Local developer (Windows, instant effect from a local checkout)**: junction mount — repository edits sync with zero copy:

```powershell
New-Item -ItemType Junction -Path "$env:USERPROFILE\\.dsh\\skills\\easyesp" -Target "<checkout-path>"
```

Once installed, mentioning ESP32 / ESP-IDF / Arduino / WiFi / blink and similar keywords in any session triggers the skill automatically, or you can name `easyesp` directly.

**Update**: tell the agent "update easyesp skill" and it follows the matching path — skills-CLI installs run `npx skills update` (native subcommand; reads `skills-lock.json` written at install time and overwrites idempotently); clone installs run `git pull origin main` (auto-retry on network jitter); DSH skill-library installs just re-paste the repository URL, and plugin installs use `dsh plugin --profile web update`. After updating, the agent reports the version change (doc count / pitfall count / new project docs).

## Quick start

- **Generate code**: describe the requirement (chip/module, peripherals, framework); the agent follows the six-step workflow to produce a complete project.
- **Discipline check**: `python scripts/validate_esp_generated.py <files...>` or `--dir <directory>`; exit code 0=pass, 1=VIOLATION, 2=usage error.
- **Troubleshooting**: paste the Guru Meditation / WDT / reset log; follow the three-step method in `references/symptom-quickref.md`.
- **Checker self-test**: `python scripts/validate_esp_generated.py tests/bad_sample_isr.c tests/bad_sample_task.c tests/bad_sample_ble.cpp tests/manifest_bad_sample.c tests/bad_sample_rs485.c tests/bad_sample_esp_event.c` (must FAIL), then `templates/main_idf.c tests/good_sample_ble.cpp tests/manifest_good_sample.c examples/blink_uart_demo/main/blink_uart_demo.c examples/arduino_blink_uart/arduino_blink_uart.ino` (must PASS); structured output via `--format json` (rule ID / line / severity).
- **Retrofit an existing project**: run `python scripts/detect_esp_project.py <dir> --json` first to read target / flash / partition table / component deps / conflicts, then cross-check the report.
- **Eval contract**: `python scripts/check_eval_answer.py --self-test`; judge live answers with the `<eval_id>.md` convention in `evals/README.md`.
- **Rule-level unit tests**: `python tests/run_rule_tests.py` (29 rule cases + 3 contract cases: one minimal snippet per rule; R16 runs with `--idf-version` 6).
- **R16 table self-check**: `python tests/test_r16_against_tree.py --idf <ESP-IDF source tree>` (needs a full checkout; the idf-v6 CI job uses `$IDF_PATH` inside the container, once on the esp32 target).
- **Full CI regression**: `python scripts/ci_check.py` (12 validator samples + cross-file three directories + rule unit tests + consistency checks — same as GitHub Actions ci.yml; build.yml additionally compiles for real).
- **Doc symbol check** (needs network; about 20 seconds on a CI runner, minutes to tens of minutes on a slow link): `python scripts/fetch_verify_refs.py --run` — fetches ESP-IDF v5.3.1, v6.1.1 and the managed-component trees pinned by commit, verifies the docs, then re-checks the validator's R16 table against the v6.1.1 tree; drop `--run` to fetch only.

## Contributing

- Wrong API usage, missing recipes, new pitfalls: open an [Issue](https://github.com/wdcjx/easyesp/issues) (two templates: bug report / knowledge suggestion) or send a PR; conventions in [CONTRIBUTING.md](CONTRIBUTING.md).
- Measured conclusions from real projects (compile → flash → run on board) are especially welcome: help move entries from "not board-verified" to verified.

## Maintenance

When an API usage is wrong, a new recipe/pitfall/checker rule appears: **after user consent**, update the corresponding file and record it in [ROADMAP.md](ROADMAP.md). After the first measured project (compile → flash → on-board), write the corrections back and update the status declaration.

## References

- ESP-IDF Programming Guide: <https://docs.espressif.com/projects/esp-idf/en/v5.3/esp32/>
- arduino-esp32 (3.x): <https://docs.espressif.com/projects/arduino-esp32/en/latest/>
- ESP32 technical reference manuals and datasheets (source of chip and pin facts)

## License

MIT, see [LICENSE](LICENSE).
