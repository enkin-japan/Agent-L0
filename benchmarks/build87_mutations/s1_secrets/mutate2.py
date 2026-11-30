"""S1 第二轮变异：一次一个；注入 → 清 __pycache__ → 跑目标测试 → 复原 → 哈希核对。"""
import hashlib, os, shutil, subprocess, sys
BACKEND, OUT = sys.argv[1], sys.argv[2]
PY = "/Volumes/enkin/project/Agent/backend/.venv/bin/python"
SCRATCH = os.path.dirname(os.path.abspath(OUT))
F = "framework/mcp/tools/api_tool_factory.py"
R = "framework/api/routes.py"
T = "tests/test_secrets_store.py"
MUTANTS = [
 ("N1", "保留集合删掉 INFER_API_KEY", F,
  [("                         | _CLOUD_DEFAULT_KEY_ENVS)\n", "                         | _CLOUD_DEFAULT_KEY_ENVS) - {\"INFER_API_KEY\"}\n")],
  [f"{T}::test_reserved_set_covers_backend_service_keys", f"{T}::test_validate_rejects_reserved_auth_env",
   f"{T}::test_entry_http_save_rejects_reserved", f"{T}::test_entry_tool_call_register_api_tool_rejects_reserved",
   f"{T}::test_entry_startup_persisted_reserved_decl_fails_closed", f"{T}::test_list_registrations_has_secret_false_for_reserved"]),
 ("N2", "云端缺省字面量删掉 CLOUD_OPENAI_API_KEY", F,
  [('frozenset({"CLOUD_OPENAI_API_KEY", "CLOUD_ANTHROPIC_API_KEY"})', 'frozenset({"CLOUD_ANTHROPIC_API_KEY"})')],
  [f"{T}::test_reserved_set_covers_backend_service_keys"]),
 ("N3", "config 里 key_env 的动态保留关掉", F,
  [('    from ...utils.config_loader import load_section\n    try:', '    return set()\n    from ...utils.config_loader import load_section\n    try:')],
  [f"{T}::test_configured_cloud_key_env_is_reserved"]),
 ("N4", "write_secret 去掉名字校验", F,
  [('    文件不动；报错文本绝不带值本身。"""\n    _check_secret_name(env_name)\n', '    文件不动；报错文本绝不带值本身。"""\n')],
  [f"{T}::test_write_secret_rejects_bad_name_and_leaves_file"]),
 ("N5", "write_secret 去掉值的换行校验", F,
  [("    if not isinstance(value, str) or _LINE_BREAK_RE.search(value):\n", "    if False:\n")],
  [f"{T}::test_write_secret_rejects_line_break_value_and_leaves_file",
   f"{T}::test_write_secret_rejects_on_fresh_root_without_creating_anything"]),
 ("N6", "换行校验收窄为只认 \\n \\r", F,
  [('_LINE_BREAK_RE = re.compile("[\\n\\r\\x0b\\x0c\\x1c\\x1d\\x1e\\x85\\u2028\\u2029]")', '_LINE_BREAK_RE = re.compile("[\\n\\r]")')],
  [f"{T}::test_write_secret_rejects_line_break_value_and_leaves_file"]),
 ("N7", "delete_secret 去掉名字校验", F,
  [('    名字非法 → ValueError（同 write_secret）。"""\n    _check_secret_name(env_name)\n', '    名字非法 → ValueError（同 write_secret）。"""\n')],
  [f"{T}::test_delete_secret_rejects_bad_name_and_leaves_file"]),
 ("N8", "routes 管理清单 has_secret 去掉保留名判断", R,
  [("                           and not factory.is_reserved_secret_name(auth.get(\"env\"))\n", "")],
  [f"{T}::test_list_api_tools_has_secret_false_for_reserved_even_if_validation_bypassed"]),
 ("N9", "routes 待确认清单 has_secret 去掉保留名判断", R,
  [('(not factory.is_reserved_secret_name(auth["env"])\n                                           and bool(', '(True\n                                           and bool(')],
  [f"{T}::test_list_registrations_has_secret_false_for_reserved"]),
]
def sha(p): return hashlib.sha256(open(p, "rb").read()).hexdigest()
def clear(): subprocess.run('find . -name __pycache__ -type d -not -path "./.venv/*" -exec rm -rf {} +', shell=True, cwd=BACKEND, check=True)
orig = {f: sha(os.path.join(BACKEND, f)) for f in (F, R)}
bak = {}
for f in (F, R):
    bak[f] = os.path.join(SCRATCH, os.path.basename(f) + ".orig2"); shutil.copy2(os.path.join(BACKEND, f), bak[f])
env = {**os.environ, "HOME": os.path.join(SCRATCH, "home"), "PYTHONUNBUFFERED": "1"}; env.pop("AGENT_DATA_DIR", None)
rows = []
for mid, desc, f, edits, tests in MUTANTS:
    src = os.path.join(BACKEND, f); s = open(src, encoding="utf-8").read()
    for old, new in edits:
        assert s.count(old) == 1, (mid, old); s = s.replace(old, new)
    open(src, "w", encoding="utf-8").write(s)
    try:
        clear(); log = os.path.join(SCRATCH, f"mut_{mid}.log")
        with open(log, "w") as fh:
            r = subprocess.run([PY, "-m", "pytest", *tests, "-q", "-p", "no:cacheprovider", "-rf"], cwd=BACKEND, env=env, stdout=fh, stderr=subprocess.STDOUT)
        failed = [l.split(" ", 1)[1].split(" - ")[0] for l in open(log) if l.startswith("FAILED ")]
        summary = open(log).read().strip().splitlines()[-1]
    finally:
        shutil.copy2(bak[f], src); clear()
    ok = all(sha(os.path.join(BACKEND, g)) == orig[g] for g in (F, R))
    rows.append((mid, desc, "RED" if r.returncode else "GREEN(存活)", summary, failed, ok)); assert ok, mid
with open(OUT, "w") as fh:
    fh.write("# S1 第二轮变异证明\n\n" + "\n".join(f"{g} sha256 {h}" for g, h in orig.items()) + "\n\n")
    for mid, desc, v, summ, failed, ok in rows:
        fh.write(f"## {mid} — {desc}\n- 结果：{v}；{summ}\n- 复原哈希一致：{ok}\n" + "".join(f"  - FAILED {x}\n" for x in failed) + "\n")
for mid, desc, v, summ, failed, ok in rows: print(mid, v, summ, "restored" if ok else "NOT RESTORED")
