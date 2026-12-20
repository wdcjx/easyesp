#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""规则级单测：每条规则一个最小片段，validator --format json 断言命中规则 ID。
- 出现 R0 = 消息措辞与 RULE_TABLE 失配（消息不许随手改，改了必须同步 RULE_TABLE）
- 未命中该规则 / result 与预期不符 = 该规则检测路径回归（esp_event 静默失效教训）
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
VAL = os.path.join(ROOT, "scripts", "validate_esp_generated.py")

CASES = {  # 规则 ID -> (片段, 期望 result, [期望命中规则]（缺省=[键]）)
    "R1":  (["rule_snippets/r1_isr_no_iram.c"],        "FAIL"),
    "R2":  (["rule_snippets/r2_nonvolatile.c"],        "FAIL"),
    "R3":  (["rule_snippets/r3_isr_no_fromisr.c"],     "FAIL"),
    "R4":  (["rule_snippets/r4_isr_task_api.c"],       "FAIL"),
    "R5":  (["rule_snippets/r5_isr_printf.c"],         "FAIL"),
    "R6":  (["rule_snippets/r6_yield_noarg.c"],        "FAIL"),
    "R7":  (["rule_snippets/r7_wait_no_timeout.c"],    "PASS"),
    "R8":  (["rule_snippets/r8_task_malloc.c"],        "PASS"),
    "R9":  (["rule_snippets/r9_stack_bytes.c"],        "FAIL"),
    "R10": (["rule_snippets/r10_nvs_order.c"],         "FAIL"),
    "R11": (["rule_snippets/r11_arduino_loop_block.ino"], "FAIL"),
    "R12": (["rule_snippets/r12_legacy_driver.c"],     "PASS"),
    "R13": (["rule_snippets/r13_rs485_de.c"],          "FAIL"),
    "R14": (["rule_snippets/r14_esp_event_block.c"],   "FAIL"),
    "R15": (["rule_snippets/r15_espnow_cb_malloc.c"],  "FAIL"),
    "M1":  (["rule_snippets/m1_bad_target.c"],         "FAIL"),
    "M2":  (["rule_snippets/m2_gpio_missing.c"],       "FAIL"),
    "M3":  (["rule_snippets/m3_dup_pin.c"],            "FAIL"),
    "M4":  (["rule_snippets/m4_undeclared_gpio.c"],    "PASS"),
    "M5":  (["project_conflict/a.c", "project_conflict/b.c"], "FAIL"),
    "M6":  (["target_conflict/a.c", "target_conflict/b.c"],   "FAIL"),
    # ---- 外部审计（2026-12-09）缺陷回归：V1-V7 ----
    "V1":  (["cross_file/globals.c", "cross_file/isr.c"],     "FAIL", ["R2"]),    # 跨文件非 volatile+ISR
    "V2":  (["rule_snippets/v2_quote_swallow.c"],             "FAIL", ["R3","R5"]),  # char '"' 假字符串吞噬
    "V3":  (["rule_snippets/v3_macro_block.c"],               "FAIL", ["R5"]),    # 宏封装 printf 进 ISR
    "V7":  (["rule_snippets/v7_const_method.cpp"],            "FAIL", ["R14"]),   # 方法尾部 const
    "M2B": (["rule_snippets/m2b_bitmask.c"],                  "FAIL", ["M2"]),    # 1ULL<<40 位掩码
    "R9B": (["rule_snippets/r9b_stack_macro.c"],              "FAIL", ["R9"]),    # 栈深宏 #define 100
    "M4B": (["rule_snippets/v5_macro_pin.c"],                 "PASS", ["M4"]),    # 引脚宏/analogRead 未声明
    # ---- R16（ESP-IDF 6.x 口径）：第 4 个元素 = 追加的命令行参数 ----
    "R16": (["rule_snippets/r16_idf6_removed.c"], "FAIL", ["R16"], ["--idf-version", "6.1"]),
}


def main():
    fails = []
    for rid, case in CASES.items():
        files, expect = case[0], case[1]
        want_rules = case[2] if len(case) > 2 else [rid]
        paths = [os.path.join(HERE, f) for f in files]
        extra = case[3] if len(case) > 3 else []
        r = subprocess.run([sys.executable, VAL, "--format", "json"] + extra + paths,
                           capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        errs = []
        try:
            d = json.loads(r.stdout)
        except json.JSONDecodeError:
            errs.append("输出不是 JSON: " + r.stdout[:100])
            d = None
        if d:
            rules = {f["rule"] for f in d["findings"]}
            if "R0" in rules:
                errs.append("出现 R0（消息措辞与 RULE_TABLE 失配）")
            miss = [w for w in want_rules if w not in rules]
            if miss:
                errs.append(f"未命中 {miss}（实际 {sorted(rules)}）")
            if d["result"] != expect:
                errs.append(f"result={d['result']} 期望 {expect}")
        status = "PASS" if not errs else "FAIL"
        print(f"[{status}] 规则 {rid}")
        for e in errs:
            print(f"        {e}")
            fails.append(rid)

    # ---- 特殊契约回归（V4/V6）：不走 CASES 表 ----
    # V4：.h 头文件直接传入必须被检查（docstring 宣称 .c/.ino/.cpp/.h）
    r = subprocess.run([sys.executable, VAL, "--format", "json",
                        os.path.join(HERE, "rule_snippets", "v4_header_isr.h")],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    errs = []
    try:
        d = json.loads(r.stdout)
        if d.get("files_checked") != 1:
            errs.append(f"files_checked={d.get('files_checked')} 期望 1")
        if "R5" not in {f["rule"] for f in d.get("findings", [])}:
            errs.append("头文件内的 ISR 打印未被报出")
    except json.JSONDecodeError:
        errs.append("输出不是 JSON: " + r.stdout[:100])
    status = "PASS" if not errs else "FAIL"
    print(f"[{status}] 契约 V4 (.h 检查)")
    for e in errs:
        print(f"        {e}")
        fails.append("V4")

    # V6：json 模式下无可检查文件必须仍输出 JSON（机器契约不能碎成纯文本）
    r = subprocess.run([sys.executable, VAL, "--format", "json",
                        os.path.join(HERE, "nope.c")],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    errs = []
    try:
        d = json.loads(r.stdout)
        if d.get("result") != "NOFILES":
            errs.append(f"result={d.get('result')} 期望 NOFILES")
    except json.JSONDecodeError:
        errs.append("无文件时输出不是 JSON: " + r.stdout[:100])
    status = "PASS" if not errs else "FAIL"
    print(f"[{status}] 契约 V6 (NOFILES JSON)")
    for e in errs:
        print(f"        {e}")
        fails.append("V6")

    # ---- 契约 V8：R16 版本开关 ----
    # a) 默认（5.3 口径）不得报 R16；b) v6.1.1 下仍有效的名字在 --idf-version 6 下不得误报；
    # c) 非法版本串是用法错误（退出码 2），不能静默当作 5.3 放行。
    old = os.path.join(HERE, "rule_snippets", "r16_idf6_removed.c")
    good = os.path.join(HERE, "rule_snippets", "r16_ok_idf6.c")
    errs = []
    r = subprocess.run([sys.executable, VAL, "--format", "json", old],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        d = json.loads(r.stdout)
        if "R16" in {f["rule"] for f in d["findings"]}:
            errs.append("默认 5.3 口径不该报 R16")
        if d.get("idf_version") != "5.3":
            errs.append(f"json 的 idf_version={d.get('idf_version')!r}，期望 '5.3'")
    except json.JSONDecodeError:
        errs.append("输出不是 JSON: " + r.stdout[:100])
    for ver in ("6", "v6.1.1"):
        r = subprocess.run([sys.executable, VAL, "--format", "json", "--idf-version", ver, good],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        try:
            d = json.loads(r.stdout)
            bad = [f["message"] for f in d["findings"] if f["rule"] == "R16"]
            if bad:
                errs.append(f"--idf-version {ver} 误报 R16：{bad[0][:80]}")
            if d.get("idf_version") != ver:
                errs.append(f"idf_version 回显 {d.get('idf_version')!r}，期望 {ver!r}")
        except json.JSONDecodeError:
            errs.append(f"--idf-version {ver} 输出不是 JSON: " + r.stdout[:100])
    r = subprocess.run([sys.executable, VAL, "--idf-version", "latest", old],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 2:
        errs.append(f"非法 --idf-version 的退出码是 {r.returncode}，期望 2（用法错误）")
    status = "PASS" if not errs else "FAIL"
    print(f"[{status}] 契约 V8 (R16 版本开关)")
    for e in errs:
        print(f"        {e}")
        fails.append("V8")

    print(f"-- 规则单测: {len(CASES)} 条 + 契约 3 条, 失败 {len(set(fails))} --")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
