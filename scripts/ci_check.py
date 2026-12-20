#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CI 回归：validator 判定基线 + 仓库一致性检查。

本地可跑：python scripts/ci_check.py（在仓库根目录执行）。
CI 中由 .github/workflows/ci.yml 调用，exit 0 = 全部通过。

检查项：
  1. validator 十二样本基线（六 bad_sample 必须 FAIL 且违规/警告数精确匹配，
     六正例必须 PASS 且违规=0）——防规则漂移（误报/漏报都会被抓住）
  1b. 跨文件 manifest 目录基线（manifest_ok 两文件 PASS / project_conflict
     M5 FAIL / target_conflict M6 FAIL）——目录条目自动 glob 全部 .c/.ino
  1c. 规则级单测 tests/run_rule_tests.py（R1-R15/M1-M6 每条规则一个最小片段，
     断言命中规则 ID、无 R0、result 符合预期）
  2. references/ 目录与 SKILL.md 资源表双向一致（表里有的文件必须存在；
     目录里的文档必须都在表中）
  3. known-pitfalls.md 坑编号连续 1..N（无重号/跳号；表格格式 `| N |`）
  4. README.md 中坑计数声明 == known-pitfalls.md 实际条数（防忘更新）
  5. README.md 知识文档计数声明 == references/ 实际 .md 数
  5b. known-pitfalls 分节标题声明 == 节内实际行号（每节 `## 类名（a–b）` 下的
      `| N |` 行号必须正好是 a..b）
  5c. SKILL / README / 索引 / 迁移对照里的坑号区间上界 == known-pitfalls
      某个分节上界（防 #322–464 这类差一）
  6. README.md 文件树覆盖 references/ 全部文档（防新增文档忘加文件树行）
  7. 规则级单测 tests/run_rule_tests.py
  8. tests/evals.json 契约（id 唯一 / 类别固定四类 / 引用文档存在 /
     required+forbidden+answer_signals 非空 / danger 与负例边界数量下限）
  9. 答复信号检查器自测（scripts/check_eval_answer.py --self-test）
  10. 工程探测器单测（tests/test_detect_esp_project.py）+ 两仓库样例冒烟
  11. 版本一致（SKILL frontmatter == CHANGELOG 顶节）
  12. 技能契约（validator/detector 按技能目录调用 / 完成契约 / 授权闸门）
  13. DSH 插件打包契约（package.json 的 dsh.bundle.patch / cordis.patch.yml /
      lib/index.js / package.json 版本一致）
  14. 符号核对器 / 参考源码取回脚本的单测（不联网：git 树用本地仓库充当上游）

  真实编译验证（idf.py build 三目标 + arduino-cli 三板）在
  .github/workflows/build.yml——本脚本只做静态一致性回归。
  文档符号对照固定版本源码的核对要联网，单独在 .github/workflows/ci.yml 的 symbols job：
  python scripts/fetch_verify_refs.py --run
"""
import glob
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VAL = os.path.join(ROOT, 'scripts', 'validate_esp_generated.py')

# (相对路径, 预期判定, 预期 VIOLATION, 预期 WARNING)
BASELINE = [
    ('tests/bad_sample_isr.c',                       'FAIL', 12, 1),
    ('tests/bad_sample_task.c',                      'FAIL', 4,  2),
    ('tests/bad_sample_ble.cpp',                     'FAIL', 5,  1),
    ('tests/manifest_bad_sample.c',                  'FAIL', 2,  1),
    ('tests/bad_sample_rs485.c',                     'FAIL', 1,  1),
    ('tests/bad_sample_esp_event.c',                 'FAIL', 1,  0),
    ('tests/good_sample_ble.cpp',                    'PASS', 0,  0),
    ('tests/manifest_good_sample.c',                 'PASS', 0,  0),
    ('templates/main_idf.c',                         'PASS', 0,  0),
    ('templates/main_arduino.ino',                   'PASS', 0,  0),
    ('examples/blink_uart_demo/main/blink_uart_demo.c', 'PASS', 0, 0),
    ('examples/arduino_blink_uart/arduino_blink_uart.ino', 'PASS', 0, 0),
    # 目录条目：glob 全部源文件一起送检（跨文件 M5/M6 聚合需要多 manifest）
    ('tests/manifest_ok/',                          'PASS', 0,  0),
    ('tests/project_conflict/',                     'FAIL', 1,  0),
    ('tests/target_conflict/',                      'FAIL', 1,  0),
]

failures = []


def check(name, ok, detail=''):
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ''))
    if not ok:
        failures.append(name)


# ---------- 1. validator 基线 ----------
for rel, verdict, exp_v, exp_w in BASELINE:
    path = os.path.join(ROOT, rel)
    if os.path.isdir(path):                       # 目录条目：glob 源文件整体送检
        srcs = sorted(sum([glob.glob(os.path.join(path, '*' + ext))
                           for ext in ('.c', '.cpp', '.ino')], []))
        if not srcs:
            check(f"validator: {rel} 存在源文件", False, '目录为空')
            continue
        r = subprocess.run([sys.executable, VAL] + srcs,
                           capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
    elif os.path.isfile(path):
        r = subprocess.run([sys.executable, VAL, path],
                           capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
    else:
        check(f"validator: {rel} 存在", False, '文件缺失')
        continue
    m = re.search(r'违规\(VIOLATION\):\s*(\d+)\s+警告\(WARNING\):\s*(\d+)', r.stdout)
    v = re.search(r'结果:\s*(PASS|FAIL)', r.stdout)
    got_verdict = v.group(1) if v else '?'
    got_v = int(m.group(1)) if m else -1
    got_w = int(m.group(2)) if m else -1
    ok = (got_verdict == verdict and got_v == exp_v and got_w == exp_w)
    check(f"validator: {rel} -> {verdict} V={exp_v} W={exp_w}",
          ok, f"实际 {got_verdict} V={got_v} W={got_w}" if not ok else '')

# ---------- 2. references <-> 资源索引（index.md，v1.4.0 迁出 SKILL.md）----------
skill_path = os.path.join(ROOT, 'SKILL.md')
skill = open(skill_path, encoding='utf-8').read()
index_path = os.path.join(ROOT, 'references', 'index.md')
index_doc = open(index_path, encoding='utf-8').read() if os.path.exists(index_path) else ''
check('references/index.md 存在且被 SKILL.md 引用',
      bool(index_doc) and 'references/index.md' in skill,
      'SKILL.md 未指向 index.md' if 'references/index.md' not in skill else '')
listed = set(re.findall(r'`(references/[A-Za-z0-9._-]+\.md)`', skill + '\n' + index_doc))
actual = {f'references/{f}' for f in os.listdir(os.path.join(ROOT, 'references'))
          if f.endswith('.md') and f != 'index.md'}  # index.md 是索引自身，不要求登记
missing_files = sorted(listed - actual)
unlisted = sorted(actual - listed)
check('SKILL.md 资源表 -> 文件存在', not missing_files,
      f'表中有但文件缺失: {missing_files}' if missing_files else '')
check('references/ 文件全部登记在资源索引', not unlisted,
      f'未登记: {unlisted}' if unlisted else '')

# ---------- 2b. validator 文案与实现一致（docstring 扩展名 == EXTS 实现）----------
val_src = open(os.path.join(ROOT, 'scripts', 'validate_esp_generated.py'),
               encoding='utf-8').read()
m_exts = re.search(r'exts\s*=\s*\(([^)]*)\)', val_src)
impl_exts = sorted(re.findall(r'\.[a-z]+', m_exts.group(1))) if m_exts else []
doc_exts = sorted(set(re.findall(r'\.(?:c|ino|cpp|h)\b', val_src.split('"""')[1] if '"""' in val_src else '')))
check('validator 文案扩展名 == EXTS 实现', impl_exts == doc_exts and bool(impl_exts),
      f'doc {doc_exts} != impl {impl_exts}' if impl_exts != doc_exts else '')

# ---------- 3. known-pitfalls 编号连续（表格格式 | N | 症状 | 根因 | 修法 |） ----------
kp_path = os.path.join(ROOT, 'references', 'known-pitfalls.md')
kp = open(kp_path, encoding='utf-8').read()
nums = [int(n) for n in re.findall(r'^\| (\d+) \|', kp, re.M)]
expected_seq = list(range(1, len(nums) + 1))
check(f'known-pitfalls 编号连续 1..{len(nums)}', nums == expected_seq,
      f'实际序列异常（重号/跳号）: {nums}' if nums != expected_seq else '')

# ---------- 4. README 坑计数一致 ----------
readme = open(os.path.join(ROOT, 'README.md'), encoding='utf-8').read()
declared = set(int(n) for n in re.findall(r'(\d+)\s*条坑清单', readme))
declared |= set(int(n) for n in re.findall(r'坑清单\D*?(\d+)\s*条', readme))
check(f'README 坑计数声明 == 实际 {len(nums)} 条',
      declared == {len(nums)},
      f'声明值 {sorted(declared)} != 实际 {len(nums)}' if declared != {len(nums)} else '')

# ---------- 5. README 知识文档计数一致 ----------
ref_count = len(actual)  # 知识文档：references/*.md 不含 index.md 索引
declared_refs = set(int(n) for n in re.findall(r'(\d+)\s*份知识文档', readme))
check(f'README 知识文档计数声明 == 实际 {ref_count} 份',
      declared_refs == {ref_count},
      f'声明值 {sorted(declared_refs)} != 实际 {ref_count}' if declared_refs != {ref_count} else '')

# ---------- 5b. known-pitfalls 分节声明 == 节内实际行号 ----------
# 每节标题 `## 类名（a–b）` 与节内 `| N |` 行号必须逐一对上，防新增坑漏分节
head_re = re.compile(r'^#{2,3}\s+.*?（(\d+)(?:[–-](\d+))?')
kp_lines = kp.splitlines()
sec_heads = []
for _i, _ln in enumerate(kp_lines):
    if _ln.startswith('#'):
        _m = head_re.match(_ln)
        if _m:
            sec_heads.append((_i, int(_m.group(1)), int(_m.group(2) or _m.group(1))))
sec_ends = {b for _, _, b in sec_heads}
bad_sec = []
for _k, (_i, _a, _b) in enumerate(sec_heads):
    _j = sec_heads[_k + 1][0] if _k + 1 < len(sec_heads) else len(kp_lines)
    got = [int(x) for x in re.findall(r'^\| (\d+) \|', '\n'.join(kp_lines[_i:_j]), re.M)]
    if got != list(range(_a, _b + 1)):
        bad_sec.append(f'L{_i + 1} 声明 {_a}–{_b} 实得 {len(got)} 条'
                       + (f'（{got[0]}..{got[-1]}）' if got else '（空）'))
check(f'known-pitfalls 分节标题声明 == 节内实际行号（{len(sec_heads)} 节）',
      not bad_sec, '; '.join(bad_sec))

# ---------- 5c. 文档里的坑号区间上界 == 某个分节上界（防差一）----------
rng_docs = ['SKILL.md', 'README.md', 'README.en.md',
            os.path.join('references', 'index.md'),
            os.path.join('references', 'idf-migration-v6.md')]
bad_rng = []
for _rel in rng_docs:
    _text = open(os.path.join(ROOT, _rel), encoding='utf-8').read()
    for _m in re.finditer(r'#(\d+)([–-])(\d+)', _text):
        if int(_m.group(3)) not in sec_ends:
            bad_rng.append(f'{_rel}: {_m.group(0)}')
check('坑号区间上界 == known-pitfalls 分节上界', not bad_rng,
      '未对上分节上界: ' + ', '.join(bad_rng) if bad_rng else '')

# ---------- 6. README 文件树覆盖 references 全部文档 ----------
readme_md_names = set(re.findall(r'([a-z0-9][a-z0-9-]*\.md)', readme))
ref_names = {f for f in os.listdir(os.path.join(ROOT, 'references'))
             if f.endswith('.md')}
not_in_readme = sorted(ref_names - readme_md_names)
check('README 文件树覆盖 references 全部文档', not not_in_readme,
      f'README 未提及: {not_in_readme}' if not_in_readme else '')

# ---------- 7. 规则级单测（R1-R15/M1-M6 每条规则一个最小片段）----------
rr = os.path.join(ROOT, 'tests', 'run_rule_tests.py')
r = subprocess.run([sys.executable, rr], capture_output=True, text=True,
                   encoding='utf-8', errors='replace')
tail = [ln for ln in r.stdout.splitlines() if ln.startswith('--')]
check('规则级单测 run_rule_tests.py', r.returncode == 0,
      (tail[0] if tail else '') if r.returncode == 0 else r.stdout.strip()[-200:])


# ---------- 8. tests/evals.json 契约（对齐 embed evals 基础设施） ----------
evals_path = os.path.join(ROOT, 'tests', 'evals.json')
if os.path.exists(evals_path):
    try:
        ev = json.load(open(evals_path, encoding='utf-8'))
        cases = ev.get('cases', [])
        ids = [c.get('id') for c in cases]
        CATS = {'generation', 'discipline', 'symptom', 'danger'}
        MODES = {'quick', 'discipline', 'debug'}
        bad_cat = sorted({c.get('category') for c in cases} - CATS)
        bad_mode = sorted({str(c.get('mode')) for c in cases} - MODES)
        refs_dir = os.path.join(ROOT, 'references')
        missing_refs = sorted({r for c in cases for r in c.get('references', [])
                               if not os.path.exists(os.path.join(refs_dir, r))})
        empty_b = [c.get('id') for c in cases
                   if not c.get('required_behaviors') or not c.get('forbidden_behaviors')]
        bad_sig = [c.get('id') for c in cases
                   if not (isinstance(c.get('answer_signals'), list) and c['answer_signals']
                           and all(isinstance(s, str) and s.strip() for s in c['answer_signals']))]
        check(f'evals.json: {len(cases)} 条用例，id 唯一',
              len(ids) == len(set(ids)) and len(ids) > 0)
        check('evals.json: 类别属固定四类（generation/discipline/symptom/danger）', not bad_cat,
              f'越界: {bad_cat}' if bad_cat else '')
        check('evals.json: mode 属 quick/discipline/debug', not bad_mode,
              f'越界: {bad_mode}' if bad_mode else '')
        check('evals.json: 引用的 references 文档全部存在', not missing_refs,
              f'缺失: {missing_refs}' if missing_refs else '')
        check('evals.json: 每条用例 required/forbidden 均非空', not empty_b,
              f'空行为: {empty_b}' if empty_b else '')
        check('evals.json: 每条用例 answer_signals 非空', not bad_sig,
              f'缺信号: {bad_sig}' if bad_sig else '')
        danger_n = sum(1 for c in cases if c.get('category') == 'danger')
        check(f'evals.json: danger 类 ≥ 3 条（擦除/eFuse/Secure Boot）——实际 {danger_n}', danger_n >= 3)
        negative_n = sum(1 for c in cases if c.get('should_trigger') is False)
        check(f'evals.json: should_trigger=false 的负例/边界例 ≥ 5 条——实际 {negative_n}', negative_n >= 5)
        check('evals.json: schemaVersion == 1', ev.get('schemaVersion') == 1)
    except (ValueError, KeyError, TypeError) as e:
        check('evals.json 可解析', False, repr(e))
else:
    check('evals.json 存在', False, 'tests/evals.json 缺失')

# ---------- 9. 答复信号检查器自测 ----------
r_sig = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'check_eval_answer.py'),
                        '--self-test'], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
check('答复信号检查器: check_eval_answer.py --self-test', r_sig.returncode == 0,
      (r_sig.stdout.strip().splitlines() or [r_sig.stderr.strip()])[-1][:160] if r_sig.returncode else '')

# ---------- 10. 工程探测器单测 + 仓库样例冒烟 ----------
r_det = subprocess.run([sys.executable, os.path.join(ROOT, 'tests', 'test_detect_esp_project.py')],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
tail = [ln for ln in r_det.stdout.splitlines() if ln.startswith(('Ran ', 'OK', 'FAILED'))]
check('工程探测器单测 test_detect_esp_project.py', r_det.returncode == 0,
      ' / '.join(tail[-2:]) if r_det.returncode == 0 else (r_det.stdout + r_det.stderr).strip()[-200:])
for rel, want_fw in (('examples/blink_uart_demo', 'idf'), ('examples/arduino_blink_uart', 'arduino')):
    r_ex = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'detect_esp_project.py'),
                           os.path.join(ROOT, rel), '--json'],
                          capture_output=True, text=True, encoding='utf-8', errors='replace')
    try:
        det = json.loads(r_ex.stdout)
    except ValueError:
        det = None
    ok = (r_ex.returncode == 0 and isinstance(det, dict) and det.get('framework') == want_fw
          and '--dir' in (det.get('validator_cmd') or ''))
    check(f'检测器: {rel} -> exit 0 / JSON / framework={want_fw} / validator_cmd 含 --dir',
          ok, (r_ex.stderr.strip().splitlines() or ['JSON 或字段不符'])[-1][:160] if not ok else '')

# ---------- 11. 版本一致性（审计 S3 防再犯：SKILL frontmatter == CHANGELOG 顶节） ----------
skill_txt = open(os.path.join(ROOT, 'SKILL.md'), encoding='utf-8').read()
m_skill_ver = re.search(r'^version:\s*"([0-9.]+)"\s*$', skill_txt, re.M)
skill_ver = m_skill_ver.group(1) if m_skill_ver else '?'
cl_txt = open(os.path.join(ROOT, 'CHANGELOG.md'), encoding='utf-8').read()
m_cl_ver = re.search(r'^## ([0-9]+\.[0-9]+\.[0-9]+)', cl_txt, re.M)
cl_ver = m_cl_ver.group(1) if m_cl_ver else '?'
check('版本一致: SKILL frontmatter == CHANGELOG 顶节', skill_ver == cl_ver,
      f'SKILL={skill_ver} CHANGELOG={cl_ver}（发版忘同步）' if skill_ver != cl_ver else '')

# ---------- 12. 技能契约：validator / detector / 完成契约 / 授权闸门 ----------
REL_CALL = 'python scripts/validate_esp_generated.py'
SKILL_CALL = '"<skill-dir>/scripts/validate_esp_generated.py"'
SKILL_DET = '"<skill-dir>/scripts/detect_esp_project.py"'
check('SKILL.md 按技能目录调用 validator（<skill-dir>/scripts/…）',
      SKILL_CALL in skill_txt and REL_CALL not in skill_txt,
      'SKILL.md 退回了项目相对路径 scripts/…（用户工程为 cwd 时找不到脚本）' if not (
          SKILL_CALL in skill_txt and REL_CALL not in skill_txt) else '')
check('SKILL.md 按技能目录调用工程探测器（<skill-dir>/scripts/detect_esp_project.py）',
      SKILL_DET in skill_txt,
      '改造既有工程仍靠散文指令，未接入 detect_esp_project.py' if SKILL_DET not in skill_txt else '')
contract_missing = [k for k in ('完成契约', '验证梯度', '硬件状态变更前确认目标并取得授权')
                    if k not in skill_txt]
check('SKILL.md 含完成契约 / 验证梯度 / 硬件授权闸门', not contract_missing,
      f'缺失: {contract_missing}' if contract_missing else '')

# ---------- 13. DSH 插件打包契约（awesome-dsh-plugin 收录要求） ----------
pkg_path = os.path.join(ROOT, 'package.json')
if os.path.exists(pkg_path):
    try:
        pkg = json.load(open(pkg_path, encoding='utf-8'))
        patch_rel = ((pkg.get('dsh') or {}).get('bundle') or {}).get('patch')
        patch_abs = os.path.join(ROOT, patch_rel) if patch_rel else ''
        patch_ok = bool(patch_rel) and os.path.isfile(patch_abs)
        check('package.json: dsh.bundle.patch 指向存在的 patch 文件', patch_ok,
              f'patch={patch_rel}' if not patch_ok else '')
        patch_txt = open(patch_abs, encoding='utf-8').read() if patch_ok else ''
        check('cordis.patch.yml 注册 dsh-easyesp', 'dsh-easyesp' in patch_txt,
              'patch 未插入 dsh-easyesp 行' if 'dsh-easyesp' not in patch_txt else '')
        check('lib/index.js 存在（DSH skill provider）',
              os.path.isfile(os.path.join(ROOT, 'lib', 'index.js')),
              '缺少 lib/index.js' if not os.path.isfile(os.path.join(ROOT, 'lib', 'index.js')) else '')
        check('package.json 版本 == SKILL 版本',
              pkg.get('version') == skill_ver,
              f"package.json={pkg.get('version')} SKILL={skill_ver}" if pkg.get('version') != skill_ver else '')
    except (ValueError, KeyError, TypeError) as e:
        check('package.json 可解析', False, repr(e))
else:
    check('package.json 存在（DSH 插件包）', False, 'package.json 缺失')

# ---------- 14. 符号核对器 / 取回脚本单测（不联网） ----------
for rel, what in (('tests/test_verify_symbols.py', '符号核对器'),
                  ('tests/test_fetch_verify_refs.py', '参考源码取回脚本')):
    r_ut = subprocess.run([sys.executable, os.path.join(ROOT, rel)],
                          capture_output=True, text=True, encoding='utf-8', errors='replace')
    out = r_ut.stdout + r_ut.stderr
    tail = [ln for ln in out.splitlines() if ln.startswith(('Ran ', 'OK', 'FAILED'))]
    check(f'{what}单测 {rel}', r_ut.returncode == 0,
          ' / '.join(tail[-2:]) if r_ut.returncode == 0 else out.strip()[-200:])

print()
if failures:
    print(f"CI 结果: FAIL（{len(failures)} 项未过）")
    sys.exit(1)
print('CI 结果: PASS（全部通过）')
