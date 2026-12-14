## Summary

<!-- Briefly describe what this PR changes and why. -->

## Type of Change

- [ ] Bug fix
- [ ] New feature
- [ ] Security / privacy improvement
- [ ] Documentation / CI

## Checklist

- [ ] Zero PII, real tenant/unit names, phone numbers, National IDs, or `.env` secrets in tracked files
- [ ] `ruff check .` passes with 0 errors
- [ ] Offline tests pass (`python -m unittest -v tests/test_ui_shell.py tests/test_offline_security.py`)
- [ ] No `innerHTML`, `outerHTML`, `insertAdjacentHTML`, or inline `on*=` sinks introduced in `static/`
- [ ] SQL queries use parameterized `?` placeholders in `db.py` / `routers/`
