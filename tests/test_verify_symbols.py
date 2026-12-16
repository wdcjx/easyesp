#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""verify_symbols.py 的规则级单测（纯标准库 + 临时目录，不需要真的 ESP-IDF 源码树）。

跑法：python tests/test_verify_symbols.py
每条用例自己搭一棵迷你「IDF 树」和几份文档，断言判定、豁免、陈旧豁免、
多余豁免、第二棵树的「已移除」对照，以及 JSON 输出。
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

    def run_vs(self, docs, cfg_text=None, idf=None, components=(), all_symbols=False):
        repo = os.path.join(self.tmp, "repo")
        for name, text in docs.items():
            write(repo, name, text)
        cfg = os.path.join(self.tmp, "cfg.toml")
        write(self.tmp, "cfg.toml", cfg_text if cfg_text is not None else toml())
        args = argparse.Namespace(idf=idf or [self.idf()], components=list(components), config=cfg,
                                  root=repo, json=False, all_symbols=all_symbols)
        return vs.run(args)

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
