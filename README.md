# harishartanto/.github

Shared community health files, commit message conventions, and reusable GitHub
Actions workflows for repositories under `harishartanto`.

## Contents

- [`CONTRIBUTING.md`](CONTRIBUTING.md) — shared Conventional Commits v1.0.0
  baseline and self-contained commit rules.
- [`scripts/check_commit_messages.py`](scripts/check_commit_messages.py) —
  zero-dependency Python 3.9+ commit message validator (`--stdin`, git range,
  or `--push <before> <after>`).
- [`.github/workflows/check-commits.yml`](.github/workflows/check-commits.yml)
  — reusable GitHub Actions workflow (`workflow_call`) to enforce commit
  messages in CI.

## Usage in other repositories

Call the reusable workflow from `.github/workflows/ci.yml`:

```yaml
jobs:
  commit-messages:
    uses: harishartanto/.github/.github/workflows/check-commits.yml@main
    with:
      forbid_issue_prefix: HAR # optional
```

Or run the validator locally against a candidate commit message:

```bash
python3 ~/dingcoding/.github/scripts/check_commit_messages.py --stdin < commit-msg.txt
```
