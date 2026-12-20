#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""verify_symbols.py 的规则级单测（纯标准库 + 临时目录，不需要真的 ESP-IDF 源码树）。

跑法：python tests/test_verify_symbols.py
每条用例自己搭一棵迷你「IDF 树」和几份文档，断言判定、豁免、陈旧豁免、
多余豁免、第二棵树的「已移除」对照、补核树（--idf-also），以及 JSON 输出。
拿真源码树做端到端核对是另一件事：
  python scripts/fetch_verify_refs.py --run      （CI 的 symbols job 跑的就是它）
"""
import argparse
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)
import verify_symbols as vs  # noqa: E402  scripts/ 不是包，按路径导入

MINI = 3                      # 迷你树只有 3 个头文件；真树的门槛是 1000
REAL_MIN_HEADERS = vs.MIN_HEADERS
vs.MIN_HEADERS = MINI

DRIVER_H = """#include "sdkconfig.h"
int esp_test_init(int port);
int esp_test_deinit(int port);
int ulp_riscv_halt(void);
int ulp_riscv_timer_resume(void);
typedef struct { int ledc_timer; } esp_test_cfg_t;
"""
DRIVER_H_SMALL = "int esp_test_init(int port);\n"
TOML = """
check_pattern = ["^esp_", "^ESP_", "^(ulp|timer|ledc)_"]
bare_header_pattern = ["^esp_", "^sdkconfig"]

[skip_file]
%s
[ignore]
%s
[ignore_prefix]
%s
"""


def write(root, rel, text):
    path = os.path.join(root, rel.replace("/", os.sep))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return path


def make_idf(root, driver=DRIVER_H, rename=True):
    """一棵迷你 IDF 树：3 个头文件 + 2 个 Kconfig + sdkconfig.rename + version.txt。"""
    write(root, "components/driver/include/driver/uart.h", driver)
    write(root, "components/log/include/esp_log.h", "void esp_log_write(int level);\n")
    write(root, "components/esp_netif/include/esp_netif.h", "esp_err_t esp_netif_init(void);\n")
    # 真树里 sdkconfig.h 只以测试宿主目录里的同名文件出现（本体是构建时生成的）
    write(root, "components/esp_system/test_host/sdkconfig.h", "#define SDKCONFIG_HOST_STUB 1\n")
    write(root, "components/esptool_py/Kconfig", "menuconfig ESP_TEST_OPTION\n\tbool\n\tdefault n\n")
    write(root, "components/esptool_py/Kconfig.projbuild", "config ESP_TEST_PROJ\n\tint\n")
    if rename:
        write(root, "sdkconfig.rename", "CONFIG_ESP_TEST_RENAMED\tCONFIG_ESP_TEST_NEW\n")
    write(root, "version.txt", "v5.3.1\n")
    return root


def toml(items=(), ignore=(), prefix=()):
    block = lambda pairs: "".join('"%s" = "%s"\n' % (k, v) for k, v in pairs)
    return TOML % (block(items), block(ignore), block(prefix))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="easyesp_vs_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.n = 0

    def idf(self, driver=DRIVER_H, rename=True):
        self.n += 1
        return make_idf(os.path.join(self.tmp, "idf%d" % self.n), driver, rename)

    def run_vs(self, docs, cfg_text=None, idf=None, components=(), all_symbols=False, idf_also=()):
        repo = os.path.join(self.tmp, "repo")
        for name, text in docs.items():
            write(repo, name, text)
        cfg = os.path.join(self.tmp, "cfg.toml")
        write(self.tmp, "cfg.toml", cfg_text if cfg_text is not None else toml())
        args = argparse.Namespace(idf=idf or [self.idf()], components=list(components), config=cfg,
                                  root=repo, json=False, all_symbols=all_symbols, idf_also=list(idf_also))
        return vs.run(args)

    def idf_v6(self):
        """一棵迷你「6.x」树：基线里的名字之外多一个函数、一个头文件、一个 Kconfig 项。"""
        root = self.idf(driver=DRIVER_H + "int esp_test_new_api(int mode);\n")
        write(root, "components/driver/include/driver/new_v6.h", "int esp_test_v6_only(void);\n")
        write(root, "components/new_comp/Kconfig", "config ESP_TEST_V6_OPTION\n\tbool\n")
        write(root, "version.txt", "v6.1.1\n")
        return root

    @staticmethod
    def hits(rep):
        return [(f["line"], f["kind"], f["token"]) for f in rep["findings"]]


class Judgment(Base):
    def test_known_symbol_passes_and_same_line_dedupes(self):
        rep, code = self.run_vs({"references/a.md": "先 `esp_test_init`，再 `esp_test_init`。\n"})
        self.assertEqual((code, rep["findings"]), (0, []))
        self.assertEqual((rep["stats"]["ok"], rep["stats"]["distinct"]), (1, 1))

    def test_unknown_symbol_fails_with_file_and_line(self):
        rep, code = self.run_vs({"references/a.md": "第一行没问题。\n调用 `esp_test_missing`。\n"})
        self.assertEqual(code, 1)
        self.assertEqual(rep["findings"], [{"file": "references/a.md", "line": 2, "kind": "symbol",
                                            "token": "esp_test_missing", "hint": ""}])
        self.assertEqual(rep["stats"]["unverified"], 1)

    def test_name_not_matching_check_pattern_is_not_judged(self):
        rep, code = self.run_vs({"references/a.md": "`myProjectInit` 和 `Serial.begin` 不核。\n"})
        self.assertEqual((code, rep["findings"], rep["stats"]["ok"]), (0, [], 0))

    def test_config_in_backticks_and_in_prose(self):
        rep, code = self.run_vs({"references/a.md": (
            "把 CONFIG_ESP_TEST_OPTION 设为 y，再打开 `CONFIG_ESP_TEST_PROJ`。\n"
            "散文里的 CONFIG_ESP_TEST_GONE 同样要核。\n")})
        self.assertEqual(code, 1)
        self.assertEqual(rep["stats"]["ok"], 2)
        self.assertEqual(self.hits(rep), [(2, "config", "CONFIG_ESP_TEST_GONE")])

    def test_renamed_config_points_to_new_name(self):
        rep, code = self.run_vs({"references/a.md": "`CONFIG_ESP_TEST_RENAMED` 已改名。\n"})
        self.assertEqual(code, 1)
        self.assertEqual(rep["findings"][0]["hint"], "sdkconfig.rename 里有映射 → CONFIG_ESP_TEST_NEW")

    def test_config_family_wildcards_are_not_names(self):
        rep, code = self.run_vs({"references/a.md": (
            "以 `CONFIG_ESP_TEST_` 开头的项、CONFIG_LOG_* 一类，都不算具体配置项。\n")})
        self.assertEqual((code, rep["findings"], rep["stats"]["ok"]), (0, [], 0))

    def test_header_paths(self):
        rep, code = self.run_vs({"references/a.md": (
            "`driver/uart.h`、`esp_log.h`、`sdkconfig.h` 都在；`driver/nope.h` 不在。"
            "`Preferences.h` 和 `main/app_main.h` 不核。\n")})
        self.assertEqual(code, 1)
        self.assertEqual(rep["stats"]["ok"], 3)
        self.assertEqual(self.hits(rep), [(1, "header", "driver/nope.h")])

    def test_header_full_repo_path_is_checked_by_exact_location(self):
        """写完整仓库路径（components/ 开头）时按精确位置核：目录写错要能查出来，
        不能靠后缀规则蒙混过去。"""
        rep, code = self.run_vs({"references/a.md": (
            "`components/driver/include/driver/uart.h` 在；`components/esp_driver/include/driver/uart.h` 不在。\n")})
        self.assertEqual(code, 1)
        self.assertEqual(rep["stats"]["ok"], 1)
        self.assertEqual(self.hits(rep), [(1, "header", "components/esp_driver/include/driver/uart.h")])

    def test_fence_checks_only_includes_and_configs(self):
        rep, code = self.run_vs({"references/a.md": (
            "```c\n"
            '#include "driver/uart.h"\n'
            '#include "driver/nope.h"\n'
            '#include "Preferences.h"\n'
            "esp_test_missing();\n"
            "#if CONFIG_ESP_TEST_GONE\n"
            "```\n")})
        self.assertEqual(code, 1)
        self.assertEqual(rep["stats"]["ok"], 1)
        # 代码块里只有 #include 和 CONFIG_ 名要核：示例代码调用的函数常是工程自己写的
        self.assertEqual(self.hits(rep), [(3, "header", "driver/nope.h"), (6, "config", "CONFIG_ESP_TEST_GONE")])

    def test_wrong_case_prefix_is_reported(self):
        rep, code = self.run_vs({"references/a.md": "`Esp_Test_Init` 大小写写错了。\n"})
        self.assertEqual(code, 1)
        self.assertEqual(self.hits(rep), [(1, "case", "Esp_Test_Init")])

    def test_shorthand_only_in_a_slash_list(self):
        rep, code = self.run_vs({"references/a.md": (
            "`ulp_riscv_halt/reset/timer_resume`\n"
            "单独写的 `timer_resume` 不算简写。\n")})
        self.assertEqual(code, 1)
        self.assertEqual((rep["stats"]["ok"], rep["stats"]["shorthand"]), (1, 1))
        self.assertEqual(rep["shorthand"][0]["token"], "timer_resume")
        self.assertEqual(self.hits(rep), [(2, "symbol", "timer_resume")])

    def test_skill_md_is_in_scope(self):
        rep, code = self.run_vs({"SKILL.md": "见 `esp_test_nope`。\n"})
        self.assertEqual(code, 1)
        self.assertEqual(rep["findings"][0]["file"], "SKILL.md")
        self.assertIn("SKILL.md", rep["scope"]["files"])


class Exemptions(Base):
    def test_exempt_name_passes_and_is_counted(self):
        rep, code = self.run_vs({"references/a.md": "`esp_test_missing`\n"},
                                toml(ignore=[("esp_test_missing", "工程自有")]))
        self.assertEqual((code, rep["findings"]), (0, []))
        self.assertEqual(rep["ignored"], {"工程自有": 1})
        self.assertEqual(rep["stats"]["ignored"], 1)

    def test_exemption_for_absent_name_is_stale_and_fails(self):
        rep, code = self.run_vs({"references/a.md": "`esp_test_init`\n"},
                                toml(ignore=[("esp_test_absent", "文档里早就没有了")]))
        self.assertEqual(code, 1)
        self.assertEqual(rep["stale"], ["esp_test_absent"])
        self.assertEqual(rep["findings"], [])          # 失败只因为陈旧豁免

    def test_ignore_prefix(self):
        rep, code = self.run_vs({"references/a.md": "`esp_ext_one` 和 `esp_ext_two`\n"},
                                toml(prefix=[("esp_ext_", "工程自有")]))
        self.assertEqual((code, rep["findings"]), (0, []))
        self.assertEqual(rep["ignored"], {"工程自有": 2})
        rep, code = self.run_vs({"references/a.md": "`esp_test_init`\n"},
                                toml(prefix=[("esp_ext_", "工程自有")]))
        self.assertEqual((code, rep["stale"]), (1, ["esp_ext_"]))

    def test_empty_reason_is_rejected(self):
        rep, code = self.run_vs({"references/a.md": "`esp_test_missing`\n"},
                                toml(ignore=[("esp_test_missing", "")]))
        self.assertEqual(code, 2)
        self.assertTrue(any("没写理由" in e for e in rep["errors"]), rep["errors"])

    def test_redundant_exemption_is_reported_but_not_fatal(self):
        rep, code = self.run_vs({"references/a.md": "`esp_test_init`\n"},
                                toml(ignore=[("esp_test_init", "以前核不上，现在树里有了")]))
        self.assertEqual(code, 0)
        self.assertEqual(rep["redundant"], [{"file": "references/a.md", "line": 1, "kind": "symbol",
                                             "token": "esp_test_init", "reason": "以前核不上，现在树里有了"}])
        self.assertEqual((rep["stats"]["ok"], rep["stats"]["redundant"]), (0, 1))

    def test_components_tree(self):
        comp = os.path.join(self.tmp, "managed")
        write(comp, "esp_extra/include/esp_extra.h", "int esp_extra_api(void);\n")
        write(comp, "esp_extra/Kconfig", "config ESP_EXTRA_OPT\n\tbool\n")
        docs = {"references/a.md": "`esp_extra_api` 和 `CONFIG_ESP_EXTRA_OPT`\n"}
        rep, code = self.run_vs(docs, components=[comp])
        self.assertEqual((code, rep["findings"], rep["stats"]["ok"]), (0, [], 2))
        rep, code = self.run_vs(docs)                        # 不给 --components 就核不上
        self.assertEqual((code, rep["stats"]["unverified"]), (1, 2))
        # 只在 --components 树里能核上的名字，豁免它不算多余：本地不带组件树跑还得靠这条豁免
        rep, code = self.run_vs(docs, toml(ignore=[("esp_extra_api", "组件里的")]), components=[comp])
        self.assertEqual((code, rep["redundant"], rep["ignored"]), (0, [], {"组件里的": 1}))


class ComponentAndRootKconfig(Base):
    """组件目录名（REQUIRES 里写的）和仓库根目录 Kconfig 里的名字同样要核得到。"""

    def test_component_dir_in_baseline_passes(self):
        # esp_netif 在迷你树里是一个目录（components/esp_netif），不是任何头文件里的符号
        rep, code = self.run_vs({"references/a.md": "依赖写 `esp_netif`，不存在的写 `esp_driver_missing`。\n"})
        self.assertEqual(code, 1)
        self.assertEqual(self.hits(rep), [(1, "symbol", "esp_driver_missing")])
        self.assertGreaterEqual(rep["baseline"]["components"], 4)

    def test_component_dir_only_in_also_tree(self):
        root = self.idf_v6()
        write(root, "components/esp_driver_new/Kconfig", "config ESP_DRIVER_NEW\n\tbool\n")
        rep, code = self.run_vs({"references/a.md": "6.x 的新驱动在组件 `esp_driver_new` 里。\n"}, idf_also=[root])
        self.assertEqual((code, rep["findings"]), (0, []))
        self.assertEqual([(g["token"], g["kind"]) for g in rep["also"][0]["tokens"]], [("esp_driver_new", "symbol")])

    def test_component_dir_from_managed_tree(self):
        comp = os.path.join(self.tmp, "managed")
        write(comp, "esp_lcd_foo/include/esp_lcd_foo.h", "int esp_lcd_foo_init(void);\n")
        rep, code = self.run_vs({"references/a.md": "`esp_lcd_foo` 与 `esp_lcd_foo_init`。\n"}, components=[comp])
        self.assertEqual((code, rep["findings"]), (0, []))

    def test_root_kconfig_names(self):
        doc = {"references/a.md": "守卫宏 `CONFIG_IDF_TARGET_ESP32`；孤儿段 `CONFIG_COMPILER_ORPHAN_SECTIONS`。\n"}
        rep, code = self.run_vs(doc)                     # 迷你树默认没有根目录 Kconfig
        self.assertEqual((code, len(rep["findings"])), (1, 2))
        base = self.idf()
        write(base, "Kconfig", "mainmenu \"x\"\n    choice IDF_TARGET\n        config IDF_TARGET_ESP32\n"
                              "            bool \"ESP32\"\n    endchoice\n")
        rep, code = self.run_vs(doc, idf=[base])
        self.assertEqual(self.hits(rep), [(1, "config", "CONFIG_COMPILER_ORPHAN_SECTIONS")])
        root = self.idf_v6()
        write(root, "Kconfig", "    choice COMPILER_ORPHAN_SECTIONS\n        config COMPILER_ORPHAN_SECTIONS_ERROR\n"
                              "            bool\n    endchoice\n")
        rep, code = self.run_vs(doc, idf=[base], idf_also=[root])
        self.assertEqual((code, rep["findings"]), (0, []))
        self.assertEqual([g["token"] for g in rep["also"][0]["tokens"]], ["CONFIG_COMPILER_ORPHAN_SECTIONS"])


class AlsoTree(Base):
    """--idf-also：基线里核不上、补核树里能核上的名字算通过（6.x 迁移对照文档同时引用两版的名字）。"""
    DOC = {"references/a.md": "`esp_test_init` 是基线里的。`esp_test_new_api`、`CONFIG_ESP_TEST_V6_OPTION`"
                              " 和 `driver/new_v6.h` 是 6.x 才有的。\n"}

    def test_names_only_in_also_tree_pass_and_are_listed(self):
        rep, code = self.run_vs(self.DOC, idf_also=[self.idf_v6()])
        self.assertEqual((code, rep["findings"], rep["errors"]), (0, [], []))
        self.assertEqual((rep["stats"]["ok"], rep["stats"]["distinct"]), (1, 1), "基线里的名字仍算在「通过」里")
        self.assertEqual((rep["stats"]["also_ok"], rep["stats"]["also_distinct"]), (3, 3))
        self.assertEqual([(t["version"], t["count"]) for t in rep["also"]], [("v6.1.1", 3)])
        self.assertEqual([(g["token"], g["kind"], g["line"]) for g in rep["also"][0]["tokens"]],
                         [("CONFIG_ESP_TEST_V6_OPTION", "config", 1), ("driver/new_v6.h", "header", 1),
                          ("esp_test_new_api", "symbol", 1)])
        self.assertEqual(rep["removed"], [], "补核树不参与「已移除」对照")

    def test_without_also_tree_they_are_unverified(self):
        rep, code = self.run_vs(self.DOC)
        self.assertEqual((code, rep["stats"]["unverified"]), (1, 3))

    def test_name_in_neither_tree_still_fails(self):
        rep, code = self.run_vs({"references/a.md": "`esp_test_never`\n"}, idf_also=[self.idf_v6()])
        self.assertEqual(code, 1)
        self.assertEqual(self.hits(rep), [(1, "symbol", "esp_test_never")])

    def test_same_name_counted_twice_is_listed_once(self):
        rep, code = self.run_vs({"references/a.md": "`esp_test_new_api`，再来一次 `esp_test_new_api`。下一行\n"
                                                    "`esp_test_new_api`\n"}, idf_also=[self.idf_v6()])
        # 同一行里出现两次只算一处（与基线的「通过」一样按行去重）
        self.assertEqual((code, rep["stats"]["also_ok"], rep["stats"]["also_distinct"]), (0, 2, 1))
        self.assertEqual(rep["also"][0]["tokens"], [{"token": "esp_test_new_api", "kind": "symbol",
                                                     "file": "references/a.md", "line": 1, "count": 2}])

    def test_exemption_checks_look_at_baseline_only(self):
        # 只在补核树里能核上的名字，豁免它不多余：不带补核树跑的时候还得靠这条豁免
        rep, code = self.run_vs({"references/a.md": "`esp_test_new_api`\n"},
                                toml(ignore=[("esp_test_new_api", "6.x 才有")]), idf_also=[self.idf_v6()])
        self.assertEqual((code, rep["redundant"], rep["ignored"]), (0, [], {"6.x 才有": 1}))
        # sdkconfig.rename 的提示不被补核树盖掉：基线说这个名字已改名，就是已改名
        root = self.idf_v6()
        write(root, "sdkconfig.rename", "")
        write(root, "components/new_comp/Kconfig", "config ESP_TEST_RENAMED\n\tbool\n")
        rep, code = self.run_vs({"references/a.md": "`CONFIG_ESP_TEST_RENAMED`\n"}, idf_also=[root])
        self.assertEqual(code, 1)
        self.assertEqual(rep["findings"][0]["hint"], "sdkconfig.rename 里有映射 → CONFIG_ESP_TEST_NEW")

    def test_broken_also_tree_is_an_environment_error(self):
        rep, code = self.run_vs(self.DOC, idf_also=[self.tmp])
        self.assertEqual(code, 2)
        self.assertTrue(any("没有 components/" in e for e in rep["errors"]), rep["errors"])
        few = os.path.join(self.tmp, "few")
        write(few, "components/x/x.h", "int a;\n")
        write(few, "version.txt", "v6.1.1\n")
        rep, code = self.run_vs(self.DOC, idf_also=[few])
        self.assertEqual(code, 2)
        self.assertTrue(any("树没取全" in e for e in rep["errors"]), rep["errors"])

    def test_broken_extra_idf_tree_fails_instead_of_passing_silently(self):
        rep, code = self.run_vs({"references/a.md": "`esp_test_init`\n"}, idf=[self.idf(), self.tmp])
        self.assertEqual(code, 2)

    def test_also_tree_cli(self):
        repo = os.path.join(self.tmp, "repo")
        write(repo, "references/a.md", "`esp_test_new_api`\n")
        cfg = write(self.tmp, "cli.toml", toml())
        argv = ["--idf", self.idf(), "--idf-also", self.idf_v6(), "--root", repo, "--config", cfg]
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(vs.main(argv + ["--json"]), 0)
        rep = json.loads(out.getvalue())
        self.assertIn("also", rep)
        self.assertEqual([(t["version"], [g["token"] for g in t["tokens"]]) for t in rep["also"]],
                         [("v6.1.1", ["esp_test_new_api"])])
        self.assertEqual((rep["stats"]["also_ok"], rep["stats"]["ok"]), (1, 0))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(vs.main(argv), 0)
        self.assertIn("补核 v6.1.1", out.getvalue())
        self.assertIn("  esp_test_new_api  函数/符号  references/a.md:1\n", out.getvalue())
        self.assertIn("/ 简写 0 / 补核 1 / 豁免 0", out.getvalue())


class Trees(Base):
    def test_removed_in_second_tree(self):
        doc = {"references/a.md": "`esp_test_init` 和 `esp_test_deinit`\n"}
        rep, code = self.run_vs(doc, idf=[self.idf(), self.idf(DRIVER_H_SMALL, rename=False)])
        self.assertEqual(code, 0)
        self.assertEqual([t["version"] for t in rep["removed"]], ["v5.3.1"])
        self.assertEqual([(g["token"], g["file"], g["line"]) for g in rep["removed"][0]["tokens"]],
                         [("esp_test_deinit", "references/a.md", 1)])

    def test_dir_without_components_is_not_an_idf_tree(self):
        rep, code = self.run_vs({"references/a.md": "`esp_test_init`\n"}, idf=[self.tmp])
        self.assertEqual(code, 2)
        self.assertTrue(any("没有 components/" in e for e in rep["errors"]), rep["errors"])

    def test_tree_with_too_few_headers_is_rejected(self):
        vs.MIN_HEADERS = REAL_MIN_HEADERS
        self.addCleanup(setattr, vs, "MIN_HEADERS", MINI)
        rep, code = self.run_vs({"references/a.md": "`esp_test_init`\n"})
        self.assertEqual(code, 2)
        self.assertTrue(any("树没取全" in e for e in rep["errors"]), rep["errors"])

    def test_bad_config_tables(self):
        bad = [
            ("check_pattern = []\n", "check_pattern 为空"),
            ('check_pattern = "^esp_"\n', "必须是字符串数组"),
            ('check_pattern = ["("]\n', "不是合法正则"),
            ('check_pattern = ["^esp_"]\nignore = [1, 2]\n', "必须是 { 名字 = 理由 } 表"),
            ("check_pattern = [\n", "豁免表读不了"),
        ]
        for text, want in bad:
            with self.subTest(text=text):
                rep, code = self.run_vs({"references/a.md": "`esp_test_init`\n"}, text)
                self.assertEqual(code, 2)
                self.assertTrue(any(want in e for e in rep["errors"]), (want, rep["errors"]))

    def test_skip_file(self):
        docs = {"references/a.md": "`esp_test_init`\n", "references/b.md": "`esp_test_nope`\n"}
        rep, code = self.run_vs(docs, toml(items=[("b.md", "生成物")]))
        self.assertEqual((code, rep["findings"]), (0, []))
        self.assertEqual(rep["scope"]["skipped"], {"references/b.md": "生成物"})
        self.assertEqual(rep["scope"]["files"], ["references/a.md"])
        rep, code = self.run_vs(docs, toml(items=[("b.md", "生成物"), ("c.md", "早已删除")]))
        self.assertEqual(code, 1)
        self.assertEqual(rep["stale"], ["c.md（整份跳过条目）"])


class Cli(Base):
    def argv(self, tree, extra=()):
        repo = os.path.join(self.tmp, "repo")
        write(repo, "references/a.md", "`esp_test_init`\n")
        cfg = write(self.tmp, "cli.toml", toml())
        return ["--idf", tree, "--root", repo, "--config", cfg] + list(extra)

    def test_json_output(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = vs.main(self.argv(self.idf(), ["--json"]))
        rep = json.loads(out.getvalue())
        self.assertEqual(code, 0)
        self.assertEqual(rep["stats"]["ok"], 1)
        for key in ("baseline", "scope", "findings", "shorthand", "ignored", "stale", "redundant",
                    "removed", "stats"):
            self.assertIn(key, rep)
        self.assertEqual((rep["baseline"]["version"], rep["baseline"]["headers"]), ("v5.3.1", 4))

    def test_text_report(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = vs.main(self.argv(self.idf()))
        self.assertEqual(code, 0)
        self.assertIn("结果: 通过 1（1 个不同名字）/ 未验证 0", out.getvalue())

    def test_missing_idf_is_a_usage_error(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as cm:
            vs.main(["--json"])
        self.assertEqual(cm.exception.code, 2)


class ShippedConfig(unittest.TestCase):
    PATH = os.path.join(SCRIPTS, "verify_symbols.toml")

    def setUp(self):
        self.cfg, self.problems = vs.load_config(self.PATH)

    def test_loads_clean(self):
        self.assertEqual(self.problems, [])
        self.assertTrue(self.cfg["patterns"])
        self.assertTrue(self.cfg["bare"])

    def test_every_exemption_can_actually_apply(self):
        """豁免的名字必须真的会进核对，否则这条豁免永远用不上：
        要么匹配 check_pattern，要么是会核的头文件 / CONFIG_ 名。"""
        def reaches_check(tok):
            if tok.startswith("CONFIG_"):
                return True
            if vs.HEADER_RE.match(tok):
                return "/" in tok or any(p.match(tok) for p in self.cfg["bare"])
            return vs.shaped(tok, self.cfg["patterns"])

        for table in ("ignore", "ignore_prefix"):
            dead = sorted(k for k in self.cfg[table] if not reaches_check(k))
            self.assertEqual(dead, [], "%s 里有永远用不上的豁免: %s" % (table, dead))

    def test_bare_header_names_are_not_exempted_as_symbols(self):
        """不带目录、又不在 bare_header_pattern 里的头文件（Preferences.h 这类）本来就不核，
        把它写进豁免表没有意义。"""
        skip = [k for k in self.cfg["ignore"]
                if vs.HEADER_RE.match(k) and "/" not in k
                and not any(p.match(k) for p in self.cfg["bare"])]
        self.assertEqual(skip, [])


if __name__ == "__main__":
    unittest.main(verbosity=1)
