# Lessons Learned

_(Updated as corrections are made)_

## 2026-02-16
- **NEVER delete user data files (completed.txt, results/, etc.) during testing.** Use a separate temp directory or `--wet-limit` to scope tests. Wiped 3,281 checkpoint entries by running `rm -f data/completed.txt` carelessly.
