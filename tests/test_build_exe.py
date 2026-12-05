"""Verify the frozen build spec, hashed dependencies and asset generation."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import venv
import zipfile

from tools.build_exe import build_process_environment, install_build_requirements
from tools import build_exe


class BuildChannelTests(unittest.TestCase):
    def test_channel_is_regenerated_and_bundled_even_for_stable(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "fnthink_battery.pyw").write_text('VERSION = "1.18.0"\n', encoding="utf-8")
            (root / "updatelog.md").write_text("## [Unreleased]\nNew\n", encoding="utf-8")
            for name in ("fnthink.ico", "version_info.txt"):
                (root / name).write_bytes(b"fixture")
            work = root / "work"
            with mock.patch.object(build_exe, "ROOT", root), \
                    mock.patch.object(build_exe.subprocess, "run"):
                build_exe.freeze_python(Path(sys.executable), root / "dist", work, "pre-release")
                self.assertEqual(json.loads((work / "build-info.json").read_text(encoding="utf-8")),
                                 dict(schema=1, channel="pre-release", version="1.18.0"))
                # A stable build reusing the directory must overwrite preview identity.
                build_exe.freeze_python(Path(sys.executable), root / "dist", work)
            self.assertEqual(json.loads((work / "build-info.json").read_text(encoding="utf-8")),
                             dict(schema=1, channel="stable", version="1.18.0"))
            spec = (work / "spec/FnthinkBattery.spec").read_text(encoding="utf-8")
            self.assertIn(repr((str(work / "build-info.json"), "fnthink")), spec)
            self.assertIn(repr((str(root / "updatelog.md"), ".")), spec)
            # Pillow's AVIF decoder is dead weight: the app opens PNG, ICO and
            # JPEG only, and the extension alone is 7.5 MB unpacked.
            self.assertIn("'PIL.AvifImagePlugin'", spec)
            self.assertIn("'PIL._avif'", spec)
            self.assertIn('"avif" not in entry[0].lower()', spec)
            self.assertFalse((root / "fnthink/build-info.json").exists())

    def test_invalid_channel_or_source_version_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with mock.patch.object(build_exe, "ROOT", root):
                with self.assertRaises(ValueError):
                    build_exe.write_build_info(root / "work", "preview")
                for text in ('VERSION = "1.18.0-pre"\n', 'VERSION = "1.18.0"\nVERSION = "1.19.0"\n'):
                    (root / "fnthink_battery.pyw").write_text(text, encoding="utf-8")
                    with self.assertRaises(ValueError):
                        build_exe.write_build_info(root / "work", "stable")

    def test_workflow_channel_is_explicit_only_for_pre_release(self):
        preview = (build_exe.ROOT / ".github/workflows/prerelease.yml").read_text(encoding="utf-8")
        stable = (build_exe.ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
        self.assertIn("python tools/build_exe.py --channel pre-release", preview)
        self.assertNotIn("--channel pre-release", stable)
        self.assertIn("python tools/build_exe.py", stable)

    def test_cli_defaults_stable_and_passes_only_an_explicit_preview(self):
        with tempfile.TemporaryDirectory() as temp:
            for options, expected in (([], "stable"), (["--channel", "pre-release"], "pre-release")):
                with self.subTest(options=options), \
                        mock.patch.object(sys, "argv", ["build_exe.py", "--prepare-local-build",
                            "--workpath", temp, *options]), \
                        mock.patch.object(build_exe.venv, "EnvBuilder"), \
                        mock.patch.object(build_exe, "install_build_requirements"), \
                        mock.patch.object(build_exe, "verify_tk"), \
                        mock.patch.object(build_exe, "generate_assets"), \
                        mock.patch.object(build_exe, "freeze_python") as freeze:
                    build_exe.main()
                self.assertEqual(freeze.call_args.args[-1], expected)


class HashedBuildRequirementsTests(unittest.TestCase):
    def test_dependency_failure_never_runs_packager_or_replaces_previous_output(self):
        with tempfile.TemporaryDirectory(prefix="fnthink build failure ") as temp:
            root = Path(temp)
            for name in ("fnthink.ico", "version_info.txt"):
                (root / name).write_bytes(b"test-owned")
            dist = root / "dist"
            dist.mkdir()
            previous = dist / "previous.exe"
            previous.write_bytes(b"previous output")
            work = root / "work"
            with mock.patch.object(build_exe, "ROOT", root), mock.patch.object(sys, "argv", [
                    "build_exe.py", "--distpath", str(dist), "--workpath", str(work)]), \
                    mock.patch.object(build_exe.venv, "EnvBuilder"), \
                    mock.patch.object(build_exe, "install_build_requirements",
                                      side_effect=subprocess.CalledProcessError(1, ["pip", "hash mismatch"])), \
                    mock.patch.object(build_exe.subprocess, "run") as run:
                with self.assertRaises(subprocess.CalledProcessError):
                    build_exe.main()
                run.assert_not_called()
            self.assertEqual(previous.read_bytes(), b"previous output")
            self.assertFalse(list(work.glob("build-environment-*")))

    def test_pip_inputs_ignore_developer_configuration(self):
        with mock.patch.dict(os.environ, {"PIP_EXTRA_INDEX_URL": "https://private.invalid/",
                                         "PIP_NO_VERIFY": "anything"}):
            env = build_process_environment()
        self.assertEqual(env["PIP_CONFIG_FILE"], os.devnull)
        self.assertFalse(any(key.upper().startswith("PIP_") and key != "PIP_CONFIG_FILE" for key in env))
        with mock.patch("tools.build_exe.subprocess.run") as run:
            install_build_requirements(Path("build-python.exe"), Path("requirements-build.txt"))
        command = run.call_args.args[0]
        self.assertIn("--require-hashes", command)
        self.assertIn("--only-binary=:all:", command)
        self.assertIn("https://pypi.org/simple", command)
        self.assertTrue(run.call_args.kwargs["check"])

    def install_fixture(self, hash_kind):
        with tempfile.TemporaryDirectory(prefix="fnthink hashed build ") as temp:
            root = Path(temp)
            wheels = root / "wheels"
            wheels.mkdir()
            wheel = wheels / "fnthink_build_probe-1.0-py3-none-any.whl"
            with zipfile.ZipFile(wheel, "w") as archive:
                archive.writestr("fnthink_build_probe/__init__.py", "VALUE = 'test-owned'\n")
                archive.writestr("fnthink_build_probe-1.0.dist-info/METADATA",
                                 "Metadata-Version: 2.1\nName: fnthink-build-probe\nVersion: 1.0\n")
                archive.writestr("fnthink_build_probe-1.0.dist-info/WHEEL",
                                 "Wheel-Version: 1.0\nGenerator: FnthinkBattery offline test\nRoot-Is-Purelib: true\nTag: py3-none-any\n")
                archive.writestr("fnthink_build_probe-1.0.dist-info/RECORD", "")
            digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
            suffix = "" if hash_kind == "missing" else " --hash=sha256:" + (
                digest if hash_kind == "valid" else "0" * 64)
            requirements = root / "requirements.txt"
            requirements.write_text("fnthink-build-probe==1.0" + suffix + "\n", encoding="utf-8")
            environment = root / "venv"
            venv.EnvBuilder(with_pip=True).create(environment)
            python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
            if hash_kind == "valid":
                install_build_requirements(python, requirements, wheels)
            else:
                with self.assertRaises(subprocess.CalledProcessError):
                    install_build_requirements(python, requirements, wheels)
            result = subprocess.run([str(python), "-I", "-c",
                                     "import importlib.util; print(importlib.util.find_spec('fnthink_build_probe') is not None)"],
                                    check=True, capture_output=True, text=True)
            self.assertEqual(result.stdout.strip(), str(hash_kind == "valid"))

    def test_offline_wheel_with_valid_committed_hash_installs(self):
        self.install_fixture("valid")

    def test_offline_wheel_with_altered_hash_is_refused(self):
        self.install_fixture("altered")

    def test_offline_wheel_without_hash_is_refused(self):
        self.install_fixture("missing")


class LocalBuildPreparationTests(unittest.TestCase):
    def test_batch_entrypoint_uses_verified_builder_without_ambient_install(self):
        batch = (build_exe.ROOT / "scripts/build_exe.bat").read_text(encoding="utf-8")
        python_commands = [line for line in batch.splitlines() if line.startswith("python ")]
        self.assertEqual(python_commands, [r"python tools\build_exe.py --prepare-local-build"])
        self.assertNotIn("pip install", batch)

    def test_missing_tk_is_rejected_before_asset_generation(self):
        failure = subprocess.CompletedProcess(["python"], 1, "", "Can't find a usable init.tcl")
        with mock.patch.object(build_exe.subprocess, "run", return_value=failure):
            with self.assertRaisesRegex(RuntimeError, "cannot create a Tk window"):
                build_exe.verify_tk(Path("python.exe"))

    def test_assets_use_the_verified_python(self):
        python = Path("verified/python.exe")
        with mock.patch.object(build_exe.subprocess, "run") as run:
            build_exe.generate_assets(python)
        self.assertEqual(len(run.call_args_list), 2)
        for call in run.call_args_list:
            self.assertEqual(call.args[0][:2], [str(python), "-I"])
            self.assertTrue(call.kwargs["check"])
        self.assertEqual(Path(run.call_args_list[0].args[0][2]).name, "make_icon.py")
        self.assertEqual(Path(run.call_args_list[1].args[0][2]).name, "make_version.py")

    def test_local_build_verifies_once_then_prepares_and_freezes_with_same_python(self):
        with tempfile.TemporaryDirectory(prefix="fnthink local build ") as temp:
            root = Path(temp)
            events = []
            with mock.patch.object(build_exe, "ROOT", root), mock.patch.object(sys, "argv", [
                    "build_exe.py", "--prepare-local-build", "--workpath", str(root / "work")]), \
                    mock.patch.object(build_exe.venv, "EnvBuilder") as builder, \
                    mock.patch.object(build_exe, "install_build_requirements",
                                      side_effect=lambda python, *_: events.append(("verify", python))), \
                    mock.patch.object(build_exe, "verify_tk"), \
                    mock.patch.object(build_exe, "generate_assets",
                                      side_effect=lambda python, *_: events.append(("prepare", python))), \
                    mock.patch.object(build_exe, "freeze_python",
                                      side_effect=lambda python, *_: events.append(("freeze", python))):
                build_exe.main()
            builder.assert_called_once_with(with_pip=True)
            builder.return_value.create.assert_called_once()
            self.assertEqual([event for event, _ in events], ["verify", "prepare", "freeze"])
            self.assertEqual(len({python for _, python in events}), 1)
            self.assertFalse(list((root / "work").glob("build-environment-*")))

    def test_local_dependency_failure_does_not_prepare_or_freeze(self):
        with tempfile.TemporaryDirectory(prefix="fnthink local failure ") as temp:
            root = Path(temp)
            with mock.patch.object(build_exe, "ROOT", root), mock.patch.object(sys, "argv", [
                    "build_exe.py", "--prepare-local-build", "--workpath", str(root / "work")]), \
                    mock.patch.object(build_exe.venv, "EnvBuilder"), \
                    mock.patch.object(build_exe, "install_build_requirements",
                                      side_effect=subprocess.CalledProcessError(1, ["pip", "hash mismatch"])), \
                    mock.patch.object(build_exe, "generate_assets") as prepare, \
                    mock.patch.object(build_exe, "freeze_python") as freeze:
                with self.assertRaises(subprocess.CalledProcessError):
                    build_exe.main()
                prepare.assert_not_called()
                freeze.assert_not_called()

    def test_asset_failure_stops_packaging(self):
        with tempfile.TemporaryDirectory(prefix="fnthink asset build failure ") as temp:
            root = Path(temp)
            with mock.patch.object(build_exe, "ROOT", root), mock.patch.object(sys, "argv", [
                    "build_exe.py", "--prepare-local-build", "--workpath", str(root / "work")]), \
                    mock.patch.object(build_exe.venv, "EnvBuilder"), \
                    mock.patch.object(build_exe, "install_build_requirements"), \
                        mock.patch.object(build_exe, "verify_tk"), \
                    mock.patch.object(build_exe.subprocess, "run", side_effect=[subprocess.CalledProcessError(
                        1, ["python", "make_icon.py"])]), \
                    mock.patch.object(build_exe, "freeze_python") as freeze:
                with self.assertRaises(subprocess.CalledProcessError):
                    build_exe.main()
                freeze.assert_not_called()


if __name__ == "__main__":
    unittest.main()
