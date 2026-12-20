#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
detect_esp_project.py — ESP32 现成工程结构探测（只读；不编译、不执行工程代码）

回答 SKILL.md 工作流「改造既有工程」需要的事实，并把互相矛盾的证据列出来：
  target / 家族 / Flash 容量 / 分区表 / OTA 布局 / 组件依赖 / 框架（IDF·Arduino·MicroPython）/
  工程名 / 源码编码 / 关键 sdkconfig / 一条「一次调用传齐」的 validator 命令。

识别的工程文件：根 CMakeLists.txt 与组件 CMakeLists.txt（IDF）、sdkconfig / sdkconfig.defaults*、
partitions*.csv、idf_component.yml、dependencies.lock、managed_components/、
platformio.ini、library.properties、.ino、boot.py/main.py 等 .py。

输出信封与同作者 embed/scripts/detect_mcu_project.py 对齐（共用 schema）：
  schema_version / tool / dir / framework / target(≈mcu) / family / flash /
  partitions(≈irom) / components / encodings / validator_cmd /
  warnings / conflicts / info / conflict_count
  冲突 severity=error → 退出码 1；warning 只提示；探测不到的项如实为 null，不要猜。
  Arduino 轨工程内的 partitions*.csv 是否生效、CONFIG_ESPTOOLPY_FLASHSIZE_DETECT=y，
  分别以 info / warning 点名，不替使用者下结论。
  idf_init_version = sdkconfig 里 CONFIG_IDF_INIT_VERSION 的值（首次生成这份配置的 IDF 版本）。
  主版本 ≥ 6 时 validator_cmd 自动带 --idf-version（检查器据此加查 R16：被 6.x 删除/弃用的旧名）。

用法：
  python detect_esp_project.py <目录或工程文件> [更多路径...]
  python detect_esp_project.py <目录> --json        # 单工程=扁平对象；多工程={"roots": [...]}

退出码：0 无冲突；1 发现冲突（conflicts 里有 severity=error）；2 用法错误/路径不存在
纯 Python 标准库，Python 3.8+。
"""
import argparse
import json
import os
import re
import sys
from collections import Counter, OrderedDict

SKIP_DIRS = {".git", ".svn", ".hg", "node_modules", "__pycache__", ".vs", ".idea",
             ".vscode", "build", "managed_components", ".pio", "dist", "output", "Debug", "Release"}
SECTOR_ALIGN = 0x1000
APP_OFFSET_ALIGN = 0x10000   # app 分区须 64KB 对齐（同 gen_esp32part.py）
TEXT_EXTS = (".c", ".h", ".cpp", ".hpp", ".cc", ".ino", ".py", ".txt", ".cmake",
             ".csv", ".yml", ".yaml", ".json", ".ini", ".properties", ".ld", ".s")
KEYWORDS = {"REQUIRES", "PRIV_REQUIRES", "INCLUDE_DIRS", "SRCS", "EMBED_FILES",
            "EMBED_TXTFILES", "WHOLE_ARCHIVE", "KCONFIG", "EXTRA_REQUIRES", "EXTRA_COMPONENT_DIRS"}
TARGET_NAMES = {
    "esp32": "ESP32", "esp32s2": "ESP32-S2", "esp32s3": "ESP32-S3",
    "esp32c2": "ESP32-C2", "esp32c3": "ESP32-C3", "esp32c5": "ESP32-C5",
    "esp32c6": "ESP32-C6", "esp32c61": "ESP32-C61", "esp32h2": "ESP32-H2",
    "esp32h21": "ESP32-H21", "esp32h4": "ESP32-H4", "esp32p4": "ESP32-P4",
    "esp32s31": "ESP32-S31",
}
TARGET_PREFIXES = ("esp32s3", "esp32s2", "esp32c6", "esp32c5", "esp32c3", "esp32c2",
                   "esp32h21", "esp32h2", "esp32h4", "esp32p4", "esp32s31", "esp32")

_READ_CACHE = {}


def _decode_strict(raw, enc, truncated):
    """严格解码；成功返回 text，失败返回 None。

    文件被截断（读到 limit）时，唯一容忍的坏点是末尾一个「切在字符中间」的不完整
    序列——那是读取上限造成的，不是源文件的问题，不能据此把编码改判成别的。
    """
    text = raw.decode(enc, errors="replace")
    n_bad = text.count("\ufffd")
    if n_bad == 0:
        return text
    if n_bad == 1 and truncated and text.endswith("\ufffd"):
        return text[:-1]
    return None


def _align(value, base):
    return (value + base - 1) // base * base


def read_text(path, limit=2_000_000):
    """返回 (text, encoding)。UTF-8 失败回退 GB18030（国内旧工程常见 GBK）。

    缓存键含 limit：同一文件按不同上限读取各存一份。否则小上限（框架扫描的 400KB）
    的截断结果会被大上限的调用复用，曾把 >400KB 的 UTF-8 源文件判成 latin-1。
    """
    key = (path, limit)
    if key in _READ_CACHE:
        return _READ_CACHE[key]
    with open(path, "rb") as fh:
        raw = fh.read(limit)
    truncated = len(raw) >= limit
    text, enc = None, "unknown"
    if raw.startswith(b"\xef\xbb\xbf"):
        try:
            text, enc = raw.decode("utf-8-sig"), "utf-8-bom"
        except UnicodeDecodeError:
            pass
    if text is None and raw.isascii():
        text, enc = raw.decode("ascii"), "ascii"
    for e in ("utf-8", "gb18030"):
        if text is None:
            text = _decode_strict(raw, e, truncated)
            if text is not None:
                enc = e
    if text is None:
        text, enc = raw.decode("latin-1"), "latin-1"
    _READ_CACHE[key] = (text, enc)
    return text, enc


def rel(path, base):
    try:
        return os.path.relpath(path, base).replace("\\", "/")
    except ValueError:
        return path.replace("\\", "/")


def human_size(n):
    if n is None:
        return None
    if n >= 1024 * 1024 and n % (1024 * 1024) == 0:
        return "%dMB" % (n // (1024 * 1024))
    if n >= 1024 and n % 1024 == 0:
        return "%dKB" % (n // 1024)
    return "%d" % n


def parse_size(s):
    """'0x1000' / '4096' / '512K' / '1M' → 字节数；无法解析返回 None。"""
    if s is None:
        return None
    s = str(s).strip().strip('"').lower()
    if not s:
        return None
    if s.startswith("0x"):
        try:
            return int(s, 16)
        except ValueError:
            return None
    m = re.match(r"^(\d+(?:\.\d+)?)\s*([km]?)$", s)
    if not m:
        return None
    n = float(m.group(1))
    unit = m.group(2)
    if unit == "k":
        n *= 1024
    elif unit == "m":
        n *= 1024 * 1024
    return int(n)


def parse_sdkconfig(text):
    cfg = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r"^(CONFIG_[A-Z0-9_]+)=(.*)$", line)
        if not m:
            continue
        k, v = m.group(1), m.group(2).strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        cfg[k] = v
    return cfg


def strip_cmake_comments(text):
    """去掉 # 行注释（不处理字符串内的 #，对工程探测足够）。"""
    out = []
    for line in text.splitlines():
        i = line.find("#")
        if i >= 0:
            line = line[:i]
        out.append(line)
    return "\n".join(out)


def _paren_block(text, open_idx):
    """从 open_idx（'(' 下标）取到配对 ')' 的整块内容。"""
    depth = 0
    for i in range(open_idx, len(text)):
        if text[i] == "(":
            depth += 1
        elif text[i] == ")":
            depth -= 1
            if depth == 0:
                return text[open_idx + 1:i]
    return text[open_idx + 1:]


def cmake_list(block, key):
    """从 idf_component_register(...) 参数块里取某个列表参数（空格分隔，可跨行）。"""
    toks = block.replace("(", " ").replace(")", " ").split()
    out = []
    for i, t in enumerate(toks):
        if t.upper() != key:
            continue
        for u in toks[i + 1:]:
            if u.upper() in KEYWORDS:
                break
            u = u.strip("\"'")
            if u and u != ",":
                out.append(u)
    return out


def parse_component_yml(text):
    deps = []
    in_deps = False
    for line in text.splitlines():
        if re.match(r"^\s*dependencies\s*:\s*$", line):
            in_deps = True
            continue
        if not in_deps:
            continue
        if line and not line[0].isspace():
            break
        m = re.match(r"^\s+([A-Za-z0-9_./-]+)\s*:\s*(.*)$", line)
        if m:
            deps.append(m.group(1))
    return deps


def parse_dependency_lock(text):
    deps = []
    in_deps = False
    for line in text.splitlines():
        if re.match(r"^dependencies\s*:\s*$", line):
            in_deps = True
            continue
        if not in_deps:
            continue
        if line and not line[0].isspace():
            break
        m = re.match(r"^\s{2,}([A-Za-z0-9_./-]+)\s*:\s*$", line)
        if m:
            deps.append(m.group(1))
    return deps


def parse_partitions_csv(text, source, table_offset=0x8000):
    """解析 ESP-IDF partitions.csv。返回 (entries, end_bytes, warnings)。

    空偏移按 gen_esp32part.py 的规则顺延：首个分区从「分区表偏移 + 0x1000」起
    （默认 0x9000），app 分区对齐到 0x10000，其余对齐到 0x1000。
    """
    entries = []
    warnings = []
    last_end = table_offset + SECTOR_ALIGN
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 5:
            continue
        name, typ, subtype, off_s, size_s = parts[:5]
        if name.lower() == "name":
            continue
        off = parse_size(off_s)
        if off is None:
            base = APP_OFFSET_ALIGN if typ.lower() == "app" else SECTOR_ALIGN
            off = _align(last_end, base)
        size = parse_size(size_s)
        if size is None:
            warnings.append({"code": "PARTITION_ROW_UNPARSED", "severity": "warning",
                             "message": "%s: 无法解析分区行 %s" % (source, raw.strip())})
            continue
        entries.append({
            "name": name, "type": typ, "subtype": subtype,
            "offset": "0x%X" % off, "size": size_s,
            "size_bytes": size, "size_kb": round(size / 1024.0, 1),
            "flags": parts[5] if len(parts) > 5 else "",
        })
        last_end = off + size
    end = max([int(e["offset"], 16) + e["size_bytes"] for e in entries] or [0])
    return entries, end, warnings


def _is_text_file(path):
    return path.lower().endswith(TEXT_EXTS)


def walk_files(root):
    files = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            files.append(os.path.join(dirpath, name))
    return files


def _target_from_board(board):
    b = (board or "").strip().lower()
    for prefix in TARGET_PREFIXES:
        if b == prefix or b.startswith(prefix + "-") or b.startswith(prefix + "_"):
            return prefix
    return None


def guess_root(path):
    """从文件或子目录向上找工程根（最多 4 层）；找不到就用给定目录。"""
    d = os.path.dirname(os.path.abspath(path)) if os.path.isfile(path) else os.path.abspath(path)
    cur = d
    for _ in range(4):
        cl = os.path.join(cur, "CMakeLists.txt")
        if os.path.isfile(cl):
            try:
                text, _ = read_text(cl, limit=200_000)
            except OSError:
                text = ""
            if "IDF_PATH" in text or "project.cmake" in text:
                return cur
        if any(os.path.exists(os.path.join(cur, n)) for n in
               ("sdkconfig", "sdkconfig.defaults", "partitions.csv", "platformio.ini")):
            return cur
        if any(f.lower().endswith(".ino") for f in os.listdir(cur)):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return d


def analyze_root(rootdir, files, base):
    R = OrderedDict()
    R["schema_version"] = 1
    R["tool"] = "detect_esp_project.py"
    R["dir"] = rel(rootdir, base) or "."
    conflicts, warnings, info = [], [], []

    def add(severity, code, message, **extra):
        row = {"code": code, "severity": severity, "message": message}
        row.update(extra)
        (conflicts if severity == "error" else warnings).append(row)

    # ---------- 框架 / 工程名 ----------
    cmake_files = [f for f in files if os.path.basename(f).lower() == "cmakelists.txt"]
    ino_files = [f for f in files if f.lower().endswith(".ino")]
    py_files = [f for f in files if f.lower().endswith(".py")]
    pio = next((f for f in files if os.path.basename(f).lower() == "platformio.ini"), None)
    libprop = next((f for f in files if os.path.basename(f).lower() == "library.properties"), None)

    cmake_texts = {}
    idf_evidence = []
    arduino_evidence = []
    for f in cmake_files:
        try:
            text, _ = read_text(f)
        except OSError:
            continue
        cmake_texts[f] = strip_cmake_comments(text)
        t = cmake_texts[f]
        if "IDF_PATH" in t and "project.cmake" in t:
            idf_evidence.append(rel(f, base))
        if re.search(r"\bidf_component_register\s*\(", t):
            idf_evidence.append(rel(f, base))
        if re.search(r"\bArduino\.h\b", t):
            arduino_evidence.append(rel(f, base))
    sdk_files = [f for f in files
                 if os.path.basename(f).lower() in ("sdkconfig", "sdkconfig.defaults")
                 or os.path.basename(f).lower().startswith("sdkconfig.defaults.")]
    if sdk_files:
        idf_evidence += [rel(f, base) for f in sdk_files]
    for f in ino_files:
        try:
            t, _ = read_text(f)
        except OSError:
            continue
        arduino_evidence.append(rel(f, base))
    for f in files:
        if f.lower().endswith((".c", ".cpp", ".h", ".hpp", ".cc")):
            try:
                t, _ = read_text(f, limit=400_000)
            except OSError:
                continue
            if re.search(r"#\s*include\s*[<\"]\s*Arduino\.h\s*[>\"]", t):
                arduino_evidence.append(rel(f, base))
                break
    if pio:
        try:
            pt, _ = read_text(pio)
        except OSError:
            pt = ""
        if re.search(r"^\s*platform\s*=\s*espressif32", pt, re.M | re.I):
            arduino_evidence.append(rel(pio, base))
    if libprop:
        try:
            lt, _ = read_text(libprop)
        except OSError:
            lt = ""
        if re.search(r"^architectures\s*=.*\besp32\b", lt, re.M | re.I):
            arduino_evidence.append(rel(libprop, base))
    micropython_evidence = []
    for f in py_files:
        base_name = os.path.basename(f).lower()
        if base_name in ("boot.py", "main.py"):
            micropython_evidence.append(rel(f, base))
            continue
        try:
            t, _ = read_text(f, limit=200_000)
        except OSError:
            continue
        if re.search(r"^\s*(?:import|from)\s+machine\b", t, re.M):
            micropython_evidence.append(rel(f, base))
            break

    frameworks = []
    if idf_evidence:
        frameworks.append("idf")
    if arduino_evidence:
        frameworks.append("arduino")
    if micropython_evidence:
        frameworks.append("micropython")
    if not frameworks:
        R["framework"] = None
        info.append({"code": "FRAMEWORK_UNKNOWN", "message": "未识别出工程框架（无 IDF CMake/sdkconfig、.ino 或 MicroPython 证据）"})
    elif len(frameworks) == 1:
        R["framework"] = frameworks[0]
    else:
        R["framework"] = frameworks[0] if frameworks[0] != "micropython" else frameworks[-1]
        add("warning", "FRAMEWORK_MIX",
            "框架证据同时存在：%s（可能是 Arduino as ESP-IDF component 或混合工程），请按编译清单核对" % " + ".join(frameworks))
    R["frameworks"] = frameworks
    R["framework_evidence"] = {"idf": sorted(set(idf_evidence)),
                               "arduino": sorted(set(arduino_evidence)),
                               "micropython": sorted(set(micropython_evidence))}

    project_name, project_source = None, None
    for f in sorted(cmake_files, key=lambda x: (len(x), x)):
        m = re.search(r"\bproject\s*\(\s*([A-Za-z0-9_./-]+)", cmake_texts.get(f, ""))
        if m:
            project_name, project_source = m.group(1), rel(f, base)
            break
    if not project_name and pio:
        try:
            pt, _ = read_text(pio)
            m = re.search(r"^\s*\[env:([^\]]+)\]", pt, re.M)
            if m:
                project_name, project_source = m.group(1), rel(pio, base)
        except OSError:
            pass
    if not project_name and ino_files:
        project_name, project_source = os.path.splitext(os.path.basename(ino_files[0]))[0], rel(ino_files[0], base)
    if not project_name and py_files:
        project_name, project_source = os.path.splitext(os.path.basename(py_files[0]))[0], rel(py_files[0], base)
    if not project_name:
        project_name, project_source = os.path.basename(rootdir) or ".", None
    R["project"] = {"name": project_name, "source": project_source}

    # ---------- sdkconfig 关键事实 ----------
    cfgs = []
    for f in sorted(sdk_files, key=lambda x: (0 if os.path.basename(x).lower() == "sdkconfig" else 1, x)):
        try:
            text, _ = read_text(f)
        except OSError:
            continue
        cfgs.append((f, parse_sdkconfig(text)))
    cfg = cfgs[0][1] if cfgs else {}
    sdk_path = rel(cfgs[0][0], base) if cfgs else None

    # ---------- target ----------
    target_ev = []
    for f, c in cfgs:
        name = os.path.basename(f).lower()
        if c.get("CONFIG_IDF_TARGET"):
            target_ev.append({"value": c["CONFIG_IDF_TARGET"].lower(), "source": rel(f, base),
                              "priority": 3 if name == "sdkconfig" else 2})
    for f, t in cmake_texts.items():
        for m in re.finditer(r"\bset\s*\(\s*IDF_TARGET\s+\"?([A-Za-z0-9_-]+)\"?", t, re.I):
            target_ev.append({"value": m.group(1).lower(), "source": rel(f, base), "priority": 2})
        for m in re.finditer(r"-DIDF_TARGET=([A-Za-z0-9_-]+)", t):
            target_ev.append({"value": m.group(1).lower(), "source": rel(f, base), "priority": 2})
    if pio:
        try:
            pt, _ = read_text(pio)
        except OSError:
            pt = ""
        for m in re.finditer(r"^\s*board\s*=\s*([A-Za-z0-9_-]+)", pt, re.M):
            v = _target_from_board(m.group(1))
            if v:
                target_ev.append({"value": v, "source": rel(pio, base), "priority": 2})
    distinct = sorted({e["value"] for e in target_ev})
    target_value, target_source, target_conf = None, None, None
    if target_ev:
        best = sorted(target_ev, key=lambda e: (-e["priority"], e["source"]))[0]
        target_value, target_source = best["value"], best["source"]
        target_conf = "high" if best["priority"] >= 3 else "medium"
    if len(distinct) > 1:
        add("error", "TARGET_MISMATCH",
            "target 证据互相矛盾：%s" % "、".join("%s[%s]" % (e["value"], e["source"]) for e in target_ev))
    R["target"] = {"value": target_value, "source": target_source, "confidence": target_conf,
                   "evidence": target_ev}
    R["family"] = TARGET_NAMES.get(target_value) if target_value else None

    # ---------- Flash 容量 ----------
    flash_ev = []
    for f, c in cfgs:
        name = os.path.basename(f).lower()
        v = c.get("CONFIG_ESPTOOLPY_FLASHSIZE")
        if v:
            m = re.match(r"^(\d+(?:\.\d+)?)\s*MB$", v.strip(), re.I)
            if m:
                flash_ev.append({"value_mb": float(m.group(1)), "source": rel(f, base),
                                 "priority": 3 if name == "sdkconfig" else 2})
        for k, val in c.items():
            m = re.match(r"^CONFIG_ESPTOOLPY_FLASHSIZE_(\d+)MB$", k)
            if m and str(val).lower() in ("y", "1", "true"):
                flash_ev.append({"value_mb": float(m.group(1)), "source": rel(f, base),
                                 "priority": 3 if name == "sdkconfig" else 2})
    flash_mb, flash_source = None, None
    if flash_ev:
        best = sorted(flash_ev, key=lambda e: (-e["priority"], e["source"]))[0]
        flash_mb, flash_source = best["value_mb"], best["source"]
        if len({e["value_mb"] for e in flash_ev}) > 1:
            add("warning", "FLASHSIZE_MISMATCH",
                "Flash Size 证据不一致：%s" % "、".join("%sMB[%s]" % (e["value_mb"], e["source"]) for e in flash_ev))
    flash_mode = None
    flash_freq = None
    for k, val in cfg.items():
        if str(val).lower() not in ("y", "1", "true"):
            continue
        m = re.match(r"^CONFIG_ESPTOOLPY_FLASHMODE_([A-Z0-9_]+)$", k)
        if m:
            flash_mode = m.group(1)
        m = re.match(r"^CONFIG_ESPTOOLPY_FLASHFREQ_([0-9]+M)$", k)
        if m:
            flash_freq = m.group(1)
    if flash_mb is not None and float(flash_mb).is_integer():
        flash_mb = int(flash_mb)
    R["flash"] = {"size_mb": flash_mb, "source": flash_source, "mode": flash_mode,
                  "freq": flash_freq, "auto_detect": str(cfg.get("CONFIG_ESPTOOLPY_FLASHSIZE_DETECT", "")).lower() in ("y", "1", "true")}

    # ---------- 分区表 ----------
    csv_files = [f for f in files if re.match(r"^partitions.*\.csv$", os.path.basename(f), re.I)]
    custom_name = cfg.get("CONFIG_PARTITION_TABLE_CUSTOM_FILENAME")
    custom_path = None
    if custom_name:
        cand = os.path.join(rootdir, custom_name.strip())
        if os.path.isfile(cand):
            custom_path = cand
        else:
            for f in csv_files:
                if rel(f, rootdir).replace("\\", "/") == custom_name.strip().replace("\\", "/"):
                    custom_path = f
                    break
        if custom_path is None:
            for f in csv_files:
                if os.path.basename(f).lower() == os.path.basename(custom_name.strip()).lower():
                    custom_path = f
                    break
        if custom_path is None:
            add("error", "PARTITION_FILE_MISSING",
                "sdkconfig 指定自定义分区表 %s，但工程内未找到" % custom_name)
    if custom_path is None and csv_files:
        named = [f for f in csv_files if os.path.basename(f).lower() == "partitions.csv"]
        custom_path = (named or csv_files)[0]
        if len(csv_files) > 1:
            info.append({"code": "PARTITION_CSV_MULTIPLE",
                         "message": "找到多个 partitions*.csv，按 %s 解析；请核对 sdkconfig 的 CONFIG_PARTITION_TABLE_CUSTOM_FILENAME"
                                    % rel(custom_path, base)})
    board_part = None
    if pio:
        try:
            pt, _ = read_text(pio)
        except OSError:
            pt = ""
        m_bp = re.search(r"^\s*board_build\.partitions\s*=\s*([^\s;#]+)", pt, re.M)
        if m_bp:
            board_part = os.path.basename(m_bp.group(1).strip("\"'").replace("\\", "/"))
    table_off = parse_size(cfg.get("CONFIG_PARTITION_TABLE_OFFSET")) or 0x8000
    entries, end_bytes, part_warn = [], 0, []
    if custom_path:
        try:
            ptext, _ = read_text(custom_path)
            entries, end_bytes, part_warn = parse_partitions_csv(ptext, rel(custom_path, base), table_off)
        except OSError as e:
            add("error", "PARTITION_FILE_UNREADABLE", "%s 读取失败：%s" % (rel(custom_path, base), e))
        # Arduino 轨：工程里的 csv 不一定生效——IDE 只在 Partition Scheme 选 Custom 时才读它
        if (custom_name is None and "arduino" in frameworks and "idf" not in frameworks
                and not (board_part and board_part.lower() == os.path.basename(custom_path).lower())):
            info.append({"code": "PARTITION_CSV_CONDITIONAL",
                         "message": "Arduino 轨：工程内的 %s 只有在 Arduino IDE 的 Tools → Partition Scheme 选 Custom、"
                                    "或 PlatformIO 的 board_build.partitions 指向它时才生效；以下解析结果不代表板子当前的实际分区方案"
                                    % rel(custom_path, base)})
    for w in part_warn:
        warnings.append(w)
    # 重叠检查
    for i, a in enumerate(entries):
        ao, asz = int(a["offset"], 16), a["size_bytes"]
        for b in entries[i + 1:]:
            bo, bsz = int(b["offset"], 16), b["size_bytes"]
            if ao < bo + bsz and bo < ao + asz:
                add("error", "PARTITION_OVERLAP",
                    "分区重叠：%s(0x%X) 与 %s(0x%X)" % (a["name"], ao, b["name"], bo))
    if flash_mb and end_bytes > flash_mb * 1024 * 1024:
        add("error", "PARTITION_EXCEEDS_FLASH",
            "分区表总末尾 %s 超过 Flash Size %sMB（%s），烧录/启动会失败"
            % (human_size(end_bytes), flash_mb, flash_source))
    elif flash_mb and end_bytes > 0.9 * flash_mb * 1024 * 1024:
        add("warning", "PARTITION_NEAR_FLASH_LIMIT",
            "分区表总末尾 %s 已超过 Flash Size %sMB 的 90%%，留余量给 NVS/OTA 扩容"
            % (human_size(end_bytes), flash_mb))
    if entries and not flash_mb:
        add("warning", "FLASHSIZE_UNSET",
            "已解析分区表但未找到 CONFIG_ESPTOOLPY_FLASHSIZE；请按模组核对 Flash Size（分区表末尾 %s）" % human_size(end_bytes))
    if flash_mb and R["flash"]["auto_detect"]:
        add("warning", "FLASHSIZE_AUTODETECT",
            "CONFIG_ESPTOOLPY_FLASHSIZE_DETECT=y：构建只按 sdkconfig 的 %sMB 校验分区表，烧录时镜像头的 Flash Size "
            "会被改写成芯片实测容量；实片若偏小，%s即分区越界——请按实片容量核对"
            % (flash_mb, ("分区表末尾 %s 处" % human_size(end_bytes)) if end_bytes else "启动时"))
    ota = any(e["subtype"].lower() in ("ota", "ota_0", "ota_1", "ota_2", "otadata")
              or e["name"].lower() == "otadata" for e in entries)
    nvs_keys = any(e["subtype"].lower() == "nvs_keys" or e["name"].lower() == "nvs_keys" for e in entries)
    R["partitions"] = {
        "source": rel(custom_path, base) if custom_path else None,
        "custom": bool(custom_path),
        "builtin": None if custom_path else (cfg.get("CONFIG_PARTITION_TABLE_FILENAME") or
                                            ("single_app" if cfg.get("CONFIG_PARTITION_TABLE_SINGLE_APP") else
                                             "single_app_large" if cfg.get("CONFIG_PARTITION_TABLE_SINGLE_APP_LARGE") else
                                              "two_ota" if cfg.get("CONFIG_PARTITION_TABLE_TWO_OTA") else
                                              board_part)),
        "entries": entries,
        "end_kb": round(end_bytes / 1024.0, 1) if end_bytes else None,
        "ota": ota,
        "nvs_keys": nvs_keys,
        "encrypted": any("encrypted" in (e.get("flags") or "").lower() for e in entries),
    }
    if not custom_path and not entries and R["framework"] == "idf":
        info.append({"code": "PARTITION_TABLE_BUILTIN",
                     "message": "未找到自定义 partitions*.csv；使用 IDF 内置分区表（%s），分区事实以 sdkconfig/构建产物为准"
                                % (R["partitions"]["builtin"] or "未识别")})

    # ---------- 组件依赖 ----------
    requires, priv_requires, yml_deps, lock_deps, managed, arduino_libs = [], [], [], [], [], []
    for f, t in sorted(cmake_texts.items(), key=lambda kv: (len(kv[0]), kv[0])):
        for m in re.finditer(r"\bidf_component_register\s*\(", t):
            block = _paren_block(t, m.end() - 1)
            requires += cmake_list(block, "REQUIRES")
            priv_requires += cmake_list(block, "PRIV_REQUIRES")
        for key, bucket in (("REQUIRES", requires), ("PRIV_REQUIRES", priv_requires)):
            for m in re.finditer(r"\bset\s*\(\s*%s\s+([^\)]*)\)" % key, t, re.I):
                bucket += [u.strip("\"'") for u in m.group(1).split() if u.strip("\"'")]
    for f in files:
        bn = os.path.basename(f).lower()
        if bn in ("idf_component.yml", "idf_component.yaml"):
            try:
                t, _ = read_text(f)
                yml_deps += parse_component_yml(t)
            except OSError:
                pass
        elif bn == "dependencies.lock":
            try:
                t, _ = read_text(f)
                lock_deps += parse_dependency_lock(t)
            except OSError:
                pass
        elif bn == "library.properties":
            try:
                t, _ = read_text(f)
                m = re.search(r"^name\s*=\s*(.+)$", t, re.M)
                if m:
                    arduino_libs.append(m.group(1).strip())
            except OSError:
                pass
    mdir = os.path.join(rootdir, "managed_components")
    if os.path.isdir(mdir):
        managed = sorted(d for d in os.listdir(mdir) if os.path.isdir(os.path.join(mdir, d)))
    if pio:
        try:
            pt, _ = read_text(pio)
        except OSError:
            pt = ""
        m = re.search(r"^\s*lib_deps\s*=\s*(.*?)(?=\n\s*\n|\n\s*\[|\Z)", pt, re.M | re.S)
        if m:
            for u in re.split(r"[,\s]+", m.group(1)):
                u = u.strip().strip("\"'")
                if u and not u.startswith((";", "#")):
                    arduino_libs.append(u)
    R["components"] = {
        "requires": sorted(set(requires)),
        "priv_requires": sorted(set(priv_requires)),
        "managed": managed,
        "yml": sorted(set(yml_deps)),
        "lock": sorted(set(lock_deps)),
        "arduino_libs": sorted(set(arduino_libs)),
    }
    if managed:
        info.append({"code": "MANAGED_COMPONENTS",
                     "message": "managed_components/ 存在 %d 个组件：%s" % (len(managed), "、".join(managed))})

    # ---------- 编码统计 ----------
    enc_counter = Counter()
    for f in files:
        if not _is_text_file(f):
            continue
        try:
            _, enc = read_text(f, limit=1_000_000)
        except OSError:
            continue
        if enc and enc != "unknown":
            enc_counter[enc] += 1
    R["encodings"] = dict(sorted(enc_counter.items()))
    if enc_counter.get("gb18030"):
        info.append({"code": "GBK_SOURCE",
                     "message": "GB18030/GBK 编码源文件 %d 个（读写须保持 GBK）" % enc_counter["gb18030"]})

    # ---------- 安全相关 sdkconfig ----------
    sec = {}
    for k in ("CONFIG_IDF_TARGET", "CONFIG_ESPTOOLPY_FLASHSIZE", "CONFIG_ESPTOOLPY_FLASHMODE",
              "CONFIG_ESPTOOLPY_FLASHFREQ", "CONFIG_ESPTOOLPY_FLASHSIZE_DETECT",
              "CONFIG_SECURE_BOOT", "CONFIG_SECURE_BOOT_V2_ENABLED", "CONFIG_SECURE_FLASH_ENC_ENABLED",
              "CONFIG_SECURE_SIGNED_APPS_NO_SECURE_BOOT", "CONFIG_ESP_TASK_WDT_TIMEOUT_S",
              "CONFIG_FREERTOS_HZ", "CONFIG_SPIRAM", "CONFIG_SPIRAM_MODE_OCT",
              "CONFIG_PARTITION_TABLE_CUSTOM_FILENAME", "CONFIG_PARTITION_TABLE_FILENAME",
              "CONFIG_PARTITION_TABLE_OFFSET", "CONFIG_PARTITION_TABLE_SINGLE_APP",
              "CONFIG_PARTITION_TABLE_SINGLE_APP_LARGE", "CONFIG_PARTITION_TABLE_TWO_OTA"):
        if k in cfg:
            sec[k] = cfg[k]
    R["sdkconfig"] = {"path": sdk_path, "keys": sec}
    if str(cfg.get("CONFIG_SECURE_BOOT", "")).lower() in ("y", "1") or str(cfg.get("CONFIG_SECURE_FLASH_ENC_ENABLED", "")).lower() in ("y", "1"):
        info.append({"code": "SECURITY_ENABLED",
                     "message": "Secure Boot / Flash 加密已启用：相关 eFuse 一次性不可逆，产线操作前读 secure-boot-flash-encryption.md"})

    # ---------- IDF 版本证据 ----------
    # CONFIG_IDF_INIT_VERSION = 首次生成这份 sdkconfig 的 IDF 版本（tools/cmake/kconfig.cmake 的
    # __get_init_config_version 在重新配置时原样保留，v5.3.1 与 v6.1.1 同此逻辑），不是「当前在用的版本」：
    # 老工程切到新 IDF 后这个值不变。只认 sdkconfig（生成物），不认 sdkconfig.defaults（手写模板）。
    init_ver = None
    for f, c in cfgs:
        if os.path.basename(f).lower() == "sdkconfig":
            v = str(c.get("CONFIG_IDF_INIT_VERSION", "")).strip()
            if re.fullmatch(r"\d+\.\d+\.\d+", v):
                init_ver = v
            break
    R["idf_init_version"] = init_ver

    # ---------- validator 命令 ----------
    skill_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    validator = os.path.join(skill_root, "scripts", "validate_esp_generated.py")
    app_src = [f for f in files if f.lower().endswith((".c", ".cpp", ".ino"))]
    validator_cmd, validator_note = None, None
    if app_src:
        if init_ver and int(init_ver.split(".")[0]) >= 6:
            validator_cmd = 'python "%s" --dir "%s" --idf-version %s' % (validator, rootdir, init_ver)
            validator_note = ("sdkconfig 初始由 IDF %s 生成：validator 已按 6.x 口径加 --idf-version"
                              "（R16 查被删除 / 弃用的旧名）；迁移口径见 references/idf-migration-v6.md" % init_ver)
        else:
            validator_cmd = 'python "%s" --dir "%s"' % (validator, rootdir)
            if init_ver:
                validator_note = ("sdkconfig 初始由 IDF %s 生成（这个值不随 IDF 升级改变）；工程若已切到 6.x，"
                                  "请给 validator 加 --idf-version 6" % init_ver)
    else:
        validator_note = "未找到 .c/.cpp/.ino 应用源文件，validator 不适用（MicroPython 轨无静态检查）"
    R["validator_cmd"] = validator_cmd
    R["validator_note"] = validator_note
    R["validator_dirs"] = sorted({rel(os.path.dirname(f), base) for f in app_src}) or None
    R["validator_excluded_dirs"] = [d for d in ("build", "managed_components") if os.path.isdir(os.path.join(rootdir, d))] or None
    key_names = {"cmakelists.txt", "sdkconfig", "sdkconfig.defaults", "platformio.ini",
                 "idf_component.yml", "idf_component.yaml", "dependencies.lock", "library.properties"}
    R["project_files"] = sorted({rel(f, base) for f in files
                                 if os.path.basename(f).lower() in key_names
                                 or re.match(r"^partitions.*\.csv$", os.path.basename(f), re.I)
                                 or os.path.basename(f).lower().startswith("sdkconfig.defaults.")
                                 or f.lower().endswith(".ino")})
    if not app_src:
        info.append({"code": "NO_C_SOURCE",
                     "message": "未找到 .c/.cpp/.ino 应用源文件，validator 不适用（MicroPython 轨无静态检查）"})

    R["warnings"] = warnings
    R["conflicts"] = conflicts
    R["info"] = info
    R["conflict_count"] = len(conflicts)
    return R


def _target_line(t):
    if not t["value"]:
        return "未识别"
    return "%s  [%s]  %s" % (t["value"], t["source"] or "-", t["confidence"] or "-")


def format_summary(R):
    L = ["工程: %s（%s）" % (R["dir"], " + ".join(R["frameworks"] or ["仅源码"]))]
    L.append("工程名: %s%s   target: %s   家族: %s" % (
        R["project"]["name"], "  [%s]" % R["project"]["source"] if R["project"]["source"] else "",
        _target_line(R["target"]), R["family"] or "未识别"))
    fl = R["flash"]
    L.append("Flash: %s%s   模式: %s   频率: %s" % (
        ("%sMB" % fl["size_mb"]).replace(".0MB", "MB") if fl["size_mb"] else "未知",
        "  [%s]" % fl["source"] if fl["source"] else "",
        fl["mode"] or "-", fl["freq"] or "-"))
    pa = R["partitions"]
    if pa["entries"]:
        L.append("分区: %s%s  %d 项，末尾 %sKB，OTA=%s%s" % (
            pa["source"] or "内置", "（自定义）" if pa["custom"] else "", len(pa["entries"]),
            pa["end_kb"], "是" if pa["ota"] else "否", "  含 nvs_keys" if pa["nvs_keys"] else ""))
        for e in pa["entries"]:
            L.append("  %-14s %-6s %-12s %-9s %s" % (e["name"], e["type"], e["subtype"], e["offset"], e["size"]))
    else:
        L.append("分区: 未找到自定义 partitions*.csv（%s）" % (pa["builtin"] or "未识别"))
    c = R["components"]
    L.append("组件: requires=%s   priv=%s" % (
        ", ".join(c["requires"]) or "-", ", ".join(c["priv_requires"]) or "-"))
    if c["managed"] or c["yml"] or c["lock"] or c["arduino_libs"]:
        L.append("依赖: managed=%s   yml=%s   lock=%s   arduino=%s" % (
            ", ".join(c["managed"]) or "-", ", ".join(c["yml"]) or "-",
            ", ".join(c["lock"]) or "-", ", ".join(c["arduino_libs"]) or "-"))
    if R["encodings"]:
        L.append("编码: %s" % ", ".join("%s×%d" % kv for kv in sorted(R["encodings"].items())))
    L.append("validator: %s" % (R["validator_cmd"] or "不适用"))
    if R["validator_note"]:
        L.append("  ※ %s" % R["validator_note"])
    L.append("冲突: %s" % ("无" if not R["conflicts"] else ""))
    for x in R["conflicts"] + R["warnings"]:
        L.append("  %s[%s] %s" % ("冲突" if x["severity"] == "error" else "警告", x["code"], x["message"]))
    for x in R["info"]:
        L.append("  备注[%s] %s" % (x["code"], x["message"]))
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description="ESP32 现成工程结构探测（只读）")
    ap.add_argument("paths", nargs="+", help="工程目录或工程文件")
    ap.add_argument("--json", action="store_true", help="输出 JSON（默认输出摘要文本）")
    args = ap.parse_args()
    results = []
    for p in args.paths:
        if not os.path.exists(p):
            print("路径不存在: %s" % p, file=sys.stderr)
            return 2
        rootdir = guess_root(p)
        files = walk_files(rootdir)
        results.append(analyze_root(rootdir, files, rootdir))
    n_conf = sum(r["conflict_count"] for r in results)
    if args.json:
        out = OrderedDict([("schema_version", 1), ("tool", "detect_esp_project.py")])
        out.update(results[0] if len(results) == 1 else {"roots": results})
        out["conflict_count"] = n_conf
        print(json.dumps(out, ensure_ascii=False, indent=1))
    else:
        for r in results:
            print(format_summary(r))
            print()
    return 1 if n_conf else 0


if __name__ == "__main__":
    sys.exit(main())
