# S1 第二轮变异证明

framework/mcp/tools/api_tool_factory.py sha256 c6a4faab8f1a414dd4e5c4bc00493342eea6c7ad2dbb987ded277a2e36806b68
framework/api/routes.py sha256 2f147729713931598a040c327b74e02ef5bf202da17d7b81cf193452573b07d5

## N1 — 保留集合删掉 INFER_API_KEY
- 结果：RED；6 failed, 54 passed in 0.28s
- 复原哈希一致：True
  - FAILED tests/test_secrets_store.py::test_reserved_set_covers_backend_service_keys

  - FAILED tests/test_secrets_store.py::test_validate_rejects_reserved_auth_env[INFER_API_KEY]

  - FAILED tests/test_secrets_store.py::test_entry_http_save_rejects_reserved[INFER_API_KEY]

  - FAILED tests/test_secrets_store.py::test_entry_tool_call_register_api_tool_rejects_reserved[INFER_API_KEY]

  - FAILED tests/test_secrets_store.py::test_entry_startup_persisted_reserved_decl_fails_closed[INFER_API_KEY]

  - FAILED tests/test_secrets_store.py::test_list_registrations_has_secret_false_for_reserved[INFER_API_KEY]


## N2 — 云端缺省字面量删掉 CLOUD_OPENAI_API_KEY
- 结果：RED；1 failed in 0.51s
- 复原哈希一致：True
  - FAILED tests/test_secrets_store.py::test_reserved_set_covers_backend_service_keys


## N3 — config 里 key_env 的动态保留关掉
- 结果：RED；1 failed in 0.19s
- 复原哈希一致：True
  - FAILED tests/test_secrets_store.py::test_configured_cloud_key_env_is_reserved


## N4 — write_secret 去掉名字校验
- 结果：RED；9 failed in 0.19s
- 复原哈希一致：True
  - FAILED tests/test_secrets_store.py::test_write_secret_rejects_bad_name_and_leaves_file[]

  - FAILED tests/test_secrets_store.py::test_write_secret_rejects_bad_name_and_leaves_file[S1 A]

  - FAILED tests/test_secrets_store.py::test_write_secret_rejects_bad_name_and_leaves_file[S1_A=B]

  - FAILED tests/test_secrets_store.py::test_write_secret_rejects_bad_name_and_leaves_file[S1_A\n]

  - FAILED tests/test_secrets_store.py::test_write_secret_rejects_bad_name_and_leaves_file[S1\rA]

  - FAILED tests/test_secrets_store.py::test_write_secret_rejects_bad_name_and_leaves_file[\tS1]

  - FAILED tests/test_secrets_store.py::test_write_secret_rejects_bad_name_and_leaves_file[S1\u2028A]

  - FAILED tests/test_secrets_store.py::test_write_secret_rejects_bad_name_and_leaves_file[None]

  - FAILED tests/test_secrets_store.py::test_write_secret_rejects_bad_name_and_leaves_file[7]


## N5 — write_secret 去掉值的换行校验
- 结果：RED；14 failed in 0.19s
- 复原哈希一致：True
  - FAILED tests/test_secrets_store.py::test_write_secret_rejects_line_break_value_and_leaves_file[a\nS1_B=evil]

  - FAILED tests/test_secrets_store.py::test_write_secret_rejects_line_break_value_and_leaves_file[a\rb]

  - FAILED tests/test_secrets_store.py::test_write_secret_rejects_line_break_value_and_leaves_file[a\x0bb]

  - FAILED tests/test_secrets_store.py::test_write_secret_rejects_line_break_value_and_leaves_file[a\x0cb]

  - FAILED tests/test_secrets_store.py::test_write_secret_rejects_line_break_value_and_leaves_file[a\x1cb]

  - FAILED tests/test_secrets_store.py::test_write_secret_rejects_line_break_value_and_leaves_file[a\x1db]

  - FAILED tests/test_secrets_store.py::test_write_secret_rejects_line_break_value_and_leaves_file[a\x1eb]

  - FAILED tests/test_secrets_store.py::test_write_secret_rejects_line_break_value_and_leaves_file[a\x85b]

  - FAILED tests/test_secrets_store.py::test_write_secret_rejects_line_break_value_and_leaves_file[a\u2028b]

  - FAILED tests/test_secrets_store.py::test_write_secret_rejects_line_break_value_and_leaves_file[a\u2029b]

  - FAILED tests/test_secrets_store.py::test_write_secret_rejects_line_break_value_and_leaves_file[trailing\n]

  - FAILED tests/test_secrets_store.py::test_write_secret_rejects_line_break_value_and_leaves_file[None]

  - FAILED tests/test_secrets_store.py::test_write_secret_rejects_line_break_value_and_leaves_file[7]

  - FAILED tests/test_secrets_store.py::test_write_secret_rejects_on_fresh_root_without_creating_anything


## N6 — 换行校验收窄为只认 \n \r
- 结果：RED；8 failed, 5 passed in 0.18s
- 复原哈希一致：True
  - FAILED tests/test_secrets_store.py::test_write_secret_rejects_line_break_value_and_leaves_file[a\x0bb]

  - FAILED tests/test_secrets_store.py::test_write_secret_rejects_line_break_value_and_leaves_file[a\x0cb]

  - FAILED tests/test_secrets_store.py::test_write_secret_rejects_line_break_value_and_leaves_file[a\x1cb]

  - FAILED tests/test_secrets_store.py::test_write_secret_rejects_line_break_value_and_leaves_file[a\x1db]

  - FAILED tests/test_secrets_store.py::test_write_secret_rejects_line_break_value_and_leaves_file[a\x1eb]

  - FAILED tests/test_secrets_store.py::test_write_secret_rejects_line_break_value_and_leaves_file[a\x85b]

  - FAILED tests/test_secrets_store.py::test_write_secret_rejects_line_break_value_and_leaves_file[a\u2028b]

  - FAILED tests/test_secrets_store.py::test_write_secret_rejects_line_break_value_and_leaves_file[a\u2029b]


## N7 — delete_secret 去掉名字校验
- 结果：RED；9 failed in 0.18s
- 复原哈希一致：True
  - FAILED tests/test_secrets_store.py::test_delete_secret_rejects_bad_name_and_leaves_file[]

  - FAILED tests/test_secrets_store.py::test_delete_secret_rejects_bad_name_and_leaves_file[S1 A]

  - FAILED tests/test_secrets_store.py::test_delete_secret_rejects_bad_name_and_leaves_file[S1_A=B]

  - FAILED tests/test_secrets_store.py::test_delete_secret_rejects_bad_name_and_leaves_file[S1_A\n]

  - FAILED tests/test_secrets_store.py::test_delete_secret_rejects_bad_name_and_leaves_file[S1\rA]

  - FAILED tests/test_secrets_store.py::test_delete_secret_rejects_bad_name_and_leaves_file[\tS1]

  - FAILED tests/test_secrets_store.py::test_delete_secret_rejects_bad_name_and_leaves_file[S1\u2028A]

  - FAILED tests/test_secrets_store.py::test_delete_secret_rejects_bad_name_and_leaves_file[None]

  - FAILED tests/test_secrets_store.py::test_delete_secret_rejects_bad_name_and_leaves_file[7]


## N8 — routes 管理清单 has_secret 去掉保留名判断
- 结果：RED；11 failed in 0.19s
- 复原哈希一致：True
  - FAILED tests/test_secrets_store.py::test_list_api_tools_has_secret_false_for_reserved_even_if_validation_bypassed[MAIL_SMTP_PASSWORD]

  - FAILED tests/test_secrets_store.py::test_list_api_tools_has_secret_false_for_reserved_even_if_validation_bypassed[SEARCH_API_KEY_X]

  - FAILED tests/test_secrets_store.py::test_list_api_tools_has_secret_false_for_reserved_even_if_validation_bypassed[AGENT_API_KEY]

  - FAILED tests/test_secrets_store.py::test_list_api_tools_has_secret_false_for_reserved_even_if_validation_bypassed[INFER_API_KEY]

  - FAILED tests/test_secrets_store.py::test_list_api_tools_has_secret_false_for_reserved_even_if_validation_bypassed[RAG_API_KEY]

  - FAILED tests/test_secrets_store.py::test_list_api_tools_has_secret_false_for_reserved_even_if_validation_bypassed[RAG_COMPUTE_API_KEY]

  - FAILED tests/test_secrets_store.py::test_list_api_tools_has_secret_false_for_reserved_even_if_validation_bypassed[GIT_TOKEN]

  - FAILED tests/test_secrets_store.py::test_list_api_tools_has_secret_false_for_reserved_even_if_validation_bypassed[HF_TOKEN]

  - FAILED tests/test_secrets_store.py::test_list_api_tools_has_secret_false_for_reserved_even_if_validation_bypassed[BENCH_KEY]

  - FAILED tests/test_secrets_store.py::test_list_api_tools_has_secret_false_for_reserved_even_if_validation_bypassed[CLOUD_OPENAI_API_KEY]

  - FAILED tests/test_secrets_store.py::test_list_api_tools_has_secret_false_for_reserved_even_if_validation_bypassed[CLOUD_ANTHROPIC_API_KEY]


## N9 — routes 待确认清单 has_secret 去掉保留名判断
- 结果：RED；11 failed in 0.20s
- 复原哈希一致：True
  - FAILED tests/test_secrets_store.py::test_list_registrations_has_secret_false_for_reserved[MAIL_SMTP_PASSWORD]

  - FAILED tests/test_secrets_store.py::test_list_registrations_has_secret_false_for_reserved[SEARCH_API_KEY_X]

  - FAILED tests/test_secrets_store.py::test_list_registrations_has_secret_false_for_reserved[AGENT_API_KEY]

  - FAILED tests/test_secrets_store.py::test_list_registrations_has_secret_false_for_reserved[INFER_API_KEY]

  - FAILED tests/test_secrets_store.py::test_list_registrations_has_secret_false_for_reserved[RAG_API_KEY]

  - FAILED tests/test_secrets_store.py::test_list_registrations_has_secret_false_for_reserved[RAG_COMPUTE_API_KEY]

  - FAILED tests/test_secrets_store.py::test_list_registrations_has_secret_false_for_reserved[GIT_TOKEN]

  - FAILED tests/test_secrets_store.py::test_list_registrations_has_secret_false_for_reserved[HF_TOKEN]

  - FAILED tests/test_secrets_store.py::test_list_registrations_has_secret_false_for_reserved[BENCH_KEY]

  - FAILED tests/test_secrets_store.py::test_list_registrations_has_secret_false_for_reserved[CLOUD_OPENAI_API_KEY]

  - FAILED tests/test_secrets_store.py::test_list_registrations_has_secret_false_for_reserved[CLOUD_ANTHROPIC_API_KEY]


