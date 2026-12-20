#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按固定提交号取回 verify_symbols.py 要用的参考源码树（稀疏检出，只拿要索引的文件）。

为什么要钉提交号：文档里的 API 名 / Kconfig 名是对着某一版源码核对的。上游改名、删接口之后，
同一份文档换一天核对，结果就不一样——到底是文档写错了还是上游变了，说不清。
本脚本保证任何人、任何机器（含 CI）核对的都是同一份源码。

用法（需要 Python 3.11+ 和 git）：
  python scripts/fetch_verify_refs.py                      # 取到系统临时目录下的 easyesp-refs/
  python scripts/fetch_verify_refs.py --dest D:/refs       # 取到指定目录
  python scripts/fetch_verify_refs.py --only esp32-camera  # 只取指定的树（名字见 REFS 表）
  python scripts/fetch_verify_refs.py --run                # 取完直接跑 scripts/verify_symbols.py，再复核检查器的 R16 表
  python scripts/fetch_verify_refs.py --force              # 不是本脚本取的旧目录，确认不要后删了重取

esp-idf 的 NimBLE、esp-mqtt 头文件不在主仓库里，在它的两个子模块里：REFS 表给它们单独钉了提交号
（就是 esp-idf 那一版登记的值），取 esp-idf 时会一起取，放在 esp-idf 目录里面的原位置。

esp-idf 取两棵：v5.3.1 是判定基线（verify_symbols 的 --idf）；v6.1.1 是补核树（--idf-also），
给 6.x 迁移对照文档用——基线里核不上、在这棵树里能核上的名字算通过。

R16 自检：validate_esp_generated.py 的 R16 表给旧名标了「6.x 已删除 / 已弃用」。--run 核完文档符号后，
拿 v6.1.1 这棵树复核这张表——标已删除的在头文件和 Kconfig 里要真的找不到，标已弃用的要真的带
deprecated 属性。对不上时按源码树改 R16 表，别改测试。

已有目录怎么处理：
  提交号 == 钉死的提交号，且工作区干净 → 跳过，不联网。
  本脚本自己取的目录（.git 里有 easyesp-ref.json）提交号不符、检出规则改了或缺文件 → 自动删了重取，
  所以换基线、改 REFS 表的 patterns 都只改表再重跑，不需要 --force。
  不是本脚本取的目录 → 报错退出（exit 2），加 --force 才删；而且只删「是 git 仓库、
  origin 指向同一个仓库、没有本地改动和多余文件」的目录。你的改动和其它文件不会被删。

退出码：取回有问题 2；--run 时就是 verify_symbols.py 的退出码（0 全通过 / 1 有未验证名 / 2 环境问题），
之后 R16 自检不过也算 1（--json 时不跑自检，输出保持纯 JSON）。

连不上 GitHub（连接被重置、连不上 443 这类瞬时断连）：取回、检出、单文件下载各自自动重试，
两次之间等 RETRY_DELAYS 里写的秒数；连续 DOWN_STREAK 棵树都因断连失败就先停下来，
已取到的树下次不用重取。提交号写错、文件不存在这类错误重试没用，不重试。

换基线：用 git rev-parse HEAD 取 40 位提交号改 REFS 表，重跑 --run，
按结果修文档或 scripts/verify_symbols.toml，并把新基线的核对结果写进提交说明。
"""
import argparse
import base64
import dataclasses
import hashlib
import inspect
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
MARKER = "easyesp-ref.json"        # git 树的标记：.git/ 里
DOT_MARKER = ".easyesp-ref.json"   # 单文件目录的标记
MISSING = (" D", "D ")             # git status --porcelain：工作区缺文件（没取完）
SPARSE = ("S ", "S")               # git ls-files -t：skip-worktree，不在工作区里的索引项
HEX40 = frozenset("0123456789abcdef")
RETRY_DELAYS = (5, 15)       # 断连后每次重试前等几秒
DOWN_STREAK = 3              # 连续这么多棵树都因断连失败 → 先停，不再一棵棵白等
# 断连类报错的关键词（小写比较）：命中才重试。提交号不存在、404、证书问题这类重试没用，
# 所以 "unable to access"、"ssl" 这种一网打尽的词不收，只收具体的断连原因。
TRANSIENT = ("connection was reset", "connection reset by peer", "recv failure", "could not connect",
             "connection refused", "timed out", "rpc failed", "early eof", "expected flush", "transfer closed",
             "remote disconnected", "empty reply", "returned error: 5", "returned error: 429",
             "http error 5", "http error 429")


class RefError(Exception):
    """取回或校验失败（环境问题，exit 2）。transient=True 表示是断连类错误。"""

    def __init__(self, msg, transient=False):
        super().__init__(msg)
        self.transient = transient


@dataclasses.dataclass(frozen=True)
class Ref:
    name: str             # 标识（--only 用）
    url: str              # 仓库地址
    sha: str              # 钉死的提交号（40 位）
    role: str             # "idf" → verify_symbols --idf（判定基线）；"idf-also" → --idf-also（补核树）；
                          # "components" → --components；
                          # "submodule" → 在 idf 目录里面，随 idf 一起索引，不单独传
    patterns: tuple = ()  # git 树：非 cone 稀疏检出规则；空 = 整树检出
    tag: str = ""         # git 树：顺带取这个 tag，让 git describe 报出版本号
    sub: str = ""         # 存放位置（相对 --dest，/ 分隔）；不填就是名字
    path: str = ""        # 单文件模式（填了就不建 git 树）：仓库内路径
    blob: str = ""        # 单文件模式：该文件的 git blob 指纹（40 位），取回后校验内容
    timeout: int = 600    # 取回、检出这两步的超时秒数
    note: str = ""

    @property
    def where(self):
        return self.sub or self.name


REFS = [
    Ref("esp-idf", "https://github.com/espressif/esp-idf.git",
        "c8fc5f643b7a7b0d3b182d3df610844e3dc9bd74", "idf",
        patterns=("/components/**/*.h", "/components/**/Kconfig*", "/Kconfig", "/sdkconfig.rename"),
        tag="v5.3.1", timeout=900,
        note="ESP-IDF v5.3.1，判定基线，与 build.yml 的编译镜像同版本"),
    # esp-idf 的 NimBLE 和 esp-mqtt 不在主仓库里，是两个子模块；提交号就是 esp-idf 那一版登记的值
    Ref("esp-nimble", "https://github.com/espressif/esp-nimble.git",
        "2cf7edde63866f5663bbcdfb8776cf29c0809456", "submodule", sub="esp-idf/components/bt/host/nimble/nimble",
        note="esp-idf v5.3.1 的子模块 components/bt/host/nimble/nimble"),
    Ref("esp-mqtt", "https://github.com/espressif/esp-mqtt.git",
        "aa6f889fb4f6f743b3a550aa587713aabbdca1fc", "submodule", sub="esp-idf/components/mqtt/esp-mqtt",
        note="esp-idf v5.3.1 的子模块 components/mqtt/esp-mqtt"),
    # 6.x 迁移对照文档（idf-migration-v6.md 等）同时引用两版的名字：基线里核不上的，在这棵树里
    # 能核上也算通过。与 build.yml 的 idf-v6 编译镜像同版本
    Ref("esp-idf-v6", "https://github.com/espressif/esp-idf.git",
        "051e4c4eb20346e043cdd47bc388fde75ff8af63", "idf-also",
        patterns=("/components/**/*.h", "/components/**/Kconfig*", "/Kconfig", "/sdkconfig.rename"),
        tag="v6.1.1", timeout=900,
        note="ESP-IDF v6.1.1 补核树，与 build.yml 的 idf-v6 编译镜像同版本"),
    Ref("esp32-camera", "https://github.com/espressif/esp32-camera.git",
        "823cf9d4056e47a926a095d9f7a3a250a9ee99cd", "components", patterns=("*.h", "Kconfig*"),
        note="摄像头驱动 esp_camera_*、CONFIG_CAMERA_*、CONFIG_SCCB_*：idf-camera-driver.md 等引用"),
    Ref("esp-sr", "https://github.com/espressif/esp-sr.git",
        "a6fdbac383df5ebddb4c8bb77210077fac121ea4", "components", patterns=("*.h", "Kconfig*"),
        note="语音识别 esp_afe_*、esp_srmodel_*、esp_wn_*：voice-assistant-xiaozhi.md 等引用"),
    Ref("esp-matter", "https://github.com/espressif/esp-matter.git",
        "5c437eb32e7b2df832ddf4f8ab8a7925fbaa6807", "components", patterns=("Kconfig*",),
        note="Matter 封装层的 Kconfig（CONFIG_ESP_MATTER_* 等）：matter-thread.md 引用；只取 Kconfig，"
             "esp_matter_* 的 API 名走豁免表"),
    Ref("esp-iot-solution", "https://github.com/espressif/esp-iot-solution.git",
        "df71da43112385f7d8ca3d2b98daa361a0e96efd", "components",
        patterns=("components/usb/**/*.h", "components/usb/**/Kconfig*"),
        note="USB 主机组件 usb_host_*：usb-otg-tinyusb.md 引用"),
    Ref("esp-usb", "https://github.com/espressif/esp-usb.git",
        "d83bd16c3561d98120f0e1fe5ee80d880bbffa46", "components",
        patterns=("*.h", "Kconfig*"),
        note="esp_tinyusb 组件 tinyusb_*、CONFIG_TINYUSB_*：usb-otg-tinyusb.md 引用"),
    Ref("esp_secure_cert_mgr", "https://github.com/espressif/esp_secure_cert_mgr.git",
        "bdee0d797693f90fbb5d30c2c6c3fbabdc057dad", "components", patterns=("*.h", "Kconfig*"),
        note="出厂预配证书 esp_secure_cert_*：secure-boot-flash-encryption.md 引用"),
    # connectedhomeip 仓库很大，整树拉取不划算：只取核对要用的这一个文件，并校验内容指纹
    Ref("chip", "https://github.com/project-chip/connectedhomeip.git",
        "99a81bd32986c5292b0b1c9245c8e247c2ad717d", "components",
        path="config/esp32/components/chip/Kconfig",
        note="Matter SDK 的芯片级 Kconfig（CONFIG_ENABLE_CHIP_SHELL 等）：matter-thread.md、console-repl.md 引用",
        blob="ff5f8f3b3b31154280d055a24a801adbed657195"),
]


def ref_path(ref, dest):
    return os.path.join(dest, *ref.where.split("/"))


def children(ref):
    """钉在 ref 目录里面的树（esp-idf 的两个子模块），按 REFS 表的顺序。"""
    return [r for r in REFS if r is not ref and r.where.startswith(ref.where + "/")]


# ---------- 通用 ----------
def blob_sha(data):
    """git 对文件内容的指纹（git hash-object 的结果）。"""
    h = hashlib.sha1()
    h.update(b"blob %d\0" % len(data))
    h.update(data)
    return h.hexdigest()


def norm_url(url):
    """比较两个地址是不是同一个仓库：github.com 的各种写法（HTTPS / SSH / 带用户名）算同一个，
    其它地址忽略协议、用户名、大小写、结尾的 / 和 .git。"""
    u = (url or "").strip().rstrip("/")
    m = re.match(r"^(?:git@github\.com:|[a-z+]+://(?:[^@/]+@)?github\.com/)(.*)$", u, re.I)
    if m:
        u = "github.com/" + m.group(1)
    else:
        u = re.sub(r"^[a-z+]+://", "", u, flags=re.I)        # 去掉协议
        u = re.sub(r"^([^/:]+)@([^/:]+):", r"\2/", u)        # git@主机:路径 → 主机/路径
        u = re.sub(r"^[^/:]+@", "", u)                       # 去掉用户名
    if u.lower().endswith(".git"):
        u = u[:-4]
    return u.casefold()


def github_repo(url):
    """github.com 地址 → "owner/repo"；不是 github.com → None。"""
    u = norm_url(url)
    if u.startswith("github.com/"):
        repo = u[len("github.com/"):]
        return repo if "/" in repo else None
    return None


def default_dest():
    return os.path.join(tempfile.gettempdir(), "easyesp-refs")


def find_git():
    g = shutil.which("git")
    if g:
        return g
    for cand in (r"C:\Program Files\Git\cmd\git.exe", r"C:\Program Files (x86)\Git\cmd\git.exe",
                 "/usr/bin/git", "/usr/local/bin/git"):
        if os.path.isfile(cand):
            return cand
    return None


def run_git(git, cwd, *args, timeout=120):
    """跑一条 git 命令，失败抛 RefError（带 stderr 末尾几行）。"""
    try:
        r = subprocess.run([git, "-C", cwd, *args], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout,
                           env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
    except subprocess.TimeoutExpired:
        raise RefError("git %s 超过 %d 秒没返回（网络慢？加大 REFS 里的 timeout 或重试）" % (args[0], timeout))
    except OSError as e:
        raise RefError("跑不了 git（%s）：%s" % (git, e))
    if r.returncode != 0:
        tail = [l for l in (r.stderr or r.stdout).strip().splitlines() if "hint:" not in l]
        raise RefError("git %s 失败：%s" % (args[0], " | ".join(tail[-3:]) or "退出码 %d" % r.returncode),
                       is_transient(" | ".join(tail)))
    return r.stdout


def git_output(git, cwd, *args):
    """同 run_git，但失败返回空串（用来「问一下」而不是「必须成功」）。"""
    try:
        return run_git(git, cwd, *args)
    except RefError:
        return ""


def is_transient(text):
    """报错文字是不是断连类（连接被重置、连不上、超时、上游 5xx）。"""
    t = str(text).lower()
    return any(k in t for k in TRANSIENT)


def with_retry(what, action, delays=None):
    """action() 抛的是断连类错误才重试；其它错误（提交号不存在、404）重试没用，直接抛。"""
    delays = RETRY_DELAYS if delays is None else delays
    for attempt, wait in enumerate((0,) + tuple(delays)):
        if wait:
            sys.stderr.write("  %s 断连，%d 秒后重试（第 %d/%d 次）\n" % (what, wait, attempt, len(delays)))
            time.sleep(wait)
        try:
            return action()
        except Exception as e:
            if not getattr(e, "transient", False) or attempt >= len(delays):
                raise


def is_hex40(s):
    return len(s) == 40 and set(s.lower()) <= HEX40


# ---------- 判断已有目录 ----------
def tree_state(git, path):
    """目录不是 git 仓库 → None；否则 {"head", "origin", "status"}（status = git status --porcelain 的行）。

    只认目录里自己的 .git：目录在别的仓库里面不算，免得把外层仓库的提交号当成本目录的。
    """
    if not os.path.exists(os.path.join(path, ".git")):
        return None
    if not git_output(git, path, "rev-parse", "--git-dir").strip():
        return None
    return {
        "head": git_output(git, path, "rev-parse", "HEAD").strip(),
        "origin": git_output(git, path, "remote", "get-url", "origin").strip(),
        "status": [l for l in git_output(git, path, "status", "--porcelain").splitlines() if l.strip()],
    }


def child_paths(ref):
    """钉在 ref 目录里面的子模块树的相对路径（/ 分隔，和 git 报的写法一样）。"""
    return {r.where[len(ref.where) + 1:] for r in children(ref)}


def own_status(ref, st):
    """父目录的 status 里去掉子模块树那几行：子模块树由它自己那一项负责检查。"""
    kids = child_paths(ref)
    return [l for l in st["status"] if l[3:].strip().strip('"').rstrip("/") not in kids]


def marker_path(ref, path):
    return os.path.join(path, DOT_MARKER) if ref.path else os.path.join(path, ".git", MARKER)


def owned(ref, path):
    """这个目录是不是本脚本取的。"""
    try:
        with open(marker_path(ref, path), encoding="utf-8") as f:
            return json.load(f).get("name") == ref.name
    except (OSError, ValueError, AttributeError):
        return False


def write_marker(ref, path):
    os.makedirs(os.path.dirname(marker_path(ref, path)), exist_ok=True)
    with open(marker_path(ref, path), "w", encoding="utf-8") as f:
        json.dump({"name": ref.name, "url": ref.url, "sha": ref.sha, "patterns": list(ref.patterns)}, f)


def same_patterns(ref, path):
    """目录里的检出规则和 REFS 表一致吗？只对本脚本取的目录有意义（别的目录没有标记）。"""
    try:
        with open(marker_path(ref, path), encoding="utf-8") as f:
            return tuple(json.load(f).get("patterns") or ()) == ref.patterns
    except (OSError, ValueError, AttributeError, TypeError):
        return False


def _force_writable(func, target, _exc):
    """Windows 上 git 的 pack 文件是只读的，rmtree 前要先放开。"""
    try:
        os.chmod(target, stat.S_IWRITE)
    except OSError:
        pass
    func(target)


def remove_tree(path):
    kw = "onexc" if "onexc" in inspect.signature(shutil.rmtree).parameters else "onerror"
    shutil.rmtree(path, **{kw: _force_writable})


def child_problem(ref, dest, git):
    """父目录里有没有不能跟着一起删的子模块树：删父目录会把它们一起删掉。没问题返回空串。"""
    for kid in children(ref):
        p = ref_path(kid, dest)
        if not os.path.exists(p):
            continue
        st = tree_state(git, p)
        if not st or st["head"] != kid.sha or st["status"]:
            return "%s 里的子模块树 %s 不完整或有过改动" % (ref.where, kid.name)
    return ""


def can_remove(ref, path, st, mine, force, problem=""):
    """(能不能删, 不能删的原因)。宁可让用户手动删，也不碰可能装着他东西的目录。

    前三条加 --force 也不删；后两条是「不是本脚本取的」的保护，--force 可以越过。
    """
    if st is None:
        return False, "%s 不是 git 仓库，不敢删（怕误删你自己的目录），请手动处理" % path
    if norm_url(st["origin"]) != norm_url(ref.url):
        return False, "%s 的 origin 是 %s，不是 %s，不敢删" % (path, st["origin"] or "（空）", ref.url)
    mine_changed = [l for l in own_status(ref, st) if l[:2] not in MISSING]
    if mine_changed:
        return False, ("%s 里有本地改动或多余文件（%d 处，如「%s」），不敢删；确认不要请手动删除"
                       % (path, len(mine_changed), mine_changed[0][3:]))
    if problem and not force:
        return False, "%s，不敢删它的上层目录；确认不要后加 --force" % problem
    if not mine and not force:
        return False, ("%s 不是本脚本取的（提交号 %s），与钉死的 %s 不符或缺文件；确认不要后加 --force"
                       % (path, st["head"][:7] or "（空）", ref.sha[:7]))
    return True, ""


# ---------- git 树 ----------
def worktree_files(git, path, skip=()):
    """真正在工作区里的文件数：带 skip-worktree 的索引项不算，子模块目录（gitlink）也不算。"""
    return sum(1 for l in run_git(git, path, "ls-files", "-t").splitlines()
               if not l.startswith(SPARSE) and l[2:].strip().strip('"') not in skip)


def ensure_tree(ref, path, force=False, git=None, dest=None):
    """返回 (状态, 说明)。状态：跳过 / 取回。"""
    git = git or find_git()
    if not git:
        raise RefError("找不到 git（PATH 里没有，常见安装位置也没有）")
    if os.path.isdir(path):
        st = tree_state(git, path)
        if st and st["head"] == ref.sha and not own_status(ref, st):
            # 不是本脚本取的目录看不出当初的检出规则，提交号对、工作区干净就用；
            # 自己取的还要求检出规则没改过，否则核的是改规则之前的文件集
            if not owned(ref, path) or same_patterns(ref, path):
                return "跳过", "已是 %s，%d 个文件在位" % (ref.sha[:7], worktree_files(git, path, child_paths(ref)))
        ok, why = can_remove(ref, path, st, owned(ref, path), force, child_problem(ref, dest, git))
        if not ok:
            raise RefError(why)
        remove_tree(path)

    # 先留标记再动手：中途断了，下次知道这是本脚本的半成品，可以直接重取
    write_marker(ref, path)
    run_git(git, path, "init", "-q")
    run_git(git, path, "remote", "add", "origin", ref.url)
    run_git(git, path, "config", "core.autocrlf", "false")     # 与上游逐字节一致
    run_git(git, path, "config", "core.longpaths", "true")     # Windows：深层目录不受 260 字符限制
    if ref.patterns:
        run_git(git, path, "config", "core.sparseCheckout", "true")
        run_git(git, path, "config", "core.sparseCheckoutCone", "false")
        os.makedirs(os.path.join(path, ".git", "info"), exist_ok=True)
        with open(os.path.join(path, ".git", "info", "sparse-checkout"), "w", encoding="utf-8", newline="\n") as f:
            f.write("".join(p + "\n" for p in ref.patterns))

    # 稀疏检出只要一小部分文件：先不取文件内容，检出时再按需取；整树检出就直接全取
    what = "refs/tags/%s:refs/tags/%s" % (ref.tag, ref.tag) if ref.tag else ref.sha
    # 取回和检出都可能被断连打断（检出时才按需取文件内容）；已取到的对象留在 .git 里，重试接着取
    with_retry("git fetch", lambda: run_git(git, path, "fetch", "-q", "--depth", "1",
                                          *(["--filter=blob:none"] if ref.patterns else []),
                                          "origin", what, timeout=ref.timeout))
    with_retry("git checkout", lambda: run_git(git, path, "checkout", "-q", "FETCH_HEAD", timeout=ref.timeout))
    st = tree_state(git, path)
    if not st or st["head"] != ref.sha:
        raise RefError("%s 检出后 HEAD 是 %s，与钉死的 %s 不符"
                       % (path, st["head"][:7] if st else "?", ref.sha[:7]))
    left = own_status(ref, st)
    if left:
        raise RefError("%s 检出后工作区不干净（%d 处，如「%s」），多半是磁盘或网络问题，重跑即可"
                       % (path, len(left), left[0][3:]))
    return "取回", "%s，%d 个文件%s" % (ref.sha[:7], worktree_files(git, path, child_paths(ref)),
                                   "（%s）" % ref.tag if ref.tag else "")


# ---------- 单文件 ----------
def http_get(url, timeout=60):
    def once():
        req = urllib.request.Request(url, headers={"User-Agent": "easyesp-fetch-verify-refs",
                                                   "Accept": "application/vnd.github+json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:        # URLError / HTTPError / socket.timeout：断连类的才标成可重试
            raise RefError("%s: %s" % (type(e).__name__, e), is_transient(e))

    return with_retry(url, once)


def download_file(ref, get=None):
    """先走原始地址，不通再退到 GitHub API。"""
    get = get or http_get
    repo = github_repo(ref.url)
    if not repo:
        raise RefError("单文件模式只支持 github.com 地址：%s" % ref.url)
    raw = "https://raw.githubusercontent.com/%s/%s/%s" % (repo, ref.sha, urllib.parse.quote(ref.path))
    try:
        return get(raw)
    except Exception as e:
        first = e      # 原始地址不通（有的网络环境不通）时退到 API
    api = "https://api.github.com/repos/%s/contents/%s?ref=%s" % (repo, urllib.parse.quote(ref.path), ref.sha)
    try:
        doc = json.loads(get(api).decode("utf-8"))
        if doc.get("encoding") != "base64" or not doc.get("content"):
            raise ValueError("响应里没有文件内容（%s）" % (doc.get("message") or "文件超过 1 MB"))
        return base64.b64decode(doc["content"])
    except Exception as e:
        raise RefError("%s 取不回：原始地址 %s；API %s" % (ref.path, first, e))


def ensure_file(ref, path, force=False, get=None):
    """返回 (状态, 说明)。只覆写那一个文件，不删目录里的任何东西。"""
    target = os.path.join(path, ref.path)
    try:
        with open(target, "rb") as f:
            cur = f.read()
    except OSError:
        cur = None
    if cur is not None and ref.blob and blob_sha(cur) == ref.blob:
        return "跳过", "%s 已在位，指纹一致（%s）" % (ref.path, ref.sha[:7])
    if cur is not None and not owned(ref, path) and not force:
        raise RefError("%s 已存在但与钉死的指纹不符，且不是本脚本取的；确认不要后加 --force" % target)
    data = download_file(ref, get)
    if ref.blob and blob_sha(data) != ref.blob:
        raise RefError("%s 取回的内容指纹不符：期望 %s，实际 %s" % (ref.path, ref.blob[:7], blob_sha(data)[:7]))
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target + ".part", "wb") as f:
        f.write(data)
    os.replace(target + ".part", target)
    write_marker(ref, path)
    return "替换" if cur is not None else "取回", "%s（%s，%d 字节）" % (ref.path, ref.sha[:7], len(data))


def ensure(ref, dest, force=False, git=None, get=None):
    path = ref_path(ref, dest)
    if ref.path:
        return ensure_file(ref, path, force, get)
    return ensure_tree(ref, path, force, git, dest)


# ---------- 命令行 ----------
def select_refs(only=None):
    """要取哪几项，按 REFS 表的顺序。选了 esp-idf 就连它里面的两棵子模块树一起取。"""
    if not only:
        return list(REFS)
    by = {r.name: r for r in REFS}
    miss = [n for n in only if n not in by]
    if miss:
        raise RefError("REFS 表里没有：%s（可选：%s）" % (", ".join(miss), ", ".join(by)))
    picked = [by[n] for n in only]
    return [r for r in REFS
            if r in picked or any(r.where.startswith(p.where + "/") for p in picked)]


def build_argv(refs, dest):
    """verify_symbols.py 的参数：REFS 的顺序就是参数顺序，第一份 --idf 是判定基线。"""
    argv = []
    for r in refs:
        if r.role == "submodule":
            continue      # 在 esp-idf 目录里面，随它一起索引
        argv += [{"idf": "--idf", "idf-also": "--idf-also"}.get(r.role, "--components"), ref_path(r, dest)]
    return argv


def verify_command(refs, dest):
    parts = ["python", "scripts/verify_symbols.py"]
    for a in build_argv(refs, dest):
        parts.append('"%s"' % a if " " in a else a)
    return " ".join(parts)


R16_TEST = os.path.join(os.path.dirname(HERE), "tests", "test_r16_against_tree.py")


def run_r16_selfcheck(argv):
    """用 verify_symbols 参数里 --idf-also 那棵 6.x 树复核检查器的 R16 表（见文件头的「R16 自检」）。
    没有这棵树、或测试文件不在时不跑，返回 0；跑了就是 0 / 1。"""
    v6 = [argv[i + 1] for i, a in enumerate(argv) if a == "--idf-also"]
    if not v6 or not os.path.isfile(R16_TEST):
        return 0
    print("\n== 检查器 R16 表对照 6.x 源码树自检 ==")
    # 子进程的输出接过来再打印：Windows 上管道默认不是 UTF-8，显式让子进程按 UTF-8 写
    r = subprocess.run([sys.executable, R16_TEST, "--idf", v6[0]], capture_output=True,
                       text=True, encoding="utf-8", errors="replace",
                       env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    sys.stdout.write(r.stdout)
    sys.stderr.write(r.stderr)
    rc = r.returncode
    if rc:
        print("R16 表和 6.x 源码树对不上：按源码树改 scripts/validate_esp_generated.py 的 R16 表，别改测试")
    return 1 if rc else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="按固定提交号取回 verify_symbols.py 用的参考源码树")
    ap.add_argument("--dest", default=default_dest(), help="存放目录（默认系统临时目录下的 easyesp-refs/）")
    ap.add_argument("--only", nargs="+", metavar="NAME", help="只取指定的树（名字见 REFS 表）")
    ap.add_argument("--force", action="store_true", help="不是本脚本取的旧目录，确认不要后删了重取")
    ap.add_argument("--run", action="store_true", help="取完直接跑 scripts/verify_symbols.py")
    ap.add_argument("--json", action="store_true", help="只输出核对结果的 JSON")
    args = ap.parse_args(argv)
    quiet = args.json
    try:
        refs = select_refs(args.only)
        if args.run and [r.name for r in refs] != [r.name for r in REFS]:
            raise RefError("--run 要核对全部参考树，不能和 --only 同用")
    except RefError as e:
        if not quiet:
            sys.stderr.write("取回失败：%s\n" % e)
        return 2

    git = find_git()
    bad = 0
    streak = 0        # 连续因断连失败的树数
    for ref in refs:
        if not quiet:
            sys.stdout.write("正在取 %-20s %s %s\n" % (ref.name, ref.sha[:7], ref.note))
            sys.stdout.flush()
        t0 = time.perf_counter()
        try:
            status, msg = ensure(ref, args.dest, args.force, git)
        except RefError as e:
            bad += 1
            streak = streak + 1 if e.transient else 0
            if not quiet:
                sys.stderr.write("[失败] %s：%s\n" % (ref.name, e))
            if streak >= DOWN_STREAK:
                if not quiet:
                    sys.stderr.write("连续 %d 棵树都因断连失败，先停在这里：网络恢复后重跑，"
                                     "已取到的树不会重取\n" % streak)
                break
            continue
        streak = 0
        if not quiet:
            print("[%s] %s：%s（%.1f 秒）" % (status, ref.name, msg, time.perf_counter() - t0))
    if bad:
        if not quiet:
            sys.stderr.write("取回结果：%d 棵树没取到，核对没跑\n" % bad)
        return 2

    if not quiet:
        print("核对命令：" + verify_command(refs, args.dest))
    if args.run:
        sys.path.insert(0, HERE)
        import verify_symbols
        argv = build_argv(refs, args.dest)
        rc = verify_symbols.main(argv + (["--json"] if args.json else []))
        if args.json:
            return rc          # JSON 输出里不夹自检的文字
        return max(rc, run_r16_selfcheck(argv))
    return 0


if __name__ == "__main__":
    sys.exit(main())
