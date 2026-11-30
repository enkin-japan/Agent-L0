"""S1 变异证明：一次一个变异，注入 → 清 __pycache__ → 跑目标测试 → 复原 → 哈希核对。
用法：python mutate.py <worktree>/backend <out.md>"""
import hashlib
import os
import shutil
import subprocess
import sys

BACKEND, OUT = sys.argv[1], sys.argv[2]
PY = "/Volumes/enkin/project/Agent/backend/.venv/bin/python"
SCRATCH = os.path.dirname(os.path.abspath(OUT))
SRC = os.path.join(BACKEND, "framework/mcp/tools/api_tool_factory.py")
T = "tests/test_secrets_store.py"

MUTANTS = [
    ("M1a", "write_secret 回到旧写法：write_text 直写目标 + 事后 chmod",
     [("    _write_lines_atomic(path, lines)\n\n\ndef delete_secret",
       '    path.parent.mkdir(parents=True, exist_ok=True)\n'
       '    path.write_text("\\n".join(lines) + "\\n", encoding="utf-8")\n'
       '    os.chmod(path, 0o600)\n\n\ndef delete_secret')],
     [f"{T}::test_write_failure_midway_keeps_original_and_leaves_no_temp"]),
    ("M1b", "_write_lines_atomic 直写目标（O_TRUNC 截断后写，无临时文件、失败不清理）",
     [('    tmp = path.parent / f".{path.name}.{secrets.token_hex(8)}.tmp"\n', "    tmp = path\n"),
      ("os.O_CREAT | os.O_EXCL | os.O_WRONLY", "os.O_CREAT | os.O_TRUNC | os.O_WRONLY"),
      ("        try:\n            os.unlink(tmp)\n        except FileNotFoundError:\n            pass\n",
       "        pass\n")],
     [f"{T}::test_write_failure_midway_keeps_original_and_leaves_no_temp",
      f"{T}::test_delete_failure_midway_keeps_original"]),
    ("M2a", "临时文件创建时去掉 mode 参数（缺省 0o777 & ~umask）",
     [('getattr(os, "O_NOFOLLOW", 0),\n                 0o600)', 'getattr(os, "O_NOFOLLOW", 0))')],
     [f"{T}::test_new_secrets_file_is_0600_from_creation_under_permissive_umask"]),
    ("M2b", "临时文件创建 mode 改 0o644",
     [('getattr(os, "O_NOFOLLOW", 0),\n                 0o600)', 'getattr(os, "O_NOFOLLOW", 0),\n                 0o644)')],
     [f"{T}::test_new_secrets_file_is_0600_from_creation_under_permissive_umask"]),
    ("M3", "_validate 里的保留名检查删掉（_key_value 纵深保留）",
     [('    if auth is not None and is_reserved_secret_name(auth.get("env")):\n'
       '        return (f"auth.env 不能用保留变量名 {str(auth.get(\'env\')).strip()}"\n'
       '                "（邮件密码 / 搜索 API 密钥只归各自的设置页用）")\n', "")],
     [f"{T}::test_validate_rejects_reserved_auth_env", f"{T}::test_entry_tool_call_register_api_tool_rejects_reserved",
      f"{T}::test_entry_http_save_rejects_reserved", f"{T}::test_entry_http_patch_rejects_reserved",
      f"{T}::test_entry_http_test_call_rejects_reserved", f"{T}::test_entry_pending_confirm_rejects_reserved",
      f"{T}::test_entry_startup_persisted_reserved_decl_fails_closed"]),
    ("M3k", "_key_value 的纵深保留名检查删掉",
     [("        if is_reserved_secret_name(auth.get(\"env\")):\n            return \"\"     # 纵深", "        if False:\n            return \"\"     # 纵深")],
     [f"{T}::test_synth_class_bypassing_validate_never_reads_reserved_secret"]),
    ("M4", "SEARCH_API_KEY_ 前缀匹配收窄为整名相等",
     [("name.startswith(RESERVED_SECRET_PREFIXES)", "name in RESERVED_SECRET_PREFIXES")],
     [f"{T}::test_validate_rejects_reserved_auth_env", f"{T}::test_entry_http_save_rejects_reserved"]),
    ("M5", "delete_secret 变成 no-op",
     [("    path = secrets_path()\n    lines = _read_lines(path)\n    kept",
       "    return\n    path = secrets_path()\n    lines = _read_lines(path)\n    kept")],
     [f"{T}::test_delete_secret_removes_only_that_line",
      f"{T}::test_old_empty_value_line_reads_as_unset_and_can_be_deleted",
      f"{T}::test_provider_removal_leaves_no_empty_line",
      f"{T}::test_provider_add_rollback_leaves_no_empty_line"]),
]


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def clear_pycache():
    subprocess.run('find . -name __pycache__ -type d -not -path "./.venv/*" -exec rm -rf {} +',
                   shell=True, cwd=BACKEND, check=True)


orig_hash = sha(SRC)
backup = os.path.join(SCRATCH, "api_tool_factory.py.orig")
shutil.copy2(SRC, backup)
env = {**os.environ, "HOME": os.path.join(SCRATCH, "home"), "PYTHONUNBUFFERED": "1"}
env.pop("AGENT_DATA_DIR", None)
rows = []
for mid, desc, edits, tests in MUTANTS:
    s = open(SRC, encoding="utf-8").read()
    for old, new in edits:
        assert s.count(old) == 1, (mid, old)
        s = s.replace(old, new)
    open(SRC, "w", encoding="utf-8").write(s)
    try:
        clear_pycache()
        log = os.path.join(SCRATCH, f"mut_{mid}.log")
        with open(log, "w") as fh:
            r = subprocess.run([PY, "-m", "pytest", *tests, "-q", "-p", "no:cacheprovider", "-rf"],
                               cwd=BACKEND, env=env, stdout=fh, stderr=subprocess.STDOUT)
        failed = [l.split(" ", 1)[1].split(" - ")[0] for l in open(log) if l.startswith("FAILED ")]
        summary = open(log).read().strip().splitlines()[-1]
    finally:
        shutil.copy2(backup, SRC)
        clear_pycache()
    restored = sha(SRC) == orig_hash
    rows.append((mid, desc, "RED" if r.returncode != 0 else "GREEN(存活)", summary, failed, restored))
    assert restored, f"restore failed after {mid}"

with open(OUT, "w") as fh:
    fh.write(f"# S1 变异证明\n\n源文件 sha256 {orig_hash}\n\n")
    for mid, desc, verdict, summary, failed, restored in rows:
        fh.write(f"## {mid} — {desc}\n- 结果：{verdict}；{summary}\n- 复原哈希一致：{restored}\n")
        for f in failed:
            fh.write(f"  - FAILED {f}\n")
        fh.write("\n")
for mid, desc, verdict, summary, failed, restored in rows:
    print(mid, verdict, summary, "restored" if restored else "NOT RESTORED", len(failed))
