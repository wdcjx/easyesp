#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文档符号核对：references/*.md 与 SKILL.md 引用的 API 名、Kconfig 名、头文件路径，
逐个对照一份 ESP-IDF 源码树（CI 基线 v5.3.1，与 build.yml 的编译镜像同版本）。

为什么要有它：文档里函数名 / 配置名写错一个字母，读者照抄就是编译错误，或者
sdkconfig.defaults 里那一行静默不生效；五万行文档靠人眼核对不现实。
思路参考 dsh-plugin-esp-dev-skill 的 verify_against_idf.py（本实现独立编写，未复制其代码）。

用法（需要 Python 3.11+）：
  python scripts/verify_symbols.py --idf <esp-idf 路径>
  python scripts/verify_symbols.py --idf <5.3.1 树> --idf-also <6.1.1 树>   # 补核树，见下
  python scripts/verify_symbols.py --idf <5.3.1 树> --idf <6.1 树>     # 追加树只报「已移除」，不影响判定
  python scripts/verify_symbols.py --idf <esp-idf> --components <托管组件仓库根目录>   # --components 可重复
  可选：--json（机器可读）/ --all-symbols（审计：连不匹配 check_pattern 的标识符也核对并列出）

参考源码树用 scripts/fetch_verify_refs.py 准备：按钉死的提交号取，结果可复现；
默认落在系统临时目录的 easyesp-refs/ 下。
  python scripts/fetch_verify_refs.py --run     # 取 ESP-IDF v5.3.1、v6.1.1 + 托管组件仓库，取完直接核对并复核 R16 表
  python scripts/fetch_verify_refs.py           # 只取不核；核对命令会打印出来
只需 ESP-IDF 时自己稀疏检出也行（头文件 + Kconfig 共约 77 MB；全量检出也行，只多花几秒）：
  git clone --depth 1 --filter=blob:none --sparse --branch v5.3.1 \\
      https://github.com/espressif/esp-idf.git esp-idf-headers
  git -C esp-idf-headers sparse-checkout set --no-cone \\
      '/components/**/*.h' '/components/**/Kconfig*' '/Kconfig' '/sdkconfig.rename'

补核树（--idf-also，可重复）：基线里核不上、在补核树里能核上的名字算通过，逐个列在「补核」清单里。
为什么要有：6.x 迁移对照文档（idf-migration-v6.md）和坑清单的 6.x 条目同时引用两版的名字，
新名字在 v5.3.1 的树里本来就不存在，只认一棵树就只能逐条豁免，等于没核。
补核树只管这一件事：豁免是否多余、是否陈旧，「已移除」对照，都仍只看 --idf 的树；
基线 sdkconfig.rename 里写着「已改名」的旧名字，补核树里有也不算通过。

核对什么（作用域与豁免写在 scripts/verify_symbols.toml）：
  - 代码围栏外的反引号片段：Kconfig 名、头文件路径、匹配 check_pattern 的标识符
    （components/ 开头的完整头文件路径按精确位置核：目录写错要能查出来）
  - 代码围栏内：只核 Kconfig 名与 #include 的头文件（sdkconfig / include 片段照抄即生效）
  - 散文里不加反引号的 Kconfig 名也核
  - 仓库根目录 Kconfig 里的名字也核：芯片选择（IDF_TARGET_ESP32）和编译器选项（COMPILER_*）
    定义在根目录的 Kconfig 里，不在 components/ 下
  - 组件目录名也算核到（REQUIRES / idf_component_register 里写的组件名，如 esp_driver_gpio）：
    IDF 树取 components/ 的一级目录，托管组件仓库取 <组件名>/include/… 的第一段
  - 反引号里长得像文件名或路径的片段不当符号核：xxx.c / xxx.py、带目录的文件路径、
    main/ 开头的头文件路径（那是应用工程自己的代码）
  - 豁免三级且都必须写理由：整份跳过 skip_file / 精确名 ignore / 命名空间 ignore_prefix
  - 豁免条目在文档里已不再出现 = 陈旧，同样判失败，防豁免表越积越大

判定：有未验证名或陈旧豁免 → exit 1；环境问题（树不完整、豁免表语法错）→ exit 2；全通过 → exit 0。
exit 0 只表示「这个名字在参考树里存在」，不保证语义、参数顺序、版本适用性正确。
托管组件（NimBLE、esp-mqtt、esp32-camera 等）必须随取回脚本一起取到、用 --components 传进来才核得到；
没取回的仓库只能豁免，理由逐条写在豁免表里。
"""
import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time

try:
    import tomllib
except ImportError:  # Python < 3.11
    sys.stderr.write("verify_symbols.py 需要 Python 3.11+（tomllib）\n")
    sys.exit(2)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_CONFIG = os.path.join(HERE, "verify_symbols.toml")
MIN_HEADERS = 1000        # 少于这个数说明树没取全（忘了 sparse 规则或指错了目录）

# 前面不能紧贴字母数字：否则 0xEC00 会切出一个 xEC00 当符号去核
IDENT_B = re.compile(rb"(?<![A-Za-z0-9_])[A-Za-z_][A-Za-z0-9_]*")
IDENT = re.compile(r"(?<![A-Za-z0-9_])[A-Za-z_][A-Za-z0-9_]*")
# 结尾必须是字母数字：CONFIG_EXAMPLE_* 这类通配写法只取到 CONFIG_EXAMPLE（随后按通配跳过），
# 单独的 CONFIG_ 不匹配。中间的下划线必须留在字符类里，否则 CONFIG_LWIP_IPV4_NAPT 会被截成 CONFIG_LWIP。
CONFIG_RE = re.compile(r"\bCONFIG_[A-Z0-9_]*[A-Z0-9]")
KCONFIG_NAME_B = re.compile(rb"^[ \t]*(?:menuconfig|config|choice)[ \t]+([A-Z][A-Z0-9_]+)[ \t\r]*$", re.M)
RENAME_B = re.compile(rb"^[ \t]*(CONFIG_[A-Z0-9_]+)[ \t]+(CONFIG_[A-Z0-9_]+)[ \t\r]*(?:#.*)?$", re.M)
# [ \t\r]*$：Windows 上 autocrlf 检出的是 CRLF 行尾，不能只放行 \n 前的空白
SPAN_RE = re.compile(r"(`+)(.+?)\1")
FENCE_RE = re.compile(r"[ \t]*(```|~~~)")
INCLUDE_RE = re.compile(r'^[ \t]*#[ \t]*include[ \t]*[<"]([^>"]+)[>"]')
PIECE_RE = re.compile(r"[A-Za-z0-9_./-]+")
HEADER_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_./-]*\.(?:h|hpp|hh)$")
HEADERLIKE_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_./-]*\.(?:h|hpp|hh)(?![A-Za-z0-9_])")
FILEPATH_RE = re.compile(r"[A-Za-z0-9_./-]*/[A-Za-z0-9_./-]*[A-Za-z0-9_]\.[A-Za-z][A-Za-z0-9]*")
EXT_RE = re.compile(
    r"\.(?:[cosS]|cpp|cc|hpp|hh|py|bin|elf|csv|json|txt|sh|toml|ya?ml|mk|projbuild|in|ld|xml|log|hex|map"
    r"|pem|crt|der|key|img|dfu|inc|ui)(?![A-Za-z0-9_])")
# 并列写法里两个名字之间的连接符：就是 "/"，前面允许挂一对括号参数（xxx(a,b)/yyy）
SEP_RE = re.compile(r"(?:\([^()]*\))?/")
HDR_EXT = (".h", ".hpp", ".hh")
KIND_CN = {"symbol": "函数/符号", "config": "Kconfig", "header": "头文件",
           "case": "大小写可疑"}


# ---------- 索引 ----------
def read_bytes(path):
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return None
    if b"\x00" in data[:2048]:      # 二进制 .h（预编译库附带的个别头）不索引
        return None
    return data


def build_index(roots):
    """roots: [(根目录, 是否读 sdkconfig.rename)] → 符号集 / Kconfig 名集 / 头文件相对路径集 / 组件目录名集。"""
    t0 = time.perf_counter()
    syms, cfgs, hdrs, rename = set(), set(), set(), {}
    dirs = set()      # 组件目录名：REQUIRES / idf_component_register 里写的组件名同样要核
    comp = set()      # --components 那些树贡献的名字；「豁免是否多余」只看 IDF 树，不看它们
    nfiles = 0
    for root, is_idf in roots:
        base = root.rstrip("/\\")
        if is_idf:
            # IDF 树：components/ 的一级目录就是组件名
            dirs.update(d.encode() for d in os.listdir(base) if os.path.isdir(os.path.join(base, d)))
        for dp, _dns, fns in os.walk(root):
            for fn in fns:
                p = os.path.join(dp, fn)
                if fn.endswith(HDR_EXT):
                    data = read_bytes(p)
                    if data is None:
                        continue
                    nfiles += 1
                    rel = os.path.relpath(p, base).replace(os.sep, "/")
                    hdrs.add(rel)
                    found = IDENT_B.findall(data)
                    syms.update(found)
                    if not is_idf:
                        comp.add(rel)
                        comp.update(found)
                        parts = rel.split("/")
                        if len(parts) > 2 and parts[1] == "include":    # <组件名>/include/…/x.h
                            dirs.add(parts[0].encode())     # 与符号一样存字节
                            comp.add(parts[0].encode())
                elif fn.startswith("Kconfig") and os.path.isfile(p):
                    data = read_bytes(p)
                    if data is None:
                        continue
                    nfiles += 1
                    found = {m.group(1) for m in KCONFIG_NAME_B.finditer(data)}
                    cfgs.update(found)
                    if not is_idf:
                        comp.update(found)
        if is_idf:
            # 芯片选择（IDF_TARGET_ESP32）和编译器选项（COMPILER_*）定义在仓库根目录的 Kconfig 里，
            # 不在 components/ 下；没取到这一个文件时只是这些名字核不上，不算树不完整
            data = read_bytes(os.path.join(os.path.dirname(base), "Kconfig"))
            if data:
                cfgs.update(m.group(1) for m in KCONFIG_NAME_B.finditer(data))
            # sdkconfig.rename 在仓库根目录，components/ 的上一级
            data = read_bytes(os.path.join(os.path.dirname(base), "sdkconfig.rename"))
            if data:
                for m in RENAME_B.finditer(data):
                    rename[m.group(1)] = m.group(2)
    return {"symbols": syms, "configs": cfgs, "headers": hdrs, "dirs": dirs, "rename": rename,
            "comp": comp, "nfiles": nfiles, "seconds": round(time.perf_counter() - t0, 2)}


def idf_version(path):
    """优先 git describe（换分支 / 换提交都会变），退而求其次读 version.txt，再不行解析 esp_idf_version.h。"""
    git = shutil.which("git")
    if git and os.path.isdir(os.path.join(path, ".git")):
        try:
            r = subprocess.run([git, "-C", path, "describe", "--tags", "--always"],
                               capture_output=True, text=True, timeout=30)
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    try:
        with open(os.path.join(path, "version.txt"), encoding="utf-8") as f:
            ver = f.read().strip()
        if ver:
            return ver
    except OSError:
        pass
    data = read_bytes(os.path.join(path, "components", "esp_common", "include", "esp_idf_version.h")) or b""
    m = re.search(rb"ESP_IDF_VERSION_MAJOR\s+(\d+).*?ESP_IDF_VERSION_MINOR\s+(\d+).*?"
                  rb"ESP_IDF_VERSION_PATCH\s+(\d+)", data, re.S)
    return "%s.%s.%s" % tuple(x.decode() for x in m.groups()) if m else "unknown"


# ---------- 豁免表 ----------
def load_config(path):
    """返回 (配置 dict, 问题列表)。语法 TOML；三张豁免表的值都是理由，不许为空。"""
    problems = []
    try:
        with open(path, "rb") as f:
            raw = tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError) as e:
        return None, ["豁免表读不了: %s: %s" % (path, e)]
    cfg = {"skip_file": {}, "ignore": {}, "ignore_prefix": {}, "patterns": [], "bare": []}
    for name in ("skip_file", "ignore", "ignore_prefix"):
        val = raw.get(name, {})
        if not isinstance(val, dict):
            problems.append("%s 必须是 { 名字 = 理由 } 表" % name)
            continue
        for k, v in val.items():
            if not str(v).strip():
                problems.append("%s.%s 没写理由" % (name, k))
            cfg[name][k] = str(v)
    for key, store in (("check_pattern", "patterns"), ("bare_header_pattern", "bare")):
        val = raw.get(key, [])
        if not isinstance(val, list) or not all(isinstance(p, str) for p in val):
            problems.append("%s 必须是字符串数组" % key)
            continue
        for p in val:
            try:
                cfg[store].append(re.compile(p))
            except re.error as e:
                problems.append("%s 里 %r 不是合法正则: %s" % (key, p, e))
    if not cfg["patterns"] and not problems:
        problems.append("check_pattern 为空，等于什么都没核")
    return cfg, problems


# ---------- 抽取 ----------
def headers_in(span, bare):
    """片段里的头文件路径。按 / 分段：每遇到一个 .h 结尾的段，就把从上一个边界到它的整段当成路径；
    这样 rmt_tx.h/rmt_rx.h 是两个头，esp_adc/adc_oneshot.h 是一个头。
    不带目录的头文件只核匹配 bare 的（默认 esp_ / sdkconfig 开头）：Preferences.h、lv_conf.h
    这类多半是 Arduino 或第三方库的头，核心树里本来就没有。
    main/ 开头的是应用工程自己的头文件（IDF 的工程约定），也不核。"""
    out = []
    for m in PIECE_RE.finditer(span):
        parts = m.group(0).split("/")
        start = 0
        for i, part in enumerate(parts):
            if not (part.endswith(HDR_EXT) and len(part) > 3):
                continue
            while start < i and not HEADER_RE.match("/".join(parts[start:i + 1])):
                start += 1
            run = "/".join(parts[start:i + 1])
            if run.startswith("main/"):
                pass
            elif HEADER_RE.match(run) and ("/" in run or any(p.match(run) for p in bare)):
                out.append(run)
            start = i + 1
    return out


def configs_in(text):
    """Kconfig 名。后面紧跟着 _ 或 * 的是按家族提法（CONFIG_ESP_ 开头、CONFIG_LOG_*），不是一个具体配置项。"""
    for m in CONFIG_RE.finditer(text):
        end = m.end()
        if end < len(text) and text[end] in "_*":
            continue
        yield m.group(0)


def shaped(tok, patterns):
    return len(tok) >= 3 and any(p.match(tok) for p in patterns)


def case_suspect(tok):
    """大小写写错的 esp_ 前缀：Esp_Wifi_Init 这种按大小写敏感的 check_pattern 匹配不上，
    不单独抓就会被静默放过。"""
    return tok[:4].lower() == "esp_" and not tok.startswith("esp_")


def extract(text, patterns, bare):
    """逐个产出 (行号, 类别, 名字, 是否匹配 check_pattern)。同一行内去重。"""
    seen = set()
    in_fence = False
    for no, line in enumerate(text.splitlines(), 1):
        if FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        items = []
        if in_fence:
            m = INCLUDE_RE.match(line)
            if m and ("/" in m.group(1) or any(p.match(m.group(1)) for p in bare)):
                items.append(("header", m.group(1), True, None))
            items += [("config", c, True, None) for c in configs_in(line)]
        else:
            blanked = line
            for sm in SPAN_RE.finditer(line):
                span = sm.group(2)
                blanked = blanked.replace(sm.group(0), " " * len(sm.group(0)))
                rest = span
                # 带目录的文件路径（gpio_interrupt/main/xxx.c、components/bt/Kconfig.in）整段是路径，
                # 每一段都不当符号核。只认「有 / 且带扩展名」的：i2c_master_cmd_begin/i2c_master_transmit
                # 这种用 / 隔开的并列写法仍要逐个核
                rest = FILEPATH_RE.sub(" ", rest)
                # ulp_main.h、ble_gatts.h、Preferences.h 这类不核的头文件名先抹掉：
                # 留着的话 ulp_main 会被当成符号去核，核不上也说明不了什么
                rest = HEADERLIKE_RE.sub(" ", rest)
                for h in headers_in(span, bare):
                    items.append(("header", h, True, None))
                # 反引号里的配置名也要核（表格里几乎都是这么写的）；先取出来，再从符号扫描里抹掉
                items += [("config", c, True, None) for c in configs_in(span)]
                rest = CONFIG_RE.sub(" ", rest)
                head, prev_end = None, None
                for im in IDENT.finditer(rest):
                    tok = im.group(0)
                    if tok.endswith("_"):        # 「以 esp_wifi_ 开头的函数」是在提前缀，不是名字
                        continue
                    if EXT_RE.match(rest, im.end()):
                        continue               # esp_console_repl_chip.c、uart_comm.py：文件名，不是符号
                                               # （i2s_config_t.mclk_multiple 这种「类型.成员」照核）
                    # 用 / 连起来的一串并列写法（ulp_riscv_halt/reset/timer_stop/timer_resume）：
                    # 记下这一串的第一个名字，后面省略前缀的名字靠它认简写
                    if prev_end is None or not SEP_RE.match(rest, prev_end, im.start()):
                        head = tok
                    prev_end = im.end()
                    items.append(("symbol", tok, shaped(tok, patterns), head if head != tok else None))
            # 不加反引号直接写在散文里的配置名同样会被读者照抄，一并核对
            items += [("config", c, True, None) for c in configs_in(blanked)]
        for kind, tok, ok, head in items:
            key = (no, kind, tok, head)
            if key in seen:
                continue
            seen.add(key)
            yield no, kind, tok, ok, head


def make_shorthand_lookup(symbols):
    """大小写敏感的后缀简写判定：名字 ≥6 字符，是某个真实符号按 _ 切开的后一段，
    且它是并列写法里「第一个名字」后面的省略（ulp_riscv_halt/reset/timer_stop/timer_resume
    里的 timer_resume：第一个名字 ulp_riscv_halt 和它共用前缀 ulp_riscv）。
    单独出现的省略名不算简写：NVS_PERSIST 是 BT_NIMBLE_NVS_PERSIST 的后一段，
    但单独写出来读者照抄会编译不过，必须当错名报出来。大小写敏感也是刻意的：
    wifi_ps_max_modem 这类把大小写写错的名字不能借这条蒙混过去。"""
    buckets = {}
    for s in symbols:
        if len(s) >= 5:
            buckets.setdefault(s[-5:], []).append(s)

    def is_shorthand(tok, head=None):
        b = tok.encode()
        if len(b) < 6 or not head:
            return False
        hb = head.encode()
        cut = len(b) + 1
        # s[-cut] 是紧贴在简写前面的那个字节，必须是下划线；cut 前面还得有东西（不是整个名字）
        return any(len(s) > cut and s[-cut] == 0x5F and s.endswith(b)
                   and hb.startswith(s[:-cut] + b"_") and hb in symbols
                   for s in buckets.get(b[-5:], ()))
    return is_shorthand


def check(tok, kind, idx, is_shorthand, head=None):
    """→ (ok | short | bad, 提示)。"""
    b = tok.encode()
    if kind == "config":
        if b[7:] in idx["configs"]:      # 索引存的是不带 CONFIG_ 前缀的名字
            return "ok", ""
        new = idx["rename"].get(b)
        if new:
            return "bad", "sdkconfig.rename 里有映射 → " + new.decode()
        return "bad", ""
    if kind == "header":
        # 索引里的路径相对 components/ 存。文档里写完整仓库路径（components/ 开头）的按精确位置核，
        # 不走下面的后缀规则：目录写错（esp_driver / driver）要能查出来
        if tok.startswith("components/") and tok[11:] in idx["headers"]:
            return "ok", ""
        if tok in idx["headers"] or any(h.endswith("/" + tok) for h in idx["headers"]):
            return "ok", ""
        return "bad", ""
    # 两种写法都认：带 CONFIG_ 前缀的（索引里不带前缀），和不带前缀直接写 Kconfig 名的
    # （BT_NIMBLE_MAX_CONNECTIONS、FREERTOS_HZ；索引里的 Kconfig 名本来就不带前缀）
    if b in idx["symbols"] or (b.startswith(b"CONFIG_") and b[7:] in idx["configs"]) \
            or b in idx["configs"]:
        return "ok", ""
    if b in idx["dirs"]:          # 组件目录名（REQUIRES 里写的组件名）
        return "ok", ""
    if is_shorthand(tok, head):
        return "short", ""
    return "bad", ""


# ---------- 主流程 ----------
def run(args):
    rep = {"errors": []}
    cfg, problems = load_config(args.config)
    if cfg is None:
        rep["errors"] += problems
        return rep, 2
    if problems:
        rep["errors"] += problems
        return rep, 2

    trees = []
    for i, path in enumerate(args.idf):
        if not os.path.isdir(os.path.join(path, "components")):
            rep["errors"].append("%s 下没有 components/，不是 ESP-IDF 源码树" % path)
            continue
        version = idf_version(path)
        roots = [(os.path.join(path, "components"), True)]
        roots += [(d, False) for d in args.components if i == 0]
        idx = build_index(roots)
        if len(idx["headers"]) < MIN_HEADERS:
            rep["errors"].append("%s 只有 %d 个头文件，树没取全（少于 %d）"
                                 % (path, len(idx["headers"]), MIN_HEADERS))
            continue
        trees.append({"path": path, "version": version, "idx": idx})
    if not trees:
        return rep, 2
    base = trees[0]
    idx = base["idx"]
    is_shorthand = make_shorthand_lookup(idx["symbols"])
    # 只含 IDF 树的索引：豁免的名字要是在这里就能核上，说明豁免已经多余
    core = {k: idx[k] - idx["comp"] for k in ("symbols", "configs", "headers", "dirs")}
    core["rename"] = idx["rename"]
    # 补核树：基线里核不上、这里能核上的名字算通过（6.x 迁移对照文档同时引用两版的名字）。
    # 不进 trees：豁免是否多余 / 陈旧、「已移除」对照，都仍只看 --idf 的树
    also = []
    for path in getattr(args, "idf_also", None) or []:
        if not os.path.isdir(os.path.join(path, "components")):
            rep["errors"].append("%s 下没有 components/，不是 ESP-IDF 源码树" % path)
            continue
        idx2 = build_index([(os.path.join(path, "components"), True)])
        if len(idx2["headers"]) < MIN_HEADERS:
            rep["errors"].append("%s 只有 %d 个头文件，树没取全（少于 %d）"
                                 % (path, len(idx2["headers"]), MIN_HEADERS))
            continue
        also.append({"path": path, "version": idf_version(path), "idx": idx2,
                     "short": make_shorthand_lookup(idx2["symbols"]), "hits": {}})

    skip = cfg["skip_file"]
    files = sorted(glob.glob(os.path.join(args.root, "references", "*.md")))
    files.append(os.path.join(args.root, "SKILL.md"))
    files = [f for f in files if os.path.isfile(f)]
    names = {os.path.basename(f) for f in files}
    scope, skipped = [], {}
    for p in files:
        rel = os.path.relpath(p, args.root).replace(os.sep, "/")
        scope.append(rel)
        if os.path.basename(p) in skip:
            skipped[rel] = skip[os.path.basename(p)]

    findings, shorts, ignored, audit, audit_ok, redundant = [], [], {}, [], {}, []
    used_exact, used_prefix, verified = set(), set(), {}
    n_ok = n_also = 0

    def exempted(tok, pre, reason):
        """记一次豁免；名字现在其实能核上就记进 redundant（不致命，只提示）。"""
        if pre is None:
            used_exact.add(tok)
        else:
            used_prefix.add(pre)
        ignored[reason] = ignored.get(reason, 0) + 1
        if check(tok, kind, core, is_shorthand, head)[0] == "ok":
            redundant.append({"file": rel, "line": no, "kind": kind, "token": tok, "reason": reason})

    for rel in scope:
        if rel in skipped:
            continue
        with open(os.path.join(args.root, rel), encoding="utf-8") as f:
            text = f.read()
        for no, kind, tok, ok, head in extract(text, cfg["patterns"], cfg["bare"]):
            if not ok and kind == "symbol" and case_suspect(tok):
                findings.append({"file": rel, "line": no, "kind": "case", "token": tok, "hint": ""})
                continue
            if not ok:                      # 审计：不匹配 check_pattern 的标识符只统计不判定
                if args.all_symbols:
                    state, _ = check(tok, kind, idx, is_shorthand, head)
                    if state == "ok":
                        word = re.match(r"[A-Za-z]+", tok.lstrip("_"))
                        word = word.group(0).lower() if word else "_"
                        audit_ok[word] = audit_ok.get(word, 0) + 1
                    else:
                        audit.append((tok, rel, no))
                continue
            if tok in cfg["ignore"]:
                exempted(tok, None, cfg["ignore"][tok])
                continue
            pre = next((p for p in cfg["ignore_prefix"] if tok.startswith(p)), None)
            if pre is not None:
                exempted(tok, pre, cfg["ignore_prefix"][pre])
                continue
            state, hint = check(tok, kind, idx, is_shorthand, head)
            hit = None
            if state == "bad" and not hint:   # 基线里没有：再到补核树里找一遍。
                #                            # sdkconfig.rename 里有映射的不找：那是旧名字，补核树说了不算
                for t in also:
                    state, hint = check(tok, kind, t["idx"], t["short"], head)
                    if state != "bad":
                        hit = t
                        break
            if state == "ok" and hit is None:
                n_ok += 1
                verified.setdefault(tok, (kind, rel, no))
            elif state == "short":
                shorts.append({"file": rel, "line": no, "kind": kind, "token": tok})
            elif state == "ok":
                n_also += 1
                hit["hits"].setdefault(tok, [kind, rel, no, 0])[3] += 1
            else:
                findings.append({"file": rel, "line": no, "kind": kind, "token": tok, "hint": hint})

    removed = []
    for t in trees[1:]:
        gone = []
        for tok, (kind, rel, no) in sorted(verified.items()):
            if check(tok, kind, t["idx"], is_shorthand)[0] != "ok":
                gone.append({"token": tok, "file": rel, "line": no})
        removed.append({"version": t["version"], "path": t["path"], "tokens": gone})

    stale = sorted(set(cfg["ignore"]) - used_exact)
    stale += sorted(set(cfg["ignore_prefix"]) - used_prefix)
    stale += sorted(n + "（整份跳过条目）" for n in skip if n not in names)
    rep.update({
        "baseline": {"path": base["path"], "version": base["version"],
                     "symbols": len(idx["symbols"]), "configs": len(idx["configs"]),
                     "headers": len(idx["headers"]), "components": len(core["dirs"]),
                     "seconds": idx["seconds"]},
        "scope": {"files": [s for s in scope if s not in skipped], "skipped": skipped},
        "findings": findings, "shorthand": shorts, "ignored": ignored, "stale": stale,
        "redundant": redundant,
        "removed": removed, "audit": audit, "audit_ok": audit_ok,
        "also": [{"version": t["version"], "path": t["path"],
                  "count": sum(h[3] for h in t["hits"].values()),
                  "tokens": [{"token": k, "kind": h[0], "file": h[1], "line": h[2], "count": h[3]}
                             for k, h in sorted(t["hits"].items())]}
                 for t in also if t["hits"]],
        "stats": {"ok": n_ok, "distinct": len(verified), "unverified": len(findings),
                  "shorthand": len(shorts), "also_ok": n_also,
                  "also_distinct": sum(len(t["hits"]) for t in also),
                  "ignored": sum(ignored.values()),
                  "redundant": len(redundant)},
    })
    # 追加的树取坏了同样是环境问题：不能因为没拿它核就悄悄通过
    return rep, 2 if rep["errors"] else (1 if (findings or stale) else 0)


def print_report(rep):
    b = rep["baseline"]
    print("基线: %s  %s" % (b["version"], b["path"]))
    print("      %d 符号 · %d Kconfig · %d 头文件 · %d 组件目录（索引 %.1f s）"
          % (b["symbols"], b["configs"], b["headers"], b["components"], b["seconds"]))
    print("作用域: %d 份文档" % len(rep["scope"]["files"]))
    for rel, reason in sorted(rep["scope"]["skipped"].items()):
        print("  跳过 %s（%s）" % (rel, reason))
    for f in rep["findings"]:
        print("[未验证] %s:%d  %s  %s%s" % (f["file"], f["line"], KIND_CN[f["kind"]], f["token"],
                                       "  " + f["hint"] if f["hint"] else ""))
    for s in rep["shorthand"]:
        print("[简写]   %s:%d  %s  %s" % (s["file"], s["line"], KIND_CN[s["kind"]], s["token"]))
    for t in rep["also"]:
        print("补核 %s（%s）：基线里没有、这棵树里有的名字 %d 个（%d 处）"
              % (t["version"], t["path"], len(t["tokens"]), t["count"]))
        for g in t["tokens"]:
            print("  %s  %s  %s:%d%s" % (g["token"], KIND_CN[g["kind"]], g["file"], g["line"],
                                       "（×%d）" % g["count"] if g["count"] > 1 else ""))
    for t in rep["removed"]:
        print("对照 %s（%s）：基线里有、这棵树已无 %d 个" % (t["version"], t["path"], len(t["tokens"])))
        for g in t["tokens"]:
            print("  已移除 %s  %s:%d" % (g["token"], g["file"], g["line"]))
    if rep["ignored"]:
        print("豁免: " + "；".join("%s ×%d" % (k, v) for k, v in sorted(rep["ignored"].items())))
    if rep["stale"]:
        print("陈旧豁免（文档里已无对应名字，请从豁免表删掉）: " + ", ".join(rep["stale"]))
    for r in rep.get("redundant", []):
        print("[多余豁免] %s:%d  %s  现在能直接核上，可以从豁免表删掉" % (r["file"], r["line"], r["token"]))
    for e in rep["errors"]:
        print("[错误] " + e)
    s = rep.get("stats")
    if s:
        extra = "  / 多余豁免 %d" % s["redundant"] if s["redundant"] else ""
        print("结果: 通过 %d（%d 个不同名字）/ 未验证 %d / 简写 %d / 补核 %d / 豁免 %d / 陈旧 %d%s  → %s"
              % (s["ok"], s["distinct"], s["unverified"], s["shorthand"], s["also_ok"], s["ignored"],
                  len(rep["stale"]), extra,
                 "FAIL" if (rep["findings"] or rep["stale"]) else "PASS"))


def main(argv=None):
    ap = argparse.ArgumentParser(description="文档引用的符号名 / Kconfig 名 / 头文件路径逐个对照 ESP-IDF 源码树")
    ap.add_argument("--idf", action="append", default=[], metavar="PATH",
                    help="ESP-IDF 源码树；可重复。第一份是判定基线，后面的只报「已移除」")
    ap.add_argument("--idf-also", action="append", default=[], metavar="PATH",
                    help="补核树（如 v6.1.1）；可重复。基线里核不上、在这里能核上的名字算通过，单独列出")
    ap.add_argument("--components", action="append", default=[], metavar="DIR",
                    help="基线之外再索引的组件根目录（如 managed_components/）；可重复")
    ap.add_argument("--config", default=DEFAULT_CONFIG, help="作用域与豁免表（默认 scripts/verify_symbols.toml）")
    ap.add_argument("--root", default=ROOT, help=argparse.SUPPRESS)
    ap.add_argument("--json", action="store_true", help="只输出 JSON")
    ap.add_argument("--all-symbols", action="store_true",
                    help="审计：不匹配 check_pattern 的标识符也核对并列出（不影响判定）")
    args = ap.parse_args(argv)
    if not args.idf:
        ap.error("必须用 --idf 指定 ESP-IDF 源码树")
    rep, code = run(args)
    if args.json:
        audit = {}
        for tok, rel, no in rep.pop("audit", []):
            audit.setdefault(tok, [0, rel, no])
            audit[tok][0] += 1
        rep["audit"] = [{"token": k, "count": v[0], "example": v[1], "line": v[2]}
                        for k, v in sorted(audit.items())]
        rep["audit_ok"] = sorted(rep["audit_ok"].items(), key=lambda kv: -kv[1])
        print(json.dumps(rep, ensure_ascii=False, indent=1))
    else:
        if rep["audit"]:
            print("审计: 不匹配 check_pattern 且未验证的标识符 %d 处（加 --json 看清单）" % len(rep["audit"]))
        print_report(rep)
    return code


if __name__ == "__main__":
    sys.exit(main())
