"""Verify the exact native packages from one build before publishing its tag."""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from http.client import HTTPSConnection
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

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
    with patch.object(sys, "path", [str(ROOT / "src"), *sys.path]):
        from deepseek_agent import updates

    tag = "v" + version
    release = dict(
        tag_name=tag, draft=False, prerelease=False, html_url=f"{BASE}/tag/{tag}",
        assets=[dict(name=file.name, state="uploaded", size=file.stat().st_size,
                     digest="sha256:" + digest,
                     browser_download_url=f"{BASE}/download/{tag}/{file.name}")
                for file, digest in manifest.items()],
    )
    cases = (
        ("win32", "AMD64", ""), ("win32", "ARM64", ""),
        ("darwin", "x86_64", ""), ("darwin", "arm64", ""),
        ("linux", "x86_64", "2.35"), ("linux", "aarch64", "2.39"),
        ("linux", "aarch64", "2.35"), ("linux", "aarch64", "2.36"),
    )
    selected = set()
    for system, arch, glibc in cases:
        with (
            patch.object(updates, "_latest_release", return_value=release),
            patch.object(updates, "machine", return_value=arch),
            patch.object(updates, "libc_ver", return_value=("glibc", glibc)),
        ):
            info = updates.check_update("0.3.0", platform=system)
            require(info and info.version == version, f"No upgrade for {system} {arch}")
            require(info.download_ready, f"No verified update for {system} {arch} {glibc}")
            package, checksum = info.assets
            require(checksum.name == package.name + ".sha256", "Wrong checksum file")
            selected.add(package.name)
            require(updates.check_update(version, platform=system) is None, "Redundant upgrade")
    require(selected == set(packages(version).values()), "Not all native installers are selectable")


def accepted_run(sha):
    query = f"branch={BRANCH}&head_sha={sha}&event=push&status=success"
    runs = api("actions/workflows/tests.yml/runs?" + query)["workflow_runs"]
    for run in runs:
        if (run["head_sha"] == sha and run["head_branch"] == BRANCH
                and run["conclusion"] == "success" and run["event"] == "push"):
            return run["id"]
    raise RuntimeError("No passing default-branch build for this exact commit")


def check_candidate_source(source, head):
    """Only release metadata, documentation and publishing logic can differ."""
    require(re.fullmatch(r"[a-f0-9]{40}", source), "Invalid candidate commit")
    subprocess.run(["git", "merge-base", "--is-ancestor", source, head], check=True)
    paths = subprocess.check_output(
        ["git", "diff", "--no-renames", "--name-only", source, head], text=True,
    ).splitlines()
    allowed = {"README.md", "README.en.md", "pyproject.toml", ".github/workflows/tests.yml",
               "packaging/release.py", "packaging/test_release.py"}
    require(all(p in allowed or p.startswith(("docs/", "packaging/accepted/")) for p in paths),
            "Application or installer changed since the preview build")
    original = subprocess.check_output(["git", "show", f"{source}:pyproject.toml"])
    current = subprocess.check_output(["git", "show", f"{head}:pyproject.toml"])
    version_line = rb'(?m)^version = "[0-9]+\.[0-9]+\.[0-9]+"$'
    require(re.sub(version_line, b"", original, count=1) == re.sub(version_line, b"", current, count=1),
            "Project settings changed since the preview build")


def candidate_build(version, head, *, publish):
    record = json.loads((ROOT / "packaging" / "accepted" / f"{version}.json").read_text("utf-8"))
    source, run_id = record["commit"], record["run_id"]
    check_candidate_source(source, head)
    run = api(f"actions/runs/{run_id}")
    require(run["path"] == ".github/workflows/preview-packages.yml" and run["id"] == run_id
            and run["head_sha"] == source and run["head_branch"] == BRANCH
            and run["event"] in ("push", "workflow_dispatch") and run["conclusion"] == "success",
            "Expected the successful preview build on the default branch")
    if publish:
        jobs = api(f"actions/runs/{accepted_run(head)}/jobs")["jobs"]
        require(any(j["name"] == "核对已验收的候选安装包" and j["conclusion"] == "success" for j in jobs),
                "The tagged revision has not passed candidate verification")
    return run_id, record["sha256"]


def download(run_id, folder, version, *, expected_hashes=None):
    expected = {"CareerTask-" + platform for platform in packages(version)}
    items = api(f"actions/runs/{run_id}/artifacts")["artifacts"]
    require(len(items) == len(expected) and {a["name"] for a in items if not a["expired"]} == expected,
            "Expected seven unexpired platform artifacts from one build")
    for name in sorted(expected):
        subprocess.run(["gh", "run", "download", str(run_id), "--repo", REPO,
                        "--name", name, "--dir", folder / name], check=True)
    manifest = verify_files(folder, version)
    if expected_hashes is not None:
        require({p.name: digest for p, digest in manifest.items()} == expected_hashes,
                "Assets differ from the accepted installers or checksums")
    validate_updates(version, manifest)
    return manifest


def make_notes(version, sha, run_id, manifest):
    text = (ROOT / "docs" / "releases" / f"v{version}.md").read_text(encoding="utf-8")
    rows = [f"[{sha[:12]}](https://github.com/{REPO}/commit/{sha}) · "
            f"[构建记录 / Build](https://github.com/{REPO}/actions/runs/{run_id})",
            "", "### SHA-256", "", "~~~text"]
    rows.extend(f"{digest}  {p.name}" for p, digest in manifest.items() if p.suffix != ".sha256")
    return text.rstrip() + "\n\n" + "\n".join(rows) + "\n~~~\n"


def write_api(method, path, **fields):
    return json.loads(subprocess.check_output(
        ["gh", "api", "--method", method, f"repos/{REPO}/{path}", "--input", "-"],
        input=json.dumps(fields).encode(),
    ))


def upload(draft, path):
    # Draft browser URLs can be temporary. Use the returned upload endpoint,
    # restricted to this repository and release, without following redirects.
    endpoint = f"/repos/{REPO}/releases/{draft['id']}/assets"
    require(draft["upload_url"].split("{")[0] == "https://uploads.github.com" + endpoint,
            "Unexpected release upload endpoint")
    connection = HTTPSConnection("uploads.github.com", timeout=180)
    try:
        with path.open("rb") as stream:
            connection.request("POST", endpoint + "?name=" + quote(path.name, safe=""), stream, {
                "Authorization": "Bearer " + os.environ["GH_TOKEN"],
                "Content-Type": "application/octet-stream",
                "Content-Length": str(path.stat().st_size),
                "User-Agent": "CareerTask-release",
            })
        with connection.getresponse() as response:
            require(response.status == 201, f"Upload failed for {path.name}: HTTP {response.status}")
            require(json.load(response)["name"] == path.name, "Unexpected uploaded asset name")
    finally:
        connection.close()


def update_release(draft, tag):
    return write_api("PATCH", f"releases/{draft['id']}", tag_name=tag, draft=False,
                     prerelease=False, make_latest="true")


def publish(tag, notes, manifest, *, resume=False):
    title = f"职行助手 CareerTask Agent {tag} · 双语桌面 / Bilingual Desktop"
    text = notes.read_text(encoding="utf-8")
    existing = [r for r in api("releases?per_page=100") if r["tag_name"] == tag]
    if not existing and not resume:
        # Use the creation response directly. A list read immediately after a
        # successful POST may not include the new draft yet.
        existing = [write_api("POST", "releases", tag_name=tag, name=title, body=text, draft=True)]
    require(len(existing) == 1, f"Expected exactly one release for {tag}, found {len(existing)}")
    draft = existing[0]
    expected = {p.name: (p.stat().st_size, "sha256:" + digest) for p, digest in manifest.items()}

    def checked_assets(item):
        require(item["draft"] and item["id"] == draft["id"] and item["tag_name"] == tag
                and item["author"]["login"] == "github-actions[bot]" and item["name"] == title
                and item["body"].splitlines() == text.splitlines(),
                "Refusing to edit a public or unrelated release")
        present = set()
        for asset in item["assets"]:
            name = asset["name"]
            require(name not in present and name in expected and asset["state"] == "uploaded"
                    and expected[name] == (asset["size"], asset["digest"]),
                    "Draft contains an unrelated or mismatched asset")
            present.add(name)
        return present

    present = checked_assets(draft)
    for path in manifest:
        if path.name not in present:
            upload(draft, path)
    for delay in (0, 2, 4, 8):
        if delay:
            time.sleep(delay)
        fresh = api(f"releases/{draft['id']}")
        if checked_assets(fresh) == set(expected):
            break
    else:
        raise RuntimeError("Uploaded assets failed verification")
    published = update_release(fresh, tag)
    require(published["id"] == draft["id"] and published["tag_name"] == tag
            and not published["draft"] and not published["prerelease"], "Release not public")
    print(f"{BASE}/tag/{tag}", flush=True)


def resume_target(tag, head):
    # Only a follow-up that changes release tooling can use the accepted build.
    target = api(f"commits/{tag}")["sha"]
    parents = subprocess.check_output(["git", "rev-list", "--parents", "-1", head], text=True)
    require(parents.split() == [head, target], "Expected the tagged commit as the only parent")
    diff = subprocess.check_output(
        ["git", "diff", "--no-renames", "--name-only", target, head], text=True,
    )
    allowed = {".github/workflows/tests.yml", "packaging/release.py", "packaging/test_release.py"}
    require(set(diff.splitlines()) <= allowed, "Application or installer changed since acceptance")
    return target


def main():
    import tomllib

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("verify", "publish", "resume"))
    parser.add_argument("--candidate", action="store_true", help="Reuse a pinned, verified preview build")
    args = parser.parse_args()
    action = args.action
    version = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]["version"]
    require(re.fullmatch(r"\d+\.\d+\.\d+", version), "Invalid version")
    tag = "v" + version
    sha = os.environ["GITHUB_SHA"]
    require(os.environ["GITHUB_REPOSITORY"] == REPO and os.environ["GITHUB_EVENT_NAME"] == "push"
            and api(f"branches/{BRANCH}")["commit"]["sha"] == sha, "Not the current release commit")
    if action == "publish":
        require(os.environ["GITHUB_REF"] == f"refs/tags/{tag}" and api(f"commits/{tag}")["sha"] == sha,
                "Expected a matching release tag")
    else:
        require(os.environ["GITHUB_REF"] == f"refs/heads/{BRANCH}", "Expected the default branch")
        if action == "resume":
            sha = resume_target(tag, sha)
    expected_hashes = None
    if args.candidate:
        run_id, expected_hashes = candidate_build(version, sha, publish=action != "verify")
        require(isinstance(expected_hashes, dict), "Missing accepted SHA-256 manifest")
    elif action == "verify":
        run_id = int(os.environ["GITHUB_RUN_ID"])
    else:
        run_id = accepted_run(sha)
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        manifest = download(run_id, folder, version, expected_hashes=expected_hashes)
        notes = folder / "release.md"
        notes.write_text(make_notes(version, sha, run_id, manifest), encoding="utf-8")
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            summary.write(notes.read_text(encoding="utf-8"))
        if action in ("publish", "resume"):
            require(api(f"commits/{tag}")["sha"] == sha, "Release tag changed")
            publish(tag, notes, manifest, resume=action == "resume")


if __name__ == "__main__":
    main()
