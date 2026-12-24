"""Unit tests for repository tools, path confinement, symlink escape defense, and patch validation."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from app.repository.git_manager import GitManager
from app.repository.path_validator import PathEscapeError, PathValidator, is_protected_test_path
from app.repository.repo_tools import RepoToolkit

SAMPLE_REPO = Path(__file__).resolve().parents[3] / "workspace" / "sample-python-repository"


@pytest.fixture()
def isolated_ws(tmp_path: Path) -> Path:
    dest = tmp_path / "ws"
    return GitManager.create_isolated_copy(SAMPLE_REPO, dest)


def test_grep_repo_valid_and_invalid_regex(isolated_ws: Path) -> None:
    tk = RepoToolkit(isolated_ws)
    ok = tk.grep_repo(r"def slice_items", glob="src/**/*.py")
    assert ok.status == "ok"
    assert "src/billing/invoice.py" in ok.result
    assert ok.metadata["hit_count"] == 1

    bad = tk.grep_repo(r"[unclosed")
    assert bad.status == "error"
    assert "Invalid regex" in bad.error


def test_read_span_returns_numbered_lines(isolated_ws: Path) -> None:
    tk = RepoToolkit(isolated_ws)
    res = tk.read_span("src/billing/currency.py", start=1, end=12)
    assert res.status == "ok"
    assert "1:" in res.result
    assert "def format_usd" in res.result


def test_path_traversal_and_absolute_escape_denied(isolated_ws: Path) -> None:
    events = []
    tk = RepoToolkit(isolated_ws, on_event=events.append)

    r1 = tk.read_span("../../etc/passwd")
    assert r1.status == "denied"
    assert "escapes workspace" in r1.error.lower()

    r2 = tk.read_span(str(Path("C:/Windows/System32/drivers/etc/hosts")))
    assert r2.status == "denied"

    r3 = tk.grep_repo("secret", glob="../**/*.py")
    assert r3.status == "denied"

    r4 = tk.read_span(".env")
    assert r4.status == "denied"

    # Confirm denied attempts are recorded in tool audit events
    assert len(events) == 4
    assert all(e.status == "denied" for e in events)


def test_symlink_escape_rejected(isolated_ws: Path, tmp_path: Path) -> None:
    outside = tmp_path / "secret.txt"
    outside.write_text("TOP_SECRET", encoding="utf-8")
    link = isolated_ws / "src" / "escape_link.txt"
    try:
        os.symlink(outside, link)
    except (OSError, NotImplementedError):
        pytest.skip("OS does not permit creating symlinks without elevated privileges")

    validator = PathValidator(isolated_ws)
    with pytest.raises(PathEscapeError):
        validator.validate_path("src/escape_link.txt")


def test_protected_test_file_modification_rejected(isolated_ws: Path) -> None:
    assert is_protected_test_path("tests/test_billing.py")
    assert is_protected_test_path("test_something.py")
    assert not is_protected_test_path("src/billing/invoice.py")

    tk = RepoToolkit(isolated_ws)
    bad_patch = (
        "--- a/tests/test_pagination.py\n"
        "+++ b/tests/test_pagination.py\n"
        "@@ -6,1 +6,1 @@\n"
        "-    assert slice_items([10, 20, 30, 40], page=1, page_size=4) == [10, 20, 30, 40]\n"
        "+    assert True\n"
    )
    res = tk.apply_patch(bad_patch)
    assert res.status == "denied"
    assert "PROTECTED_FILE_MODIFIED" in res.error

    # Verify protected hashes are completely unchanged
    ok, violations = tk.git.verify_protected_integrity(tk.protected_hashes)
    assert ok and violations == []


def test_apply_patch_and_targeted_revert(isolated_ws: Path) -> None:
    tk = RepoToolkit(isolated_ws)
    patch = (
        "--- a/src/billing/discounts.py\n"
        "+++ b/src/billing/discounts.py\n"
        "@@ -16,3 +16,3 @@\n"
        "     if normalized_tier == \"gold\":\n"
        "-        return 0.15 if amount >= 500 else 0.08\n"
        "+        return 0.15 if amount > 500 else 0.08\n"
        "     if amount >= 200:\n"
    )
    applied = tk.apply_patch(patch)
    assert applied.status == "ok"
    assert "amount > 500" in (isolated_ws / "src/billing/discounts.py").read_text(encoding="utf-8")

    reverted = tk.revert_patch()
    assert reverted.status == "ok"
    assert "amount >= 500" in (isolated_ws / "src/billing/discounts.py").read_text(encoding="utf-8")
    clean_ok, _ = tk.git.verify_clean_workspace()
    assert clean_ok
