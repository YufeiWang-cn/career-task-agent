"""Exercise package verification and draft recovery without GitHub access."""

import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("release", Path(__file__).with_name("release.py"))
assert spec is not None and spec.loader is not None
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)

VERSION = "0.4.1"
TAG = "v" + VERSION


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.notes = self.root / "notes.md"
        self.notes.write_text("发布说明\nRelease notes\n", encoding="utf-8")
        self.manifest = {}
        self.assets = []
        for platform, name in release.packages(VERSION).items():
            folder = self.root / ("CareerTask-" + platform)
            folder.mkdir()
            binary, checksum = folder / name, folder / (name + ".sha256")
            binary.write_bytes(name.encode("ascii"))
            digest = hashlib.sha256(binary.read_bytes()).hexdigest()
            checksum.write_text(f"{digest}  {name}\n", encoding="ascii")
            for path in (binary, checksum):
                sha = hashlib.sha256(path.read_bytes()).hexdigest()
                self.manifest[path] = sha
                self.assets.append(dict(name=path.name, size=path.stat().st_size,
                                        digest="sha256:" + sha, state="uploaded"))
        self.draft = dict(
            id=42, tag_name=TAG, draft=True, prerelease=False, body=self.notes.read_text("utf-8"),
            name=f"职行助手 CareerTask Agent {TAG} · 双语桌面 / Bilingual Desktop",
            author={"login": "github-actions[bot]"}, html_url=release.BASE + "/tag/untagged-abc",
            assets=self.assets[:-1],
        )

    def resume(self):
        release.publish(TAG, self.notes, self.manifest, resume=True)

    def test_update_check_requires_the_exact_installer_and_checksum_for_every_target(self):
        release.validate_updates(VERSION, self.manifest)
        for file in self.manifest:
            if file.suffix != ".sha256":
                continue
            with self.subTest(missing=file.name):
                missing = self.manifest.copy()
                del missing[file]
                with self.assertRaises(RuntimeError):
                    release.validate_updates(VERSION, missing)

    def test_creation_uses_returned_id_without_relying_on_a_second_list_read(self):
        complete = dict(self.draft, assets=self.assets)
        with (
            patch.object(release, "api", side_effect=[[], complete]) as read,
            patch.object(release, "write_api", return_value=self.draft) as create,
            patch.object(release, "upload") as upload,
            patch.object(release, "update_release", return_value=dict(complete, draft=False)),
        ):
            release.publish(TAG, self.notes, self.manifest)
            create.assert_called_once()
            upload.assert_called_once()
            self.assertEqual(read.call_args.args, ("releases/42",))

    def test_resume_only_accepts_a_direct_tooling_only_follow_up(self):
        head, target = "a" * 40, "b" * 40
        allowed = "packaging/release.py\n.github/workflows/tests.yml\n"
        with patch.object(release, "api", return_value={"sha": target}):
            with patch.object(release.subprocess, "check_output", side_effect=[head+" "+target, allowed]):
                self.assertEqual(release.resume_target(TAG, head), target)
            for parent, paths in (("c" * 40, allowed), (target, allowed + "src/app.py")):
                with patch.object(release.subprocess, "check_output", side_effect=[head+" "+parent, paths]):
                    with self.assertRaises(RuntimeError):
                        release.resume_target(TAG, head)

    def test_resume_rejects_missing_ambiguous_unrelated_or_corrupt_drafts(self):
        draft = self.draft
        cases = {
            "absent": [],
            "wrong tag": [dict(draft, tag_name="v0.3.0")],
            "ambiguous": [draft, dict(draft, id=43)],
            "author": [dict(draft, author={"login": "another-user"})],
            "public": [dict(draft, draft=False)],
            "title": [dict(draft, name="different")],
            "notes": [dict(draft, body="different")],
            "duplicate file": [dict(draft, assets=self.assets[:1] * 2)],
            "partial file": [dict(draft, assets=[dict(self.assets[0], state="starter")])],
            "corrupt": [dict(draft, assets=[dict(self.assets[0], digest="sha256:" + "0" * 64)])],
        }
        for case, releases in cases.items():
            with (
                self.subTest(case=case),
                patch.object(release, "api", return_value=releases),
                patch.object(release, "upload") as upload,
                patch.object(release, "update_release") as update,
            ):
                with self.assertRaises(RuntimeError):
                    self.resume()
                upload.assert_not_called()
                update.assert_not_called()

    def test_resume_uploads_only_missing_file_and_rechecks_before_publication(self):
        fresh = dict(self.draft, assets=self.assets)
        public = dict(fresh, draft=False, html_url=release.BASE + "/tag/" + TAG)
        missing = list(self.manifest)[-1]

        def api(path):
            if path.startswith("releases?"):
                return [self.draft]
            self.assertEqual(path, "releases/42")
            upload.assert_called_once_with(self.draft, missing)
            update.assert_not_called()
            return fresh

        with (
            patch.object(release, "api", side_effect=api),
            patch.object(release, "upload") as upload,
            patch.object(release, "update_release", return_value=public) as update,
        ):
            self.resume()
            update.assert_called_once_with(fresh, TAG)

    def test_changed_digest_after_upload_blocks_publication(self):
        assets = [*self.assets[:-1], dict(self.assets[-1], digest="sha256:" + "0" * 64)]
        fresh = dict(self.draft, assets=assets)
        with (
            patch.object(release, "api", side_effect=[[self.draft], fresh]),
            patch.object(release, "upload") as upload,
            patch.object(release, "update_release") as update,
        ):
            with self.assertRaises(RuntimeError):
                self.resume()
            upload.assert_called_once()
            update.assert_not_called()

    def test_rejects_missing_checksum_wrong_digest_and_extra_file(self):
        binary, checksum = list(self.manifest)[:2]
        original = checksum.read_bytes()
        checksum.unlink()
        with self.assertRaises(RuntimeError):
            release.verify_files(self.root, VERSION)
        checksum.write_text(f"{'0' * 64}  {binary.name}\n", encoding="ascii")
        with self.assertRaises(RuntimeError):
            release.verify_files(self.root, VERSION)
        checksum.write_bytes(original)
        (binary.parent / "unexpected.txt").touch()
        with self.assertRaises(RuntimeError):
            release.verify_files(self.root, VERSION)

    def test_rejects_success_for_another_commit(self):
        run = dict(id=7, head_sha="a" * 40, head_branch=release.BRANCH,
                   event="push", conclusion="success")
        with patch.object(release, "api", return_value={"workflow_runs": [run]}):
            with self.assertRaises(RuntimeError):
                release.accepted_run("b" * 40)

    def test_candidate_rejects_changed_code_installer_and_dependencies(self):
        project = b'version = "0.4.1"\ndependencies = ["openai"]\n'
        versioned = project.replace(b"0.4.1", b"0.4.2")
        source, head = "a" * 40, "b" * 40
        allowed = "README.md\ndocs/releases/v0.4.2.md\npyproject.toml\n"
        with patch.object(release.subprocess, "run") as git:
            with patch.object(release.subprocess, "check_output", side_effect=[allowed, project, versioned]):
                release.check_candidate_source(source, head)
            git.assert_called_once_with(["git", "merge-base", "--is-ancestor", source, head], check=True)
            for path, current in (("src/main.py", versioned), ("packaging/windows/build.ps1", versioned),
                                  ("", versioned.replace(b"openai", b"other"))):
                with (
                    self.subTest(path=path),
                    patch.object(release.subprocess, "check_output", side_effect=[allowed + path, project, current]),
                    self.assertRaises(RuntimeError),
                ):
                    release.check_candidate_source(source, head)

    def test_candidate_requires_the_original_build_and_verified_release_commit(self):
        source, head = "a" * 40, "b" * 40
        directory = self.root / "packaging" / "accepted"
        directory.mkdir(parents=True)
        record = dict(commit=source, run_id=123, sha256={"demo": "digest"})
        (directory / "0.4.2.json").write_text(json.dumps(record), encoding="utf-8")
        run = dict(id=123, path=".github/workflows/preview-packages.yml", head_sha=source,
                   head_branch=release.BRANCH, event="push", conclusion="success")
        with (
            patch.object(release, "ROOT", self.root),
            patch.object(release, "check_candidate_source") as check,
            patch.object(release, "accepted_run", return_value=456) as accepted,
            patch.object(release, "api") as api,
        ):
            api.return_value = run
            self.assertEqual(release.candidate_build("0.4.2", head, publish=False), (123, record["sha256"]))
            check.assert_called_once_with(source, head)
            accepted.assert_not_called()
            for key, bad in (("id", 321), ("path", "tests.yml"), ("head_sha", head), ("head_branch", "other"),
                             ("event", "pull_request"), ("conclusion", "failure")):
                api.return_value = dict(run, **{key: bad})
                with self.subTest(key=key), self.assertRaises(RuntimeError):
                    release.candidate_build("0.4.2", head, publish=False)
            job = dict(name="核对已验收的候选安装包", conclusion="success")
            for jobs in ([], [dict(job, conclusion="skipped")], [dict(job, name="Python")]):
                api.side_effect = [run, {"jobs": jobs}]
                with self.assertRaises(RuntimeError):
                    release.candidate_build("0.4.2", head, publish=True)
            api.side_effect = [run, {"jobs": [job]}]
            release.candidate_build("0.4.2", head, publish=True)
            accepted.assert_called_with(head)
            api.assert_called_with("actions/runs/456/jobs")

    def test_candidate_requires_exact_bytes_even_with_a_matching_local_checksum(self):
        pins = {p.name: digest for p, digest in self.manifest.items()}
        items = [dict(name="CareerTask-" + key, expired=False) for key in release.packages(VERSION)]
        with (
            patch.object(release, "api", return_value={"artifacts": items}),
            patch.object(release.subprocess, "run"),
            patch("builtins.print"),
        ):
            release.download(42, self.root, VERSION, expected_hashes=pins)
            binary, checksum = list(self.manifest)[:2]
            binary.write_bytes(b"rebuilt")
            checksum.write_text(f"{release.sha256(binary)}  {binary.name}\n", encoding="ascii")
            with self.assertRaisesRegex(RuntimeError, "Assets differ"):
                release.download(42, self.root, VERSION, expected_hashes=pins)


if __name__ == "__main__":
    unittest.main()
