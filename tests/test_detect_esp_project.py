#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""detect_esp_project.py 的规则级单测（纯标准库，临时目录，不依赖 IDF/硬件）。

跑法：python tests/test_detect_esp_project.py
每条用例建一个最小工程树，跑 CLI --json，断言关键字段与冲突码。
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DET = os.path.join(ROOT, "scripts", "detect_esp_project.py")


def write(root, rel, text, enc="utf-8"):
    path = os.path.join(root, rel.replace("/", os.sep))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding=enc, newline="\n") as f:
        f.write(text)
    return path


def detect(root):
    r = subprocess.run([sys.executable, DET, root, "--json"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode not in (0, 1):
        raise AssertionError("detector exit %s\n%s\n%s" % (r.returncode, r.stdout, r.stderr))
    return json.loads(r.stdout), r.returncode


class DetectTests(unittest.TestCase):
    def make_idf(self, root):
        write(root, "CMakeLists.txt",
              'cmake_minimum_required(VERSION 3.16)\n'
              'include($ENV{IDF_PATH}/tools/cmake/project.cmake)\n'
              'project(demo)\n')
        write(root, "main/CMakeLists.txt",
              'idf_component_register(SRCS "main.c"\n'
              '                       INCLUDE_DIRS "."\n'
              '                       REQUIRES driver nvs_flash\n'
              '                       PRIV_REQUIRES esp_timer)\n')
        write(root, "sdkconfig.defaults",
              'CONFIG_IDF_TARGET="esp32s3"\n'
              'CONFIG_ESPTOOLPY_FLASHSIZE="8MB"\n'
              'CONFIG_ESPTOOLPY_FLASHMODE_QIO=y\n'
              'CONFIG_ESPTOOLPY_FLASHFREQ_80M=y\n'
              'CONFIG_PARTITION_TABLE_CUSTOM_FILENAME="partitions.csv"\n'
              'CONFIG_SPIRAM=y\n')
        write(root, "partitions.csv",
              '# Name, Type, SubType, Offset, Size, Flags\n'
              'nvs, data, nvs, 0x9000, 0x5000,\n'
              'otadata, data, ota, 0xe000, 0x2000,\n'
              'nvs_keys, data, nvs_keys, 0x10000, 0x1000, encrypted\n'
              'factory, app, factory, 0x20000, 1M,\n')
        write(root, "idf_component.yml",
              'dependencies:\n  espressif/esp_websocket_client: "^1.2.0"\n')
        write(root, "dependencies.lock",
              'dependencies:\n  espressif/esp_websocket_client:\n    version: "1.2.0"\n')
        write(root, "main/gbk.c", "// 中文 GBK 注释\nint main(void){return 0;}\n", enc="gb18030")
        os.makedirs(os.path.join(root, "managed_components", "espressif__foo"), exist_ok=True)

    def test_idf_project_facts(self):
        with tempfile.TemporaryDirectory() as d:
            self.make_idf(d)
            R, rc = detect(d)
            self.assertEqual(rc, 0)
            self.assertEqual(R["framework"], "idf")
            self.assertEqual(R["target"]["value"], "esp32s3")
            self.assertEqual(R["family"], "ESP32-S3")
            self.assertEqual(R["flash"]["size_mb"], 8)
            self.assertEqual(R["flash"]["mode"], "QIO")
            self.assertEqual(R["flash"]["freq"], "80M")
            self.assertTrue(R["partitions"]["custom"])
            self.assertEqual(R["partitions"]["source"], "partitions.csv")
            self.assertTrue(R["partitions"]["ota"])
            self.assertTrue(R["partitions"]["nvs_keys"])
            self.assertTrue(R["partitions"]["encrypted"])
            self.assertIn("driver", R["components"]["requires"])
            self.assertIn("esp_timer", R["components"]["priv_requires"])
            self.assertIn("espressif__foo", R["components"]["managed"])
            self.assertEqual(R["components"]["yml"], ["espressif/esp_websocket_client"])
            self.assertEqual(R["encodings"].get("gb18030"), 1)
            self.assertIn('validate_esp_generated.py', R["validator_cmd"])
            self.assertIn('--dir', R["validator_cmd"])
            self.assertEqual(R["conflicts"], [])

    def test_partition_exceeds_flash(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "CMakeLists.txt",
                  'cmake_minimum_required(VERSION 3.16)\ninclude($ENV{IDF_PATH}/tools/cmake/project.cmake)\nproject(big)\n')
            write(d, "sdkconfig.defaults", 'CONFIG_IDF_TARGET="esp32s3"\nCONFIG_ESPTOOLPY_FLASHSIZE="2MB"\nCONFIG_PARTITION_TABLE_CUSTOM_FILENAME="partitions.csv"\n')
            write(d, "partitions.csv", '# Name, Type, SubType, Offset, Size, Flags\nnvs, data, nvs, 0x9000, 0x5000,\nfactory, app, factory, 0x10000, 4M,\n')
            R, rc = detect(d)
            self.assertEqual(rc, 1)
            self.assertIn("PARTITION_EXCEEDS_FLASH", [c["code"] for c in R["conflicts"]])

    def test_partition_overlap(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "sdkconfig.defaults", 'CONFIG_IDF_TARGET="esp32"\nCONFIG_ESPTOOLPY_FLASHSIZE="4MB"\nCONFIG_PARTITION_TABLE_CUSTOM_FILENAME="partitions.csv"\n')
            write(d, "partitions.csv", '# Name, Type, SubType, Offset, Size, Flags\nnvs, data, nvs, 0x9000, 0x5000,\napp0, app, ota_0, 0x9000, 1M,\n')
            R, rc = detect(d)
            self.assertEqual(rc, 1)
            self.assertIn("PARTITION_OVERLAP", [c["code"] for c in R["conflicts"]])

    def test_target_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "CMakeLists.txt",
                  'cmake_minimum_required(VERSION 3.16)\nset(IDF_TARGET "esp32s3")\ninclude($ENV{IDF_PATH}/tools/cmake/project.cmake)\nproject(mismatch)\n')
            write(d, "sdkconfig.defaults", 'CONFIG_IDF_TARGET="esp32"\nCONFIG_ESPTOOLPY_FLASHSIZE="4MB"\n')
            R, rc = detect(d)
            self.assertEqual(rc, 1)
            self.assertIn("TARGET_MISMATCH", [c["code"] for c in R["conflicts"]])

    def test_arduino_project(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "sketch.ino", '#include <Arduino.h>\nvoid setup(){}\nvoid loop(){}\n')
            R, rc = detect(d)
            self.assertEqual(rc, 0)
            self.assertEqual(R["framework"], "arduino")
            self.assertEqual(R["project"]["name"], "sketch")
            self.assertIn('--dir', R["validator_cmd"])

    def test_micropython_project(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "main.py", 'import machine\nprint("hi")\n')
            R, rc = detect(d)
            self.assertEqual(rc, 0)
            self.assertEqual(R["framework"], "micropython")
            self.assertIsNone(R["validator_cmd"])
            self.assertIn("不适用", R["validator_note"])

    # ---------- 空偏移分区表（IDF 示例写法） ----------
    BLANK_TABLE = (
        "# Name,   Type, SubType, Offset,   Size, Flags\n"
        "nvs,      data, nvs,     ,         0x4000,\n"
        "otadata,  data, ota,     ,         0x2000,\n"
        "phy_init, data, phy,     ,         0x1000,\n"
        "factory,  app,  factory, ,         1500k,\n"
        "littlefs, data, spiffs,  ,         6M,\n")

    def _idf_shell(self, root, sdk_extra=""):
        write(root, "CMakeLists.txt",
              'cmake_minimum_required(VERSION 3.16)\ninclude($ENV{IDF_PATH}/tools/cmake/project.cmake)\nproject(blank)\n')
        write(root, "sdkconfig.defaults",
              'CONFIG_IDF_TARGET="esp32s3"\nCONFIG_ESPTOOLPY_FLASHSIZE="8MB"\n'
              'CONFIG_PARTITION_TABLE_CUSTOM_FILENAME="partitions.csv"\n' + sdk_extra)
        write(root, "partitions.csv", self.BLANK_TABLE)

    def test_partition_blank_offsets_follow_idf_rules(self):
        # 整表留空偏移：首行 = 分区表偏移 0x8000 + 0x1000，app 分区对齐 64KB
        with tempfile.TemporaryDirectory() as d:
            self._idf_shell(d)
            R, rc = detect(d)
            self.assertEqual(rc, 0)
            self.assertEqual([(e["name"], e["offset"]) for e in R["partitions"]["entries"]],
                             [("nvs", "0x9000"), ("otadata", "0xD000"), ("phy_init", "0xF000"),
                              ("factory", "0x10000"), ("littlefs", "0x187000")])
            self.assertEqual(R["partitions"]["end_kb"], 7708.0)

    def test_partition_blank_offsets_honor_table_offset(self):
        # 放大 bootloader 后把分区表挪到 0xd000：首个空偏移分区从 0xe000 起
        with tempfile.TemporaryDirectory() as d:
            self._idf_shell(d, "CONFIG_PARTITION_TABLE_OFFSET=0xd000\n")
            R, _ = detect(d)
            self.assertEqual(R["partitions"]["entries"][0]["offset"], "0xE000")

    def test_partition_app_aligns_to_64kb(self):
        table = ("nvs,     data, nvs,     0x9000, 0x5000,\n"
                 "otadata, data, ota,     0xe000, 0x2000,\n"
                 "factory, app,  factory, ,      0x100000,\n"   # 0x10000 + 0x100000 = 0x110000
                 "nvs2,    data, nvs,     ,      0x1000,\n"     # 紧接 0x110000
                 "ota_0,   app,  ota_0,   ,      0x100000,\n")  # 0x111000 → 对齐到 0x120000
        with tempfile.TemporaryDirectory() as d:
            self._idf_shell(d)
            write(d, "partitions.csv", table)
            R, _ = detect(d)
            got = {e["name"]: e["offset"] for e in R["partitions"]["entries"]}
            self.assertEqual((got["factory"], got["nvs2"], got["ota_0"]),
                             ("0x10000", "0x110000", "0x120000"))

    # ---------- 大文件截断读 ----------
    def test_truncated_large_file_keeps_encoding(self):
        # >1MB 源文件在 400,000（框架扫描）与 1,000,000（编码统计）两处读取上限上都切在多字节字符中间：
        # 仍须判为原编码，不得降级成 latin-1 / GBK
        def big(marker):
            head = b"a" * 399_999 + marker                    # 第 400,000 字节落在字符中间
            mid = b"b" * (999_999 - len(head)) + marker       # 第 1,000,000 字节亦然
            return head + mid + b"\n// tail\n" + b"c" * 64

        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "main"))
            with open(os.path.join(d, "main", "font_utf8.c"), "wb") as f:
                f.write(big("中".encode("utf-8")))
            with open(os.path.join(d, "main", "font_gbk.c"), "wb") as f:
                f.write(big("中".encode("gb18030")))
            R, rc = detect(d)
            self.assertEqual(rc, 0)
            self.assertEqual(R["encodings"], {"utf-8": 1, "gb18030": 1})
            self.assertIn("GBK_SOURCE", [x["code"] for x in R["info"]])

    # ---------- Arduino 轨的分区表与 Flash Size ----------
    ARDUINO_CSV = ("nvs, data, nvs, 0x9000, 0x5000,\n"
                   "otadata, data, ota, 0xe000, 0x2000,\n"
                   "app0, app, ota_0, 0x10000, 0x300000,\n")
    ARDUINO_SKETCH = "#include <Arduino.h>\nvoid setup(){}\nvoid loop(){}\n"

    def test_arduino_csv_is_conditional(self):
        # Arduino IDE 只有在 Partition Scheme 选 Custom 时才读 sketch 目录的 partitions.csv
        with tempfile.TemporaryDirectory() as d:
            write(d, "cam/cam.ino", self.ARDUINO_SKETCH)
            write(d, "cam/partitions.csv", self.ARDUINO_CSV)
            R, rc = detect(os.path.join(d, "cam"))
            self.assertEqual((rc, R["framework"]), (0, "arduino"))
            self.assertTrue(R["partitions"]["custom"])
            self.assertIn("PARTITION_CSV_CONDITIONAL", [x["code"] for x in R["info"]])
        # PlatformIO 的 board_build.partitions 明确指向它 → 生效，不再提示
        with tempfile.TemporaryDirectory() as d:
            write(d, "cam/cam.ino", self.ARDUINO_SKETCH)
            write(d, "cam/partitions.csv", self.ARDUINO_CSV)
            write(d, "platformio.ini", "[env:cam]\nplatform = espressif32\nboard = esp32cam\nframework = arduino\n"
                                      "board_build.partitions = cam/partitions.csv\n")
            R, rc = detect(d)
            self.assertEqual(R["partitions"]["source"], "cam/partitions.csv")
            self.assertNotIn("PARTITION_CSV_CONDITIONAL", [x["code"] for x in R["info"]])
        # board_build.partitions 指向内置方案（工程里没有该 csv）→ 记为内置并点名
        with tempfile.TemporaryDirectory() as d:
            write(d, "cam/cam.ino", self.ARDUINO_SKETCH)
            write(d, "platformio.ini", "[env:cam]\nplatform = espressif32\nboard = esp32cam\nframework = arduino\n"
                                      "board_build.partitions = huge_app.csv\n")
            R, rc = detect(d)
            self.assertFalse(R["partitions"]["custom"])
            self.assertEqual(R["partitions"]["builtin"], "huge_app.csv")

    def test_flashsize_detect_warns(self):
        # FLASHSIZE_DETECT=y：sdkconfig 的 Flash Size 不是实片容量，必须提示核对
        with tempfile.TemporaryDirectory() as d:
            self._idf_shell(d, "CONFIG_ESPTOOLPY_FLASHSIZE_DETECT=y\n")
            R, rc = detect(d)
            self.assertEqual(rc, 0)                       # warning 不算冲突
            self.assertTrue(R["flash"]["auto_detect"])
            self.assertIn("FLASHSIZE_AUTODETECT", [w["code"] for w in R["warnings"]])

    def test_repo_example_smoke(self):
        R, rc = detect(os.path.join(ROOT, "examples", "blink_uart_demo"))
        self.assertEqual(rc, 0)
        self.assertEqual(R["framework"], "idf")
        self.assertEqual(R["project"]["name"], "blink_uart_demo")
        self.assertIn('validate_esp_generated.py', R["validator_cmd"])

    def test_validator_idf_version_from_sdkconfig(self):
        # CONFIG_IDF_INIT_VERSION 只认 sdkconfig（生成物）：主版本 ≥ 6 → validator_cmd 带 --idf-version；
        # < 6 → 不带（默认 5.3 口径），但要提示「这个值不随升级改变」；只写在 sdkconfig.defaults 里 → 不采信。
        with tempfile.TemporaryDirectory() as d:
            self._idf_shell(d)
            write(d, "main/main.c", "void app_main(void){}\n")
            write(d, "sdkconfig", 'CONFIG_IDF_TARGET="esp32s3"\nCONFIG_IDF_INIT_VERSION="6.1.1"\n')
            R, rc = detect(d)
            self.assertEqual(rc, 0)
            self.assertEqual(R["idf_init_version"], "6.1.1")
            self.assertTrue(R["validator_cmd"].endswith('--idf-version 6.1.1'), R["validator_cmd"])
            self.assertIn("idf-migration-v6.md", R["validator_note"])
        with tempfile.TemporaryDirectory() as d:
            self._idf_shell(d)
            write(d, "main/main.c", "void app_main(void){}\n")
            write(d, "sdkconfig", 'CONFIG_IDF_TARGET="esp32s3"\nCONFIG_IDF_INIT_VERSION="5.3.1"\n')
            R, rc = detect(d)
            self.assertEqual(R["idf_init_version"], "5.3.1")
            self.assertNotIn("--idf-version", R["validator_cmd"])
            self.assertIn("--idf-version 6", R["validator_note"])
        with tempfile.TemporaryDirectory() as d:
            self._idf_shell(d, 'CONFIG_IDF_INIT_VERSION="6.1.1"\n')      # 只在 defaults 里：不采信
            write(d, "main/main.c", "void app_main(void){}\n")
            R, rc = detect(d)
            self.assertIsNone(R["idf_init_version"])
            self.assertNotIn("--idf-version", R["validator_cmd"])
        with tempfile.TemporaryDirectory() as d:
            self._idf_shell(d)
            write(d, "main/main.c", "void app_main(void){}\n")
            write(d, "sdkconfig", 'CONFIG_IDF_INIT_VERSION="latest"\n')   # 不是 x.y.z：不采信
            R, rc = detect(d)
            self.assertIsNone(R["idf_init_version"])
            self.assertNotIn("--idf-version", R["validator_cmd"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
