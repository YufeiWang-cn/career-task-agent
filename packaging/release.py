"""Verify the exact native packages from one build before publishing its tag."""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
REPO = "YufeiWang-cn/career-task-agent"
BRANCH = "master_wyf"
BASE = f"https://github.com/{REPO}/releases"


def packages(version):
    return {
        "windows-x64": f"CareerTask-Setup-{version}.exe",
        "windows-arm64": f"CareerTask-Setup-{version}-arm64.exe",
        "macos-x86_64": f"CareerTask-{version}-macos-x86_64.dmg",
        "macos-arm64": f"CareerTask-{version}-macos-arm64.dmg",
        "linux-amd64": f"CareerTask-{version}-linux-amd64.deb",
        "linux-arm64": f"CareerTask-{version}-linux-arm64.deb",
        "linux-jammy-arm64": f"CareerTask-{version}-linux-jammy-arm64.deb",
    }


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def api(path):
    return json.loads(subprocess.check_output(["gh", "api", f"repos/{REPO}/{path}"]))


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_files(root, version):
    manifest = {}
    for platform, name in packages(version).items():
        folder = root / ("CareerTask-" + platform)
        binary = folder / name
        sidecar = folder / (name + ".sha256")
        require(set(folder.iterdir()) == {binary, sidecar}, f"Unexpected files in {folder}")
        for path in (binary, sidecar):
            require(path.is_file() and not path.is_symlink() and path.stat().st_size,
                    f"Expected a regular non-empty file: {path}")
            manifest[path] = sha256(path)
        line = f"{manifest[binary]}  {name}"
        require(sidecar.read_text(encoding="ascii").splitlines() == [line], f"Bad SHA-256: {name}")
        print(line, flush=True)
    return manifest


def validate_updates(version, manifest):
    # Exercise the actual update client with the filenames that passed installation.
    sys.path.insert(0, str(ROOT / "src"))
    from deepseek_agent import updates

    tag = "v" + version
    release = dict(
        tag_name=tag, draft=False, prerelease=False, html_url=f"{BASE}/tag/{tag}",
        assets=[dict(name=file.name, state="uploaded", size=file.stat().st_size,
                     browser_download_url=f"{BASE}/download/{tag}/{file.name}") for file in manifest],
    )
    cases = (
        ("win32", "AMD64", ""), ("win32", "ARM64", ""),
        ("darwin", "x86_64", ""), ("darwin", "arm64", ""),
        ("linux", "x86_64", "2.35"), ("linux", "aarch64", "2.39"),
        ("linux", "aarch64", "2.35"), ("linux", "aarch64", "2.36"),
    )
    for system, arch, glibc in cases:
        with (
            patch.object(updates, "_latest_release", return_value=release),
            patch.object(updates, "machine", return_value=arch),
            patch.object(updates, "libc_ver", return_value=("glibc", glibc)),
        ):
            info = updates.check_update("0.3.0", platform=system)
            require(info and info.version == version, f"No upgrade for {system} {arch}")
            require(updates.check_update(version, platform=system) is None, "Redundant upgrade")


def accepted_run(sha):
    query = f"branch={BRANCH}&head_sha={sha}&event=push&status=success"
    runs = api("actions/workflows/tests.yml/runs?" + query)["workflow_runs"]
    for run in runs:
        if (run["head_sha"] == sha and run["head_branch"] == BRANCH
                and run["conclusion"] == "success" and run["event"] == "push"):
            return run["id"]
    raise RuntimeError("No passing default-branch build for this exact commit")


def download(run_id, folder, version):
    expected = {"CareerTask-" + platform for platform in packages(version)}
    items = api(f"actions/runs/{run_id}/artifacts")["artifacts"]
    require(len(items) == len(expected) and {a["name"] for a in items if not a["expired"]} == expected,
            "Expected seven unexpired platform artifacts from one build")
    for name in sorted(expected):
        subprocess.run(["gh", "run", "download", str(run_id), "--repo", REPO,
                        "--name", name, "--dir", folder / name], check=True)
    manifest = verify_files(folder, version)
    validate_updates(version, manifest)
    return manifest


def make_notes(version, sha, run_id, manifest):
    text = (ROOT / "docs" / "releases" / f"v{version}.md").read_text(encoding="utf-8")
    rows = [f"[{sha[:12]}](https://github.com/{REPO}/commit/{sha}) · "
            f"[构建记录 / Build](https://github.com/{REPO}/actions/runs/{run_id})",
            "", "### SHA-256", "", "~~~text"]
    rows.extend(f"{digest}  {p.name}" for p, digest in manifest.items() if p.suffix != ".sha256")
    return text.rstrip() + "\n\n" + "\n".join(rows) + "\n~~~\n"


def publish(tag, notes, manifest):
    existing = [r for r in api("releases?per_page=100") if r["tag_name"] == tag]
    if not existing:
        subprocess.run(["gh", "release", "create", tag, "--repo", REPO, "--draft", "--verify-tag",
                        "--title", f"职行助手 CareerTask Agent {tag} · 双语桌面 / Bilingual Desktop",
                        "--notes-file", notes], check=True)
        existing = [r for r in api("releases?per_page=100") if r["tag_name"] == tag]
    require(len(existing) == 1, "Expected exactly one draft")
    draft = existing[0]
    require(draft["draft"] and draft["author"]["login"] == "github-actions[bot]"
            and draft["body"].splitlines() == notes.read_text(encoding="utf-8").splitlines(),
            "Refusing to edit a public or unrelated release")
    expected = {p.name: (p.stat().st_size, "sha256:" + digest) for p, digest in manifest.items()}
    for asset in draft["assets"]:
        require(asset["name"] in expected
                and expected[asset["name"]] == (asset["size"], asset["digest"]),
                "Draft contains an unrelated or mismatched asset")
    present = {a["name"] for a in draft["assets"]}
    for path in manifest:
        if path.name not in present:
            subprocess.run(["gh", "release", "upload", tag, path, "--repo", REPO], check=True)
    fresh = api(f"releases/{draft['id']}")
    actual = {a["name"]: (a["size"], a["digest"]) for a in fresh["assets"] if a["state"] == "uploaded"}
    require(fresh["draft"] and fresh["tag_name"] == tag and len(fresh["assets"]) == len(expected)
            and actual == expected, "Uploaded assets failed verification")
    subprocess.run(["gh", "release", "edit", tag, "--repo", REPO, "--draft=false",
                    "--prerelease=false", "--latest"], check=True)


def main():
    import tomllib

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("verify", "publish"))
    action = parser.parse_args().action
    version = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]["version"]
    require(re.fullmatch(r"\d+\.\d+\.\d+", version), "Invalid version")
    tag = "v" + version
    sha = os.environ["GITHUB_SHA"]
    require(os.environ["GITHUB_REPOSITORY"] == REPO and os.environ["GITHUB_EVENT_NAME"] == "push"
            and api(f"branches/{BRANCH}")["commit"]["sha"] == sha, "Not the current release commit")
    if action == "publish":
        require(os.environ["GITHUB_REF"] == f"refs/tags/{tag}" and api(f"commits/{tag}")["sha"] == sha,
                "Expected a matching release tag")
        run_id = accepted_run(sha)
    else:
        require(os.environ["GITHUB_REF"] == f"refs/heads/{BRANCH}", "Expected the default branch")
        run_id = int(os.environ["GITHUB_RUN_ID"])
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        manifest = download(run_id, folder, version)
        notes = folder / "release.md"
        notes.write_text(make_notes(version, sha, run_id, manifest), encoding="utf-8")
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            summary.write(notes.read_text(encoding="utf-8"))
        if action == "publish":
            publish(tag, notes, manifest)


if __name__ == "__main__":
    main()
