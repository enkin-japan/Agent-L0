# S1 变异证明

源文件 sha256 1511521e74ad21fd22fa122681cafd8a3d2c61a1c84e8f4502f0f8f141c3280f

## M1a — write_secret 回到旧写法：write_text 直写目标 + 事后 chmod
- 结果：RED；3 failed in 1.78s
- 复原哈希一致：True
  - FAILED tests/test_secrets_store.py::test_write_failure_midway_keeps_original_and_leaves_no_temp[write]

  - FAILED tests/test_secrets_store.py::test_write_failure_midway_keeps_original_and_leaves_no_temp[fsync]

  - FAILED tests/test_secrets_store.py::test_write_failure_midway_keeps_original_and_leaves_no_temp[replace]


## M1b — _write_lines_atomic 直写目标（O_TRUNC 截断后写，无临时文件、失败不清理）
- 结果：RED；4 failed in 0.15s
- 复原哈希一致：True
  - FAILED tests/test_secrets_store.py::test_write_failure_midway_keeps_original_and_leaves_no_temp[write]

  - FAILED tests/test_secrets_store.py::test_write_failure_midway_keeps_original_and_leaves_no_temp[fsync]

  - FAILED tests/test_secrets_store.py::test_write_failure_midway_keeps_original_and_leaves_no_temp[replace]

  - FAILED tests/test_secrets_store.py::test_delete_failure_midway_keeps_original


## M2a — 临时文件创建时去掉 mode 参数（缺省 0o777 & ~umask）
- 结果：RED；1 failed in 0.25s
- 复原哈希一致：True
  - FAILED tests/test_secrets_store.py::test_new_secrets_file_is_0600_from_creation_under_permissive_umask


## M2b — 临时文件创建 mode 改 0o644
- 结果：RED；1 failed in 0.14s
- 复原哈希一致：True
  - FAILED tests/test_secrets_store.py::test_new_secrets_file_is_0600_from_creation_under_permissive_umask


## M3 — _validate 里的保留名检查删掉（_key_value 纵深保留）
- 结果：RED；18 failed in 0.26s
- 复原哈希一致：True
  - FAILED tests/test_secrets_store.py::test_validate_rejects_reserved_auth_env[MAIL_SMTP_PASSWORD]

  - FAILED tests/test_secrets_store.py::test_validate_rejects_reserved_auth_env[SEARCH_API_KEY_X]

  - FAILED tests/test_secrets_store.py::test_validate_rejects_reserved_auth_env[mail_smtp_password]

  - FAILED tests/test_secrets_store.py::test_validate_rejects_reserved_auth_env[ MAIL_SMTP_PASSWORD ]

  - FAILED tests/test_secrets_store.py::test_validate_rejects_reserved_auth_env[SEARCH_API_KEY_BRAVE_A1B2C3]

  - FAILED tests/test_secrets_store.py::test_validate_rejects_reserved_auth_env[search_api_key_y]

  - FAILED tests/test_secrets_store.py::test_entry_tool_call_register_api_tool_rejects_reserved[MAIL_SMTP_PASSWORD]

  - FAILED tests/test_secrets_store.py::test_entry_tool_call_register_api_tool_rejects_reserved[SEARCH_API_KEY_X]

  - FAILED tests/test_secrets_store.py::test_entry_http_save_rejects_reserved[MAIL_SMTP_PASSWORD]

  - FAILED tests/test_secrets_store.py::test_entry_http_save_rejects_reserved[SEARCH_API_KEY_X]

  - FAILED tests/test_secrets_store.py::test_entry_http_patch_rejects_reserved[MAIL_SMTP_PASSWORD]

  - FAILED tests/test_secrets_store.py::test_entry_http_patch_rejects_reserved[SEARCH_API_KEY_X]

  - FAILED tests/test_secrets_store.py::test_entry_http_test_call_rejects_reserved[MAIL_SMTP_PASSWORD]

  - FAILED tests/test_secrets_store.py::test_entry_http_test_call_rejects_reserved[SEARCH_API_KEY_X]

  - FAILED tests/test_secrets_store.py::test_entry_pending_confirm_rejects_reserved[MAIL_SMTP_PASSWORD]

  - FAILED tests/test_secrets_store.py::test_entry_pending_confirm_rejects_reserved[SEARCH_API_KEY_X]

  - FAILED tests/test_secrets_store.py::test_entry_startup_persisted_reserved_decl_fails_closed[MAIL_SMTP_PASSWORD]

  - FAILED tests/test_secrets_store.py::test_entry_startup_persisted_reserved_decl_fails_closed[SEARCH_API_KEY_X]


## M3k — _key_value 的纵深保留名检查删掉
- 结果：RED；2 failed in 0.15s
- 复原哈希一致：True
  - FAILED tests/test_secrets_store.py::test_synth_class_bypassing_validate_never_reads_reserved_secret[MAIL_SMTP_PASSWORD]

  - FAILED tests/test_secrets_store.py::test_synth_class_bypassing_validate_never_reads_reserved_secret[SEARCH_API_KEY_X]


## M4 — SEARCH_API_KEY_ 前缀匹配收窄为整名相等
- 结果：RED；4 failed, 4 passed in 0.15s
- 复原哈希一致：True
  - FAILED tests/test_secrets_store.py::test_validate_rejects_reserved_auth_env[SEARCH_API_KEY_X]

  - FAILED tests/test_secrets_store.py::test_validate_rejects_reserved_auth_env[SEARCH_API_KEY_BRAVE_A1B2C3]

  - FAILED tests/test_secrets_store.py::test_validate_rejects_reserved_auth_env[search_api_key_y]

  - FAILED tests/test_secrets_store.py::test_entry_http_save_rejects_reserved[SEARCH_API_KEY_X]


## M5 — delete_secret 变成 no-op
- 结果：RED；4 failed in 0.16s
- 复原哈希一致：True
  - FAILED tests/test_secrets_store.py::test_delete_secret_removes_only_that_line

  - FAILED tests/test_secrets_store.py::test_old_empty_value_line_reads_as_unset_and_can_be_deleted

  - FAILED tests/test_secrets_store.py::test_provider_removal_leaves_no_empty_line

  - FAILED tests/test_secrets_store.py::test_provider_add_rollback_leaves_no_empty_line


