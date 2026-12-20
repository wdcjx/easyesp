#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fetch_verify_refs.py 的单测：不联网，git 树用临时目录里的本地仓库充当上游。

跑法：python tests/test_fetch_verify_refs.py
覆盖：REFS 表自检、--only 的选取、核对命令行、单文件模式（假下载函数）、
git 树的取回 / 跳过 / 换基线 / 改检出规则重取 / 缺文件重取 / 本地改动不删 / 外来目录不删、
子模块树（父目录与嵌套树）、--run 之后的 R16 自检。找不到 git 时，用到 git 的用例跳过。
"""
import base64
import contextlib
import dataclasses
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)
import fetch_verify_refs as fr  # noqa: E402  scripts/ 不是包，按路径导入

fr.RETRY_DELAYS = ()     # 单测里不为重试等待；要验证重试的用例自己改成 (0, 0)

GIT = fr.find_git()
# 搭测试仓库用的环境：不读用户的全局 / 系统配置，提交人固定，不弹任何提示
CLEAN_ENV = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull,
                 GIT_TERMINAL_PROMPT="0", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
                 GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com")
SHA = "99a81bd32986c5292b0b1c9245c8e247c2ad717d"
OTHER_SHA = "c8fc5f643b7a7b0d3b182d3df610844e3dc9bd74"


def sh_git(cwd, *args):
    r = subprocess.run([GIT, "-C", cwd, *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=CLEAN_ENV)
    if r.returncode != 0:
        raise AssertionError("git %s 失败：%s" % (" ".join(args), r.stderr.strip()))
    return r.stdout.rstrip()     # 不 strip：git status 的第一列可能是空格


def write(root, rel, text):
    path = os.path.join(root, rel.replace("/", os.sep))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return path


def file_url(path):
    """本地仓库 → file:// 地址（git 对 file:// 才认 --depth / --filter）。"""
    p = path.replace(os.sep, "/")
    return "file://" + (p if p.startswith("/") else "/" + p)


def make_origin(path, files, tag=None):
    """建一个本地仓库当上游，返回 HEAD 的 40 位提交号。"""
    os.makedirs(path)
    sh_git(path, "init", "-q")
    for rel, text in files.items():
        write(path, rel, text)
    sh_git(path, "add", "-A")
    sh_git(path, "commit", "-qm", "init")
    if tag:
        sh_git(path, "tag", tag)
    allow_wants(path)
    return sh_git(path, "rev-parse", "HEAD")


def allow_wants(path):
    """让这个仓库能按提交号被取、能只取目录不取内容（GitHub 上默认就允许）。"""
    sh_git(path, "config", "uploadpack.allowAnySHA1InWant", "true")
    sh_git(path, "config", "uploadpack.allowFilter", "true")


class TempDirCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="easyesp-refs-test-")
        self.addCleanup(fr.remove_tree, self.tmp)


# ---------- 不用 git ----------
class RefsTableTest(unittest.TestCase):
    def test_table_sane(self):
        names = [r.name for r in fr.REFS]
        wheres = [r.where for r in fr.REFS]
        idfs = [r for r in fr.REFS if r.role == "idf"]
        self.assertEqual(len(names), len(set(names)), "名字重复")
        self.assertEqual(len(wheres), len(set(wheres)), "存放位置重复")
        self.assertEqual(len(idfs), 1, "判定基线只能有一份")
        self.assertIs(fr.REFS[0], idfs[0], "esp-idf 必须排第一：第一份 --idf 是判定基线")
        also = [r for r in fr.REFS if r.role == "idf-also"]
        self.assertEqual([r.name for r in also], ["esp-idf-v6"], "补核树：ESP-IDF v6.1.1")
        self.assertNotEqual(also[0].sha, idfs[0].sha, "补核树得是另一个版本")
        self.assertEqual((also[0].url, also[0].patterns), (idfs[0].url, idfs[0].patterns),
                         "补核树核的是同一个仓库里同样的文件集")
        self.assertLess(fr.REFS.index(idfs[0]), fr.REFS.index(also[0]), "基线在前")
        for r in idfs + also:
            # 芯片选择（IDF_TARGET_ESP32）与编译器选项（COMPILER_*）定义在仓库根目录的 Kconfig 里
            self.assertEqual(r.patterns, ("/components/**/*.h", "/components/**/Kconfig*",
                                          "/Kconfig", "/sdkconfig.rename"),
                             "头文件 + Kconfig + 根目录的 Kconfig（IDF_TARGET_*、COMPILER_*）+ sdkconfig.rename")
        for r in fr.REFS:
            with self.subTest(ref=r.name):
                self.assertTrue(fr.is_hex40(r.sha), "提交号不是 40 位小写十六进制")
                self.assertEqual(r.sha, r.sha.lower())
                self.assertTrue(r.url.startswith("https://github.com/") and r.url.endswith(".git"), r.url)
                self.assertIn(r.role, ("idf", "idf-also", "components", "submodule"))
                self.assertFalse(r.where.startswith("/") or "\\" in r.where or ".." in r.where.split("/"))
                if r.role == "submodule":
                    self.assertTrue(r.where.startswith(idfs[0].where + "/"), "子模块树必须放在 esp-idf 目录里面")
                    self.assertEqual(r.patterns, (), "子模块整树检出")
                elif r.role in ("idf", "idf-also"):
                    self.assertFalse(r.where.startswith(idfs[0].where + "/"), "esp-idf 整树不能嵌在另一棵里")
                if r.path:      # 单文件模式
                    self.assertTrue(fr.is_hex40(r.blob), "单文件模式必须有 blob 指纹")
                    self.assertEqual(r.patterns, ())
                elif r.role != "submodule":
                    self.assertTrue(r.patterns, "普通参考树都是稀疏检出")

    def test_submodule_paths_are_idf_gitlinks(self):
        """两棵子模块树的位置就是 esp-idf v5.3.1 登记的两个 gitlink 路径。"""
        subs = {r.where[len("esp-idf/"):] for r in fr.REFS if r.role == "submodule"}
        self.assertEqual(subs, {"components/bt/host/nimble/nimble", "components/mqtt/esp-mqtt"})

    def test_where_defaults_to_name(self):
        r = fr.Ref("a", "u", SHA, "components")
        self.assertEqual(r.where, "a")
        self.assertEqual(fr.ref_path(r, os.path.join("D:/", "refs")),
                         os.path.join("D:/", "refs", "a"))

    def test_select_refs(self):
        self.assertEqual(fr.select_refs(), list(fr.REFS))
        self.assertEqual(fr.select_refs(["esp32-camera", "chip"]),
                         [r for r in fr.REFS if r.name in ("esp32-camera", "chip")])
        self.assertEqual([r.name for r in fr.select_refs(["esp-idf"])],
                         ["esp-idf", "esp-nimble", "esp-mqtt"], "选 esp-idf 要连子模块树一起取")
        self.assertEqual([r.name for r in fr.select_refs(["esp-mqtt"])], ["esp-mqtt"])
        self.assertEqual([r.name for r in fr.select_refs(["esp-idf-v6"])], ["esp-idf-v6"])
        with self.assertRaises(fr.RefError):
            fr.select_refs(["nope"])

    def test_build_argv(self):
        dest = os.path.join("D:/", "refs")
        argv = fr.build_argv(fr.REFS, dest)
        self.assertEqual(argv[:2], ["--idf", os.path.join(dest, "esp-idf")])
        self.assertEqual(argv[2:4], ["--idf-also", os.path.join(dest, "esp-idf-v6")])
        self.assertEqual(argv[4::2], ["--components"] * (len(argv) // 2 - 2), "其余全是 --components")
        self.assertEqual(len(argv), 2 * len([r for r in fr.REFS if r.role != "submodule"]),
                         "子模块树在 esp-idf 目录里面，不单独传")
        self.assertEqual([os.path.basename(p) for p in argv[5::2]],
                         [r.name for r in fr.REFS if r.role == "components"])

    def test_verify_command_quotes_spaces(self):
        dest = os.path.join("D:/", "my refs")
        cmd = fr.verify_command(fr.REFS[:1], dest)
        self.assertEqual(cmd, 'python scripts/verify_symbols.py --idf "%s"' % os.path.join(dest, "esp-idf"))
        self.assertEqual(fr.verify_command(fr.REFS[:1], "D:/refs"),
                         "python scripts/verify_symbols.py --idf %s" % os.path.join("D:/refs", "esp-idf"))

    def test_blob_sha(self):
        self.assertEqual(fr.blob_sha(b""), "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391")
        self.assertEqual(fr.blob_sha(b"hello\n"), "ce013625030ba8dba906f756967f9e9ca394464a")
        self.assertEqual(fr.blob_sha(b"hello\r\n"), "ef0493b275aa2080237f676d2ef6559246f56636")

    def test_norm_url_and_github_repo(self):
        for a, b in (("https://github.com/espressif/esp-idf.git", "https://GitHub.com/espressif/esp-idf/"),
                     ("git@github.com:espressif/esp-idf.git", "https://github.com/espressif/esp-idf")):
            with self.subTest(a=a):
                self.assertEqual(fr.norm_url(a), fr.norm_url(b))
        self.assertNotEqual(fr.norm_url(""), fr.norm_url("https://github.com/espressif/esp-idf"))
        self.assertEqual(fr.github_repo("https://github.com/espressif/esp-usb.git"), "espressif/esp-usb")
        self.assertIsNone(fr.github_repo("https://gitlab.com/espressif/esp-usb.git"))
        self.assertIsNone(fr.github_repo("https://github.com/esp-usb"))

    def test_main_rejects_bad_selection(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(fr.main(["--dest", "unused", "--only", "nope"]), 2)
        self.assertIn("REFS 表里没有：nope", err.getvalue())
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(fr.main(["--dest", "unused", "--only", "esp-idf", "--run"]), 2)
        self.assertIn("不能和 --only 同用", err.getvalue())

    def test_transient_classification(self):
        """断连类报错才重试；提交号不存在、404、超时上限这类重试没用。"""
        for msg in ("fatal: unable to access 'https://github.com/espressif/esp-nimble.git/': "
                    "Recv failure: Connection was reset",
                    "error: RPC failed; curl 56 Recv failure: Connection was reset | "
                    "fatal: expected flush after ref listing",
                    "fatal: unable to access 'https://github.com/espressif/esp32-camera.git/': "
                    "Failed to connect to github.com:443 after 21096 ms: Could not connect to server",
                    "HTTP Error 503: Service Unavailable", "<urlopen error timed out>"):
            with self.subTest(msg=msg):
                self.assertTrue(fr.is_transient(msg), msg)
        for msg in ("fatal: remote error: upload-pack: not our ref " + OTHER_SHA,
                    "HTTP Error 404: Not Found", "HTTP Error 403: Forbidden",
                    "git fetch 超过 600 秒没返回（网络慢？加大 REFS 里的 timeout 或重试）"):
            with self.subTest(msg=msg):
                self.assertFalse(fr.is_transient(msg), msg)

    def test_main_stops_after_network_outage(self):
        """连续 DOWN_STREAK 棵树都因断连失败就先停，不一棵棵白等；别的错误不触发早停。"""
        refs = [fr.Ref("r%d" % i, "https://github.com/x/y.git", SHA, "components") for i in range(5)]
        with mock.patch.object(fr, "REFS", refs), \
                mock.patch.object(fr, "ensure", side_effect=fr.RefError("连不上", transient=True)) as ens, \
                contextlib.redirect_stderr(io.StringIO()) as err, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(fr.main(["--dest", "unused"]), 2)
        self.assertEqual(ens.call_count, fr.DOWN_STREAK)
        self.assertIn("先停在这里", err.getvalue())
        with mock.patch.object(fr, "REFS", refs), \
                mock.patch.object(fr, "ensure", side_effect=fr.RefError("not our ref")) as ens, \
                contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(fr.main(["--dest", "unused"]), 2)
        self.assertEqual(ens.call_count, len(refs))


class HttpGetTest(unittest.TestCase):
    def test_retries_then_succeeds(self):
        """单文件下载被断连打断：重试一次，成功就返回内容。不联网（urlopen 换成假的）。"""
        class Resp:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self):
                return b"ok"

        calls = []

        def flaky(req, timeout):
            calls.append(req.full_url)
            if len(calls) == 1:
                raise OSError("<urlopen error [Errno 104] Connection reset by peer>")
            return Resp()

        with mock.patch.object(fr.urllib.request, "urlopen", flaky), \
                mock.patch.object(fr, "RETRY_DELAYS", (0, 0)), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(fr.http_get("https://example.invalid/x"), b"ok")
        self.assertEqual(len(calls), 2)
        # 404 不是断连：不重试
        calls[:] = []

        def missing(req, timeout):
            calls.append(1)
            raise OSError("HTTP Error 404: Not Found")

        with mock.patch.object(fr.urllib.request, "urlopen", missing), \
                contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(fr.RefError) as cm:
                fr.http_get("https://example.invalid/x")
        self.assertEqual((len(calls), cm.exception.transient), (1, False))


class EnsureFileTest(TempDirCase):
    CONTENT = b"config CHIP_DEVICE\n\tbool\n    default y\n"

    def setUp(self):
        super().setUp()
        self.dest = os.path.join(self.tmp, "refs")
        self.dir = os.path.join(self.dest, "chip")              # 标记和文件都放在 refs/chip/ 下面
        self.target = os.path.join(self.dir, "config", "esp32", "components", "chip", "Kconfig")
        self.ref = fr.Ref("chip", "https://github.com/project-chip/connectedhomeip.git", SHA, "components",
                          path="config/esp32/components/chip/Kconfig", blob=fr.blob_sha(self.CONTENT))

    def test_fetch_then_skip(self):
        get = mock.Mock(side_effect=lambda url: self.CONTENT)
        status, msg = fr.ensure(self.ref, self.dest, get=get)
        self.assertEqual((status, fr.owned(self.ref, self.dir)), ("取回", True))
        self.assertIn(SHA[:7], msg)
        self.assertIn("%d 字节" % len(self.CONTENT), msg)
        with open(self.target, "rb") as f:
            self.assertEqual(f.read(), self.CONTENT)
        self.assertIn("raw.githubusercontent.com/project-chip/connectedhomeip/%s/config/esp32/components/chip/Kconfig" % SHA,
                      get.call_args_list[0][0][0])
        get.reset_mock()
        self.assertEqual(fr.ensure(self.ref, self.dest, get=get)[0], "跳过")
        get.assert_not_called()

    def test_raw_down_falls_back_to_api(self):
        seen = []

        def get(url):
            seen.append(url)
            if url.startswith("https://raw."):
                raise OSError("raw 不通")
            return json.dumps({"encoding": "base64",
                               "content": base64.b64encode(self.CONTENT).decode("ascii")}).encode("ascii")

        self.assertEqual(fr.ensure(self.ref, self.dest, get=get)[0], "取回")
        self.assertEqual(len(seen), 2)
        self.assertTrue(seen[1].startswith("https://api.github.com/repos/project-chip/connectedhomeip/contents/"))
        self.assertIn("ref=" + SHA, seen[1])

    def test_bad_blob_is_not_written(self):
        ref = dataclasses.replace(self.ref, blob="0" * 40)
        with self.assertRaises(fr.RefError) as cm:
            fr.ensure(ref, self.dest, get=lambda url: self.CONTENT)
        self.assertIn("指纹不符", str(cm.exception))
        self.assertFalse(os.path.exists(self.target))
        self.assertFalse(os.path.exists(self.target + ".part"))
        self.assertFalse(os.path.exists(self.dir), "校验不过就什么都不留，连目录都不建")

    def test_api_without_content(self):
        doc = json.dumps({"message": "Not Found"}).encode("ascii")

        with self.assertRaises(fr.RefError) as cm:
            def get(url):
                if url.startswith("https://raw."):
                    raise OSError("raw 不通")
                return doc

            fr.ensure(self.ref, self.dest, get=get)
        self.assertIn("Not Found", str(cm.exception))
        self.assertIn("raw 不通", str(cm.exception))

    def test_foreign_file_needs_force(self):
        write(self.dir, "config/esp32/components/chip/Kconfig", "config OLD\n")
        get = mock.Mock(side_effect=lambda url: self.CONTENT)
        with self.assertRaises(fr.RefError) as cm:
            fr.ensure(self.ref, self.dest, get=get)
        self.assertIn("--force", str(cm.exception))
        get.assert_not_called()
        self.assertEqual(fr.ensure(self.ref, self.dest, force=True, get=get)[0], "替换")
        self.assertTrue(fr.owned(self.ref, self.dir))

    def test_our_wrong_file_is_replaced_without_force(self):
        """本脚本取的、指纹不符的文件：直接重取。"""
        write(self.dir, "config/esp32/components/chip/Kconfig", "config OLD\n")
        fr.write_marker(self.ref, self.dir)
        self.assertEqual(fr.ensure(self.ref, self.dest, get=lambda url: self.CONTENT)[0], "替换")


# ---------- git 树 ----------
@unittest.skipUnless(GIT, "找不到 git")
class EnsureTreeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="easyesp-refs-origin-")
        cls.origin = os.path.join(cls.tmp, "origin")
        cls.sha1 = make_origin(cls.origin, {"include/a.h": "int a(void);\n", "Kconfig": "config A\n\tbool\n",
                                            "src/a.c": "int unused;\n", "README.md": "# a\n"}, tag="v1")
        write(cls.origin, "include/b.h", "int b(void);\n")
        write(cls.origin, "include/a.h", "int a2(void);\n")
        sh_git(cls.origin, "add", "-A")
        sh_git(cls.origin, "commit", "-qm", "second")
        cls.sha2 = sh_git(cls.origin, "rev-parse", "HEAD")
        cls.url = file_url(cls.origin)

    @classmethod
    def tearDownClass(cls):
        fr.remove_tree(cls.tmp)

    def setUp(self):
        self.dest = os.path.join(self.tmp, "dest", self.id().rsplit(".", 1)[-1])
        os.makedirs(self.dest)

    def ref(self, sha=None, name="origin", **kw):
        kw.setdefault("patterns", ("*.h", "Kconfig*"))
        return fr.Ref(name, self.url, sha or self.sha1, "components", **kw)

    def head(self, path):
        return sh_git(path, "rev-parse", "HEAD")

    def worktree(self, path):
        return sorted(os.path.relpath(os.path.join(d, f), path).replace(os.sep, "/")
                      for d, _, fs in os.walk(path) for f in fs if ".git" not in d.split(os.sep))

    def test_fetch_sparse(self):
        path = os.path.join(self.dest, "origin")
        status, msg = fr.ensure(self.ref(), self.dest)
        self.assertEqual(status, "取回")
        self.assertIn(self.sha1[:7], msg)
        self.assertEqual(self.head(path), self.sha1)
        self.assertEqual(self.worktree(path), ["Kconfig", "include/a.h"], "只检出规则命中的文件")
        self.assertTrue(fr.owned(self.ref(), path))
        self.assertIn("2 个文件", msg)
        self.assertEqual(sh_git(path, "status", "--porcelain"), "")
        self.assertEqual(sh_git(path, "config", "--get", "core.autocrlf"), "false")

    def test_second_run_skips_without_fetch(self):
        self.assertEqual(fr.ensure(self.ref(), self.dest)[0], "取回")
        calls, real = [], fr.run_git

        def spy(git, cwd, *args, **kw):
            calls.append(args[0])
            return real(git, cwd, *args, **kw)

        with mock.patch.object(fr, "run_git", spy):
            status, msg = fr.ensure(self.ref(), self.dest)
        self.assertEqual(status, "跳过")
        self.assertIn("2 个文件在位", msg)
        self.assertNotIn("fetch", calls)
        self.assertNotIn("checkout", calls)

    def test_rebaseline_refetches(self):
        self.assertEqual(fr.ensure(self.ref(), self.dest)[0], "取回")
        status, msg = fr.ensure(self.ref(self.sha2), self.dest)
        path = os.path.join(self.dest, "origin")
        self.assertEqual((status, self.head(path)), ("取回", self.sha2))
        self.assertEqual(self.worktree(path), ["Kconfig", "include/a.h", "include/b.h"])
        self.assertIn("3 个文件", msg)

    def test_transient_fetch_error_is_retried(self):
        """取回时连接被重置：自动重试，第二次成功就算取回。"""
        real, fetches = fr.run_git, []

        def flaky(git, cwd, *args, **kw):
            if args[0] == "fetch":
                fetches.append(1)
                if len(fetches) == 1:
                    raise fr.RefError("git fetch 失败：fatal: unable to access 'x': Recv failure: "
                                      "Connection was reset", True)
            return real(git, cwd, *args, **kw)

        with mock.patch.object(fr, "run_git", flaky), mock.patch.object(fr, "RETRY_DELAYS", (0, 0)), \
                contextlib.redirect_stderr(io.StringIO()):
            status, msg = fr.ensure(self.ref(), self.dest)
        self.assertEqual((status, len(fetches)), ("取回", 2))
        self.assertIn("2 个文件", msg)

    def test_non_transient_fetch_error_not_retried(self):
        """提交号不存在：重试没用，只试一次，也不标成断连。"""
        real, fetches = fr.run_git, []

        def spy(git, cwd, *args, **kw):
            if args[0] == "fetch":
                fetches.append(1)
            return real(git, cwd, *args, **kw)

        with mock.patch.object(fr, "run_git", spy), mock.patch.object(fr, "RETRY_DELAYS", (0, 0)):
            with self.assertRaises(fr.RefError) as cm:
                fr.ensure(self.ref(OTHER_SHA), self.dest)
        self.assertEqual((len(fetches), cm.exception.transient), (1, False))

    def test_gives_up_after_retries(self):
        """一直是断连：重试完还是失败，照实报出来，并标成断连（main 据此早停）。"""
        calls = []

        def always_down(git, cwd, *args, **kw):
            calls.append(args[0])
            if args[0] == "fetch":
                raise fr.RefError("git fetch 失败：Could not connect to server", True)
            return ""

        sleeps = []
        # 等待时间照表里的来（5 秒、15 秒），只是不真等
        with mock.patch.object(fr, "run_git", always_down), mock.patch.object(fr, "RETRY_DELAYS", (5, 15)), \
                mock.patch.object(fr.time, "sleep", sleeps.append), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            with self.assertRaises(fr.RefError) as cm:
                fr.ensure(self.ref(), self.dest)
        self.assertEqual((calls.count("fetch"), cm.exception.transient, sleeps), (3, True, [5, 15]))
        self.assertEqual(err.getvalue().count("断连，"), 2)

    def test_run_git_flags_network_errors(self):
        """git 自己报的断连 → transient；普通失败 → 不是。不联网：让 git 原样打印这两种报错。"""
        alias = ["-c", "alias.down=!echo 'fatal: unable to access: Recv failure: "
                 "Connection was reset' >&2; exit 1", "down"]
        with self.assertRaises(fr.RefError) as cm:
            fr.run_git(GIT, self.origin, *alias)
        self.assertTrue(cm.exception.transient, cm.exception)
        # ^{commit}：光写 40 位提交号时 git 不查对象在不在，能原样回显
        with self.assertRaises(fr.RefError) as cm:
            fr.run_git(GIT, self.origin, "rev-parse", "--verify", OTHER_SHA + "^{commit}")
        self.assertFalse(cm.exception.transient, cm.exception)

    def test_changed_patterns_refetch(self):
        """REFS 表的检出规则改了：提交号没变也要重取，否则核的是改规则之前的文件集。"""
        self.assertEqual(fr.ensure(self.ref(), self.dest)[0], "取回")
        path = os.path.join(self.dest, "origin")
        wider = self.ref(patterns=("*.h", "Kconfig*", "*.md"))
        self.assertFalse(fr.same_patterns(wider, path), "目录里记的还是旧规则")
        status, msg = fr.ensure(wider, self.dest)
        self.assertEqual((status, self.head(path)), ("取回", self.sha1))
        self.assertEqual(self.worktree(path), ["Kconfig", "README.md", "include/a.h"])
        self.assertIn("3 个文件", msg)
        self.assertTrue(fr.same_patterns(wider, path))

    def test_marker_without_patterns_refetch(self):
        """老版本脚本写的标记里没有 patterns：看不出当初的检出规则，重取一次。"""
        self.assertEqual(fr.ensure(self.ref(), self.dest)[0], "取回")
        path = os.path.join(self.dest, "origin")
        marker = fr.marker_path(self.ref(), path)
        with open(marker, encoding="utf-8") as f:
            old = json.load(f)
        del old["patterns"]
        with open(marker, "w", encoding="utf-8") as f:
            json.dump(old, f)
        self.assertTrue(fr.owned(self.ref(), path))
        self.assertFalse(fr.same_patterns(self.ref(), path))
        self.assertEqual(fr.ensure(self.ref(), self.dest)[0], "取回")
        self.assertTrue(fr.same_patterns(self.ref(), path))

    def test_missing_file_is_refetched(self):
        self.assertEqual(fr.ensure(self.ref(), self.dest)[0], "取回")
        path = os.path.join(self.dest, "origin")
        os.remove(os.path.join(path, "include", "a.h"))
        self.assertEqual(sh_git(path, "status", "--porcelain"), " D include/a.h")
        self.assertEqual(fr.ensure(self.ref(), self.dest)[0], "取回")
        self.assertTrue(os.path.isfile(os.path.join(path, "include", "a.h")))

    def test_local_change_is_never_removed(self):
        path = os.path.join(self.dest, "origin")
        self.assertEqual(fr.ensure(self.ref(), self.dest)[0], "取回")
        header = os.path.join(path, "include", "a.h")
        with open(header, "a", encoding="utf-8") as f:
            f.write("int extra(void);\n")
        for force in (False, True):
            with self.subTest(force=force), self.assertRaises(fr.RefError) as cm:
                fr.ensure(self.ref(self.sha2), self.dest, force=force)
            self.assertIn("本地改动", str(cm.exception))
            self.assertEqual(self.head(path), self.sha1)
        with open(header, encoding="utf-8") as f:
            self.assertIn("int extra(void);", f.read())

    def test_untracked_file_is_kept(self):
        path = os.path.join(self.dest, "origin")
        self.assertEqual(fr.ensure(self.ref(), self.dest)[0], "取回")
        write(path, "notes.txt", "mine\n")
        for force in (False, True):
            with self.subTest(force=force), self.assertRaises(fr.RefError) as cm:
                fr.ensure(self.ref(self.sha2), self.dest, force=force)
            self.assertIn("多余文件", str(cm.exception))
        self.assertTrue(os.path.isfile(os.path.join(path, "notes.txt")))

    def test_foreign_tree_at_other_commit_needs_force(self):
        path = os.path.join(self.dest, "origin")
        sh_git(self.tmp, "clone", "-q", "--no-local", self.url, path)   # 没有 easyesp-ref.json
        self.assertEqual(self.head(path), self.sha2)
        with self.assertRaises(fr.RefError) as cm:
            fr.ensure(self.ref(), self.dest)
        self.assertIn("不是本脚本取的", str(cm.exception))
        self.assertIn(self.sha2[:7], str(cm.exception))
        self.assertEqual(self.head(path), self.sha2, "没加 --force 不能动")
        self.assertEqual(fr.ensure(self.ref(), self.dest, force=True)[0], "取回")
        self.assertEqual(self.head(path), self.sha1)
        self.assertTrue(fr.owned(self.ref(), path))

    def test_matching_foreign_tree_is_left_alone(self):
        """提交号一样、工作区干净的外来目录：直接用，不重取也不打标记。"""
        path = os.path.join(self.dest, "origin")
        sh_git(self.tmp, "clone", "-q", "--no-local", self.url, path)
        sh_git(path, "checkout", "-q", self.sha1)
        self.assertEqual(fr.ensure(self.ref(), self.dest)[0], "跳过")
        self.assertFalse(fr.owned(self.ref(), path))

    def test_foreign_origin_is_never_removed(self):
        path = os.path.join(self.dest, "origin")
        other = os.path.join(self.tmp, "other-origin")
        make_origin(other, {"o.h": "int o(void);\n"})
        sh_git(self.tmp, "clone", "-q", "--no-local", "--depth", "1", file_url(other), path)
        write(path, "notes.txt", "mine\n")
        for force in (False, True):
            with self.subTest(force=force), self.assertRaises(fr.RefError) as cm:
                fr.ensure(self.ref(), self.dest, force=force)
            self.assertIn("origin 是", str(cm.exception))
        self.assertTrue(os.path.isfile(os.path.join(path, "notes.txt")))

    def test_plain_directory_is_never_removed(self):
        path = os.path.join(self.dest, "origin")
        write(path, "keep.txt", "mine\n")
        for force in (False, True):
            with self.subTest(force=force), self.assertRaises(fr.RefError) as cm:
                fr.ensure(self.ref(), self.dest, force=force)
            self.assertIn("不是 git 仓库", str(cm.exception))
        self.assertTrue(os.path.isfile(os.path.join(path, "keep.txt")))

    def test_tag_is_fetched_and_described(self):
        path = os.path.join(self.dest, "origin")
        status, msg = fr.ensure(self.ref(tag="v1"), self.dest)
        self.assertEqual(status, "取回")
        self.assertIn("（v1）", msg)
        self.assertEqual(self.head(path), self.sha1)
        self.assertEqual(sh_git(path, "describe", "--tags", "--always"), "v1")

    def test_blob_sha_matches_git(self):
        """blob_sha 的算法和 git hash-object 一致。"""
        for i, data in enumerate((b"", b"hello\n", b"hello\r\n", "配置\n".encode("utf-8"))):
            with self.subTest(data=data):
                f = os.path.join(self.tmp, "blob%d.bin" % i)
                with open(f, "wb") as fh:
                    fh.write(data)
                self.assertEqual(fr.blob_sha(data), sh_git(self.tmp, "hash-object", "--no-filters", f))


@unittest.skipUnless(GIT, "找不到 git")
class SubmoduleTreeTest(unittest.TestCase):
    """父目录（esp-idf）里嵌着子模块树：和真实布局一样，父仓库登记一个 gitlink。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="easyesp-refs-sub-")
        self.addCleanup(fr.remove_tree, self.tmp)
        self.dest = os.path.join(self.tmp, "dest")
        sub_origin = os.path.join(self.tmp, "sub-origin")
        self.sub_sha = make_origin(sub_origin, {"x.h": "int x(void);\n", "x.c": "int x(void) { return 0; }\n"})
        sup = os.path.join(self.tmp, "sup-origin")
        os.makedirs(sup)
        sh_git(sup, "init", "-q")
        write(sup, "Kconfig", "config SUP\n\tbool\n")
        write(sup, "top.h", "int top(void);\n")
        sh_git(self.tmp, "clone", "-q", "--no-local", "--depth", "1", file_url(sub_origin),
               os.path.join(sup, "libs", "sub"))
        sh_git(sup, "add", "-A")
        sh_git(sup, "commit", "-qm", "init")
        allow_wants(sup)
        self.sup_sha1 = sh_git(sup, "rev-parse", "HEAD")
        write(sup, "top.h", "int top2(void);\n")
        sh_git(sup, "add", "-A")
        sh_git(sup, "commit", "-qm", "second")
        self.sup_sha2 = sh_git(sup, "rev-parse", "HEAD")
        self.sup = fr.Ref("sup", file_url(sup), self.sup_sha1, "idf", patterns=("*.h", "Kconfig*"))
        self.kid = fr.Ref("kid", file_url(sub_origin), self.sub_sha, "submodule", sub="sup/libs/sub")
        patcher = mock.patch.object(fr, "REFS", [self.sup, self.kid])
        patcher.start()
        self.addCleanup(patcher.stop)
        self.sup_path = os.path.join(self.dest, "sup")
        self.kid_path = os.path.join(self.dest, "sup", "libs", "sub")

    def fetch_both(self):
        self.assertEqual(fr.ensure(self.sup, self.dest)[0], "取回")
        self.assertEqual(fr.ensure(self.kid, self.dest)[0], "取回")

    def test_fetch_parent_then_child(self):
        self.fetch_both()
        self.assertEqual(sh_git(self.kid_path, "rev-parse", "HEAD"), self.sub_sha)
        self.assertTrue(os.path.isfile(os.path.join(self.kid_path, "x.h")))
        self.assertTrue(os.path.isfile(os.path.join(self.kid_path, "x.c")), "子模块整树检出")
        self.assertEqual(sh_git(self.sup_path, "status", "--porcelain"), "", "嵌套树就位后父目录是干净的")
        self.assertTrue(fr.ensure(self.sup, self.dest)[1].endswith("2 个文件在位"), "子模块目录不算父目录的文件")

    def test_parent_is_complete_before_child(self):
        """只取了父目录时它自己就是完整的；子模块目录由它自己那一项负责取。"""
        self.assertEqual(fr.ensure(self.sup, self.dest)[0], "取回")
        self.assertFalse(os.path.exists(self.kid_path), "父目录取回时不会凭空造出子模块目录")
        status, msg = fr.ensure(self.sup, self.dest)
        self.assertEqual(status, "跳过")
        self.assertTrue(msg.endswith("2 个文件在位"), msg)

    def test_both_skip_on_second_run(self):
        self.fetch_both()
        self.assertEqual(fr.ensure(self.sup, self.dest)[0], "跳过")
        self.assertEqual(fr.ensure(self.kid, self.dest)[0], "跳过")

    def test_only_parent_selects_child(self):
        self.assertEqual(fr.select_refs(["sup"]), [self.sup, self.kid])
        self.assertEqual(fr.build_argv([self.sup, self.kid], self.dest), ["--idf", self.sup_path])

    def test_child_at_other_commit_is_refetched(self):
        self.fetch_both()
        with open(os.path.join(self.kid_path, "x.c"), "a", encoding="utf-8") as f:
            f.write("int y(void) { return 1; }\n")
        sh_git(self.kid_path, "commit", "-qam", "local")
        self.assertNotEqual(sh_git(self.kid_path, "rev-parse", "HEAD"), self.sub_sha)
        self.assertEqual(fr.ensure(self.sup, self.dest)[0], "跳过", "子模块的提交号不算父目录的本地改动")
        self.assertEqual(fr.ensure(self.kid, self.dest)[0], "取回")
        self.assertEqual(sh_git(self.kid_path, "rev-parse", "HEAD"), self.sub_sha)

    def test_dirty_child_blocks_parent_removal(self):
        self.fetch_both()
        with open(os.path.join(self.kid_path, "x.c"), "a", encoding="utf-8") as f:
            f.write("// my note\n")
        rebased = dataclasses.replace(self.sup, sha=self.sup_sha2)
        with self.assertRaises(fr.RefError) as cm:
            fr.ensure(rebased, self.dest)
        self.assertIn("子模块树 kid", str(cm.exception))
        with open(os.path.join(self.kid_path, "x.c"), encoding="utf-8") as f:
            self.assertIn("// my note", f.read(), "没加 --force，上层目录和里面的改动都还在")
        self.assertEqual(fr.ensure(rebased, self.dest, force=True)[0], "取回")
        self.assertFalse(os.path.exists(self.kid_path), "重取父目录时，旧子模块目录跟着一起没了")
        self.assertEqual(fr.ensure(self.kid, self.dest)[0], "取回")
        self.assertEqual(sh_git(self.sup_path, "status", "--porcelain"), "")


# ---------- --run 之后的 R16 自检（不用 git，不联网） ----------
class R16SelfCheckTest(TempDirCase):
    def fake(self, code):
        """顶替 tests/test_r16_against_tree.py 的脚本：把收到的树路径打出来，按 code 退出。"""
        return write(self.tmp, "fake_r16.py",
                     "import sys\nsys.stdout.write('TREE=' + sys.argv[2] + '\\n')\nsys.exit(%d)\n" % code)

    def test_runs_against_the_v6_tree(self):
        out = io.StringIO()
        with mock.patch.object(fr, "R16_TEST", self.fake(0)), contextlib.redirect_stdout(out):
            rc = fr.run_r16_selfcheck(["--idf", "a", "--idf-also", "b", "--components", "c"])
        self.assertEqual(rc, 0)
        self.assertIn("TREE=b", out.getvalue())

    def test_tree_mismatch_is_a_failure(self):
        out = io.StringIO()
        with mock.patch.object(fr, "R16_TEST", self.fake(3)), contextlib.redirect_stdout(out):
            rc = fr.run_r16_selfcheck(["--idf", "a", "--idf-also", "b"])
        self.assertEqual(rc, 1)
        self.assertIn("别改测试", out.getvalue())

    def test_skipped_without_a_v6_tree(self):
        with mock.patch.object(fr.subprocess, "run", side_effect=AssertionError("不该起子进程")):
            self.assertEqual(fr.run_r16_selfcheck(["--idf", "a"]), 0)

    def test_skipped_when_the_test_file_is_missing(self):
        missing = os.path.join(self.tmp, "nope.py")
        with mock.patch.object(fr, "R16_TEST", missing), \
                mock.patch.object(fr.subprocess, "run", side_effect=AssertionError("不该起子进程")):
            self.assertEqual(fr.run_r16_selfcheck(["--idf", "a", "--idf-also", "b"]), 0)

    def run_main(self, code, *extra):
        """取回和符号核对都换成空的，只看 --run 之后的流程：返回 (退出码, 符号核对收到的参数, 输出)。"""
        argv_seen = []
        fake_vs = types.SimpleNamespace(main=lambda argv: argv_seen.append(list(argv)) or 0)
        out = io.StringIO()
        with mock.patch.object(fr, "ensure", return_value=("skip", "ok")), \
                mock.patch.object(fr, "find_git", return_value=None), \
                mock.patch.dict(sys.modules, {"verify_symbols": fake_vs}), \
                mock.patch.object(fr, "R16_TEST", self.fake(code)), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = fr.main(["--run", "--dest", self.tmp] + list(extra))
        return rc, argv_seen[0], out.getvalue()

    def test_main_fails_when_r16_table_disagrees_with_the_tree(self):
        rc, argv, out = self.run_main(3)
        v6 = argv[argv.index("--idf-also") + 1]      # 自检用的就是符号核对的补核树
        self.assertEqual((rc, "TREE=" + v6 in out, "别改测试" in out), (1, True, True))

    def test_main_json_output_skips_the_self_check(self):
        rc, argv, out = self.run_main(3, "--json")
        self.assertEqual((rc, argv[-1], out), (0, "--json", ""))


if __name__ == "__main__":
    unittest.main()
