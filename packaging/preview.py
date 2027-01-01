"""Stage the next test package and its published upgrade baseline on a disposable runner."""

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from release import BASE, BRANCH, REPO, ROOT, packages, require, sha256

BASELINE = "0.4.1"
PREVIEW = "0.4.2"
# Pin the old installers independently of their download location.
DIGESTS = {
    "windows-x64": "74796efa11b8a0475879058398c548617180c18f31b7bb4b3c4568c865a86dbb",
    "windows-arm64": "03304f7df3553b8a7b8b2cf5e776ade66614c5610532759a349f1c6b79c25e7f",
    "macos-x86_64": "a2c07ed049fea012aecc246254a33ea3095b6f6843f4091c0ce7d09da7667ac8",
    "macos-arm64": "d04c2b0ce7af9f2d3e574852e242142fab47780d62b3bc1c92c6b0e54c37b173",
    "linux-amd64": "9fac7969964f404dc490d89db4a9728351fa746a4bf7cbe925c72b8b7b229fd8",
    "linux-arm64": "4e7a1eda6b5c5992356008c670ce4ddd7a353c8df5097b16f9e6c44e6ba5878e",
    "linux-jammy-arm64": "60844314f6d4c10ce16b832e2ab07254cca7f7da6dcede74d4cd8f719db2c4b5",
}


def stage(project, previous, target):
    require(previous.name == packages(BASELINE)[target] and sha256(previous) == DIGESTS[target],
            "Unexpected baseline name or SHA-256")
    before = project.read_bytes()
    marker = f'version = "{BASELINE}"'.encode()
    require(before.count(marker) == 1, "Review baseline and preview versions before rebuilding")
    project.write_bytes(before.replace(marker, f'version = "{PREVIEW}"'.encode()))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("target", choices=DIGESTS)
    target = parser.parse_args().target
    require(os.getenv("GITHUB_ACTIONS") == "true" and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted"
            and os.getenv("GITHUB_REPOSITORY") == REPO and os.getenv("GITHUB_REF") == f"refs/heads/{BRANCH}"
            and os.getenv("GITHUB_EVENT_NAME") in ("push", "workflow_dispatch"),
            "Preview builds require an isolated runner on the default branch")
    temp = Path(tempfile.mkdtemp(dir=os.environ["RUNNER_TEMP"]))
    previous = temp / packages(BASELINE)[target]
    subprocess.run([
        "curl", "--proto", "=https", "--proto-redir", "=https", "-fsSL",
        "--retry", "3", "--max-time", "180", f"{BASE}/download/v{BASELINE}/{previous.name}",
        "-o", str(previous),
    ], check=True)
    stage(ROOT / "pyproject.toml", previous, target)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        print(f"baseline={previous}", file=output)
    print(f"Verified {previous.name} ({DIGESTS[target]}). Staged {PREVIEW} for testing only.")


if __name__ == "__main__":
    main()
