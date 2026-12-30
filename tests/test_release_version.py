"""The same version contract applies on PRs and before tagged publication."""
from pathlib import Path
import runpy

import pytest


release = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/release/check_version.py"))
check = release["check_identity"]
changes = "## [Unreleased]\n\n### 2.3.0 development · New workflow\n\n## [2.2.1] — 2026-01-01\n"


@pytest.mark.parametrize("suffix", [".dev1", "a1", "b2", "rc3", ""])
def test_all_builds_share_the_final_release_milestone(suffix):
    assert release["release_line"]("0.8.0" + suffix) == "0.8.0"


def test_development_build_must_be_identifiable_and_unpublishable():
    check("2.3.0.dev1", changes)
    with pytest.raises(ValueError, match="cannot be published"):
        check("2.3.0.dev1", changes, "v2.3.0.dev1")
    with pytest.raises(ValueError, match="Unreleased"):
        check("2.4.0.dev0", changes)
    with pytest.raises(ValueError, match="already"):
        check("2.3.0.dev0", changes + "## [2.3.0]\n")


@pytest.mark.parametrize("version", ["2.3.0a1", "2.3.0b1", "2.3.0rc1", "2.3.0"])
def test_release_requires_its_own_changelog_entry_and_matching_tag(version):
    notes = f"## [Unreleased]\n\n## [{version}] — 2026-01-02\n\n## [2.2.1]\n"
    check(version, notes, "v" + version)
    with pytest.raises(ValueError, match="Expected tag"):
        check(version, notes, "v2.2.1")
    with pytest.raises(ValueError, match="latest changelog"):
        check(version, changes, "v" + version)
    with pytest.raises(ValueError, match="latest changelog"):
        check(version, notes + f"## [{version}]\n")


def test_development_heading_must_be_unique_and_standalone():
    with pytest.raises(ValueError, match="Unreleased"):
        check("2.3.0.dev2", changes.replace("###", "See ###"))
    with pytest.raises(ValueError, match="Unreleased"):
        check("2.3.0.dev2", changes.replace("###", "### 2.3.0 development\n###"))


def test_candidate_after_final_is_rejected():
    with pytest.raises(ValueError, match="already"):
        check("2.3.0rc1", "## [2.3.0rc1]\n## [2.3.0]\n")


def test_only_verified_artifacts_can_be_uploaded(tmp_path):
    for name in ("sheaf_ai-2.3.0-py3-none-any.whl", "sheaf_ai-2.3.0.tar.gz", "old.zip"):
        (tmp_path / name).touch()
    with pytest.raises(ValueError, match="clean directory"):
        release["check_dist"](tmp_path, "2.3.0")
