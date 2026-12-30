"""Check the checkout, installed CLI and built artifacts against project.version."""
from __future__ import annotations

import argparse
from email.parser import BytesParser
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import zipfile

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib


ROOT = Path(__file__).resolve().parents[2]


def project_version(root: Path = ROOT) -> str:
    with (root / "pyproject.toml").open("rb") as f:
        return tomllib.load(f)["project"]["version"]


def release_line(version: str) -> str:
    """Previews and development snapshots share a milestone with the final release."""
    match = re.fullmatch(r"(\d+\.\d+\.\d+)(?:(?:a|b|rc)\d+|\.dev\d+)?", version)
    if not match:
        raise ValueError(f"Unexpected project version {version!r}")
    return match[1]


def check_identity(version: str, changes: str, tag: str | None = None) -> None:
    base = release_line(version)
    if tag is not None and tag != f"v{version}":
        raise ValueError(f"Expected tag v{version}, got {tag!r}")
    headings = re.findall(r"^## \[([^\]\n]+)\]", changes, re.MULTILINE)
    if version != base and base in headings:
        raise ValueError(f"{base} already has a release entry")
    if ".dev" in version:
        if tag is not None:
            raise ValueError("Development snapshots cannot be published")
        section = re.search(r"^## \[Unreleased\].*?(?=^## |\Z)", changes, re.MULTILINE | re.DOTALL)
        heading = rf"^### {re.escape(base)} development(?:[ \t].*)?$"
        if (headings.count("Unreleased") != 1 or not section
                or len(re.findall(heading, section.group(), re.MULTILINE)) != 1):
            raise ValueError(f"Add a {base} development heading under Unreleased")
    elif headings.count(version) != 1 or [h for h in headings if h != "Unreleased"][:1] != [version]:
        raise ValueError(f"Expected one latest changelog entry [{version}]")


def check_dist(directory: Path, version: str) -> None:
    artifacts = list(directory.iterdir())
    wheels = [p for p in artifacts if p.is_file() and p.name.endswith(".whl")]
    sources = [p for p in artifacts if p.is_file() and p.name.endswith(".tar.gz")]
    if len(artifacts) != 2 or len(wheels) != 1 or len(sources) != 1:
        raise ValueError("Provide a clean directory with one wheel and one source distribution")
    wheel, source = wheels[0], sources[0]
    if not wheel.name.startswith(f"sheaf_ai-{version}-") or source.name != f"sheaf_ai-{version}.tar.gz":
        raise ValueError("Distribution filenames disagree with project.version")
    with zipfile.ZipFile(wheel) as archive:
        metadata, = [name for name in archive.namelist() if name.endswith(".dist-info/METADATA")]
        wheel_info = archive.read(metadata)
    with tarfile.open(source, "r:gz") as archive:
        info = archive.extractfile(f"sheaf_ai-{version}/PKG-INFO")
        if info is None:
            raise ValueError("Missing source package metadata")
        source_info = info.read()
    for path, data in ((wheel, wheel_info), (source, source_info)):
        parsed = BytesParser().parsebytes(data, headersonly=True)
        if parsed.get("Name") != "sheaf-ai" or parsed.get("Version") != version:
            raise ValueError(f"Metadata mismatch in {path.name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", help="Validate a release tag, rejecting development snapshots")
    parser.add_argument("--dist", type=Path, help="Verify both artifacts from a clean build")
    args = parser.parse_args()
    version = project_version()
    check_identity(version, (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), args.tag)
    reported = subprocess.check_output(
        [sys.executable, "-m", "sheaf_ai.cli", "--version"], cwd=ROOT, encoding="utf-8"
    ).strip()
    if reported != f"Sheaf v{version}":
        raise ValueError(f"CLI reports {reported!r}, expected Sheaf v{version}. Reinstall this checkout.")
    if args.dist:
        check_dist(args.dist, version)
    print(f"Sheaf {version} version checks passed")


if __name__ == "__main__":
    main()
