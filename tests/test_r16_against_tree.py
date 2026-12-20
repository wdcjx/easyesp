#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R16 表对照真实 ESP-IDF 源码树自检：表里的每个旧名，在目标版本里必须真的没了 / 弃了。

    python tests/test_r16_against_tree.py --idf /opt/esp/idf [--extra-dir <子模块头文件目录>]
                                           [--min-headers 500] [--config scripts/validate_esp_generated.py]

判定口径与 scripts/validate_esp_generated.py 的 R16 一致：
  已删除   标识符在头文件（去掉注释）里 0 命中；#include 的路径在树里没有对应头文件；
           CONFIG_ 名在 Kconfig* 里没有定义
  已弃用   改法里写了某个 CONFIG_ 宏 → 必须有头文件用「#if !该宏」+「#warning … deprecat」整份标弃用；
           否则至少有一处声明带 deprecated 属性（声明尾部到第一个 ; 之内，或声明之前的属性）

退出码：0 全部符合 / 1 有条目与源码不符 / 2 源码树不完整或用法错误。不传 --idf 时跳过（exit 0），
所以本地 ci_check 不需要源码树；真实运行在 .github/workflows/build.yml 的 idf-v6 job（容器里子模块齐全）。
只证明「旧名确实没了 / 确实弃用了」，不证明表里给的改法能编译通过。
"""
import argparse
import bisect
import importlib.util
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
HEADER_SUFFIXES = (".h", ".hh", ".hpp")
SKIP_DIRS = {".git", "build", "managed_components", "node_modules", "__pycache__"}
INCLUDE_PREFIX = "#\\s*include\\s*<\\s*"     # 表里 #include 类 pattern 的字面前缀
WINDOW_AFTER = 600      # 声明尾部最多看这么多字符（属性常另起一行）
WINDOW_BEFORE = 200     # 声明之前最多看这么多字符（属性写在类型名前面）
KCONFIG_DEF_RE = re.compile(r"^[ \t]*(?:menuconfig|config)[ \t]+([A-Za-z0-9_]+)", re.M)
CONFIG_PREFIX = r"\bCONFIG_"
MAX_SHOWN = 4           # 每条失败最多列几个位置


def strip_c_comments(text):
    """去掉 /* */ 与 // 注释，换行数不变（行号不失真）。"""
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    return re.sub(r"//[^\n]*", "", text)


def walk_files(roots, wanted):
    for root in roots:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            for name in filenames:
                if wanted(name):
                    yield os.path.join(dirpath, name)


def read_text(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


class HeaderTree:
    """所有头文件去注释后拼成一段大文本，按偏移反查文件与行号；另存「逻辑包含路径」后缀集合。"""

    def __init__(self, roots):
        self._starts, self._paths, self._chunks = [], [], []
        self.logical = set()
        pos = 0
        for path in walk_files(roots, lambda f: f.endswith(HEADER_SUFFIXES)):
            text = strip_c_comments(read_text(path))
            if not text:
                continue
            try:
                rel = os.path.relpath(path, roots[0])
            except ValueError:            # Windows 跨盘符
                rel = os.path.abspath(path)
            rel = rel.replace(os.sep, "/")
            self._starts.append(pos)
            self._paths.append(rel)
            self._chunks.append(text)
            pos += len(text) + 1
            parts = rel.split("/")
            for i in range(len(parts)):
                self.logical.add("/".join(parts[i:]))
        self.text = "\n".join(self._chunks)

    def __len__(self):
        return len(self._paths)

    def where(self, offset):
        i = bisect.bisect_right(self._starts, offset) - 1
        line = self._chunks[i].count("\n", 0, offset - self._starts[i]) + 1
        return "%s:%d" % (self._paths[i], line)

    def is_deprecated_at(self, match):
        after = self.text[match.end(): match.end() + WINDOW_AFTER]
        cut = after.find(";")
        if "deprecated" in (after if cut < 0 else after[:cut]):
            return True
        before = re.split(r"[;{}]", self.text[max(0, match.start() - WINDOW_BEFORE): match.start()])[-1]
        return "deprecated" in before


def kconfig_symbols(roots):
    """Kconfig* 文件里定义过的符号名（去掉 CONFIG_ 前缀）→ 定义所在文件。"""
    defs = {}
    for path in walk_files(roots, lambda f: f.startswith("Kconfig")):
        text = re.sub(r"#[^\n]*", "", read_text(path))
        for m in KCONFIG_DEF_RE.finditer(text):
            defs.setdefault(m.group(1), path)
    return defs


def expand_alternations(pattern):
    """把只含 (?:a|b) 分支、没有通配符的正则展开成具体名字；含通配符返回 None。"""
    body = re.sub(r"\(\?:[^()]*\)", "\x00", pattern).replace(r"\b", "").replace(r"\.", ".")
    if re.search(r"\\[wWsSdD]|\[[^\]]*\]|[+*?^.$|()]", body):
        return None
    names = [body]
    for group in re.findall(r"\(\?:[^()]*\)", pattern):
        names = [n.replace("\x00", alt, 1) for n in names for alt in group[3:-1].split("|")]
    return names


def include_path_rx(pattern):
    """表里的 #include 类 pattern → 只匹配路径部分的正则；不是 include 类返回 None。"""
    if not pattern.startswith("#"):
        return None
    body = pattern.split(INCLUDE_PREFIX, 1)[1]
    if body.startswith("(") and body.endswith(")"):      # 只去掉表里包路径的那一层括号
        body = body[1:-1]
    return re.compile(body, re.S)


def label(pattern):
    return "`%s`" % pattern


def shown(items):
    items = sorted(items)
    return "、".join(items[:MAX_SHOWN]) + (" 等 %d 处" % len(items) if len(items) > MAX_SHOWN else "")


def check_removed(pattern, tree, syms):
    """返回 (ok, 说明文字)。"""
    path_rx = include_path_rx(pattern)
    if path_rx:
        still = [p for p in tree.logical if path_rx.fullmatch(p)]
        if still:
            return False, "头文件还在：" + shown(still)
        return True, "树里没有这个头文件"
    if pattern.startswith(CONFIG_PREFIX):
        names = expand_alternations(pattern)
        if names is None:
            return False, "CONFIG_ 类 pattern 含通配符，本自检不会展开"
        defined = [n for n in names if n[len("CONFIG_"):] in syms]
        if defined:
            return False, "Kconfig 里仍有定义：" + shown(defined)
        return True, "Kconfig 里没有定义（%s）" % "、".join(names)
    hits = {tree.where(m.start()) for m in re.finditer(pattern, tree.text)}
    if hits:
        return False, "头文件里仍有命中：" + shown(hits)
    return True, "头文件里 0 命中"


def header_level_warning(tree, guard):
    """整份头文件级弃用：`#if !CONFIG_XXX` 的下一行是 `#warning ... deprecat...`。返回位置列表。"""
    rx = re.compile(r"#[ \t]*if[ \t]+!%s\b[^\n]*\n[^\n]*#[ \t]*warning[^\n]*deprecat"
                    % re.escape(guard), re.I)
    return sorted({tree.where(m.start()) for m in rx.finditer(tree.text)})


def check_deprecated(pattern, hint, tree):
    """返回 (ok, 说明文字)。"""
    rx = re.compile(pattern)
    matches = list(rx.finditer(tree.text))
    if not matches:
        return False, "源码树里找不到这个名字（树不完整，或已被删除而非弃用）"
    guard = re.search(r"\bCONFIG_[A-Z0-9_]+\b", hint)
    if guard:
        hits = header_level_warning(tree, guard.group(0))
        if hits:
            return True, "头文件整体 #warning 弃用（%s 可压掉）：%s" % (guard.group(0), shown(hits))
        return False, "改法里写了 %s，但没有头文件用「#if !该宏」+「#warning」标弃用" % guard.group(0)
    marked = [tree.where(m.start()) for m in matches if tree.is_deprecated_at(m)]
    if marked:
        return True, "带 deprecated 属性：" + shown(marked)
    return False, "有声明但没有 deprecated 属性：" + shown(tree.where(m.start()) for m in matches)


def read_version(idf_dir):
    """v5.x：根目录 version.txt；v6.x：tools/cmake/version.cmake 的三行 set(IDF_VERSION_*)。"""
    for line in read_text(os.path.join(idf_dir, "version.txt")).splitlines():
        if line.strip():
            return line.strip()
    nums = re.findall(r"set\(IDF_VERSION_(?:MAJOR|MINOR|PATCH)\s+(\d+)\)",
                      read_text(os.path.join(idf_dir, "tools", "cmake", "version.cmake")))
    return ".".join(nums) if len(nums) == 3 else "版本未知"


def main():
    ap = argparse.ArgumentParser(description="R16 表对照 ESP-IDF 源码树自检")
    ap.add_argument("--idf", help="ESP-IDF 源码树根目录（不传＝跳过）")
    ap.add_argument("--extra-dir", action="append", default=[],
                    help="额外放头文件的目录（子模块单独取回时用），可重复")
    ap.add_argument("--min-headers", type=int, default=500,
                    help="树完整性下限：头文件少于此数按不完整处理（默认 500）")
    ap.add_argument("--validator", default=os.path.join(ROOT, "scripts", "validate_esp_generated.py"),
                    help=argparse.SUPPRESS)
    args = ap.parse_args()
    if not args.idf:
        print("-- R16 源码树自检：未传 --idf，跳过 --")
        return 0
    if not os.path.isdir(args.idf):
        print("错误：--idf 不是目录：%s" % args.idf)
        return 2

    spec = importlib.util.spec_from_file_location("validate_esp_generated", args.validator)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    roots = [os.path.abspath(args.idf)] + [os.path.abspath(d) for d in args.extra_dir]
    tree = HeaderTree(roots)
    print("R16 表对照 ESP-IDF 源码树：%s（%s，头文件 %d 个）"
          % (args.idf, read_version(args.idf), len(tree)))
    if len(tree) < args.min_headers:
        print("错误：头文件只有 %d 个（少于 %d），源码树不完整，结论不可信" % (len(tree), args.min_headers))
        return 2
    syms = kconfig_symbols(roots)
    print("Kconfig* 文件里的符号：%d 个；Kconfig 类条目 %d 条"
          % (len(syms), sum(1 for p, _ in mod.IDF6_REMOVED if p.startswith(CONFIG_PREFIX))))

    failed = 0
    for kind, check, table in (("已删除", lambda p, h: check_removed(p, tree, syms), mod.IDF6_REMOVED),
                               ("已弃用", lambda p, h: check_deprecated(p, h, tree), mod.IDF6_DEPRECATED)):
        for pattern, hint in table:
            ok, detail = check(pattern, hint)
            failed += 0 if ok else 1
            print("[%s] %s  %s：%s" % ("PASS" if ok else "FAIL", kind, label(pattern), detail))
    print("-- 已删除 %d 条 / 已弃用 %d 条：失败 %d --" % (len(mod.IDF6_REMOVED), len(mod.IDF6_DEPRECATED), failed))
    print("结果: %s" % ("PASS" if not failed else "FAIL"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
