#!/usr/bin/env python3
"""Exercise real Deb payload assembly using isolated, synthetic install trees."""

import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]


class PackageDebsTest(unittest.TestCase):
    def assemble(self, distro, missing_package=None, include_legacy_gpu=False, omit_cpu_lib=False, with_upstream_licenses=True, only_packages=None):
        temporary = tempfile.TemporaryDirectory(prefix="scene-generation-deb-test-")
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        repo_copy = root / "repo"
        shutil.copytree(ROOT, repo_copy, ignore=shutil.ignore_patterns('.git', '.work', 'debs', '__pycache__'))
        # Exercise the actual distribution notices in positive cases and
        # explicitly simulate missing inputs for negative cases.
        for path in ("generators/cluttered_environment/LICENSE", "generators/mockamap/NOTICE"):
            self.assertGreater((repo_copy / path).stat().st_size, 100)
            if not with_upstream_licenses:
                (repo_copy / path).unlink()
        install = root / "install"
        output = root / "debs"
        prefix = install / "opt" / "ros" / distro
        # A foreign installed message tree must never be repackaged by this owner.
        packages = ["cluttered_environment", "mockamap", "xgc2_scene_runtime",
                    "xgc2_world_lidar", "xgc2_geometry_msgs"]
        python_dir = "python2.7" if distro == "melodic" else "python3"
        for package in packages:
            if package == missing_package:
                continue
            files = {
                "share/{}/package.xml".format(package): "<package/>",
                "include/{}/SceneSnapshot.h".format(package): "// fixture\n",
                "lib/pkgconfig/{}.pc".format(package): "Name: {}\n".format(package),
                "lib/lib{}.a".format(package): "archive fixture\n",
                "lib/{}/dist-packages/{}/__init__.py".format(python_dir, package): "# fixture\n",
            }
            if package == "xgc2_world_lidar":
                if omit_cpu_lib:
                    files.pop("lib/libxgc2_world_lidar.a")
                if include_legacy_gpu:
                    files["lib/libxgc2_world_lidar_cloud_gpu.a"] = "legacy gpu fixture"
            if package == "xgc2_scene_runtime":
                runtime = ROOT / "runtime/scene_runtime"
                files["lib/{}/scene_generate.py".format(package)] = (runtime / "scripts/scene_generate.py").read_text()
                files["lib/{}/dist-packages/{}/scene_sources.py".format(python_dir, package)] = (
                    runtime / "src/xgc2_scene_runtime/scene_sources.py").read_text()
            for name, content in files.items():
                path = prefix / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content)
                if path.name == "scene_generate.py":
                    path.chmod(0o755)
        environment = os.environ.copy()
        environment["ROS_DISTRO"] = distro
        environment.pop("PACKAGE_VERSION", None)
        cmd = [str(repo_copy / ".xgc2/scripts/package_debs.sh"),
               "--install-root", str(install), "--output-dir", str(output)]
        for pkg in (only_packages or ()):
            cmd.extend(["--package", pkg])
        result = subprocess.run(
            cmd,
            env=environment, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            universal_newlines=True,
        )
        return root, output, result

    def test_melodic_messages_are_no_longer_published_here(self):
        _, _, result = self.assemble("melodic")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unsupported ROS_DISTRO", result.stderr)

    def test_noetic_preserves_implementations_without_repackaging_messages(self):
        root, output, result = self.assemble("noetic")
        self.assertEqual(result.returncode, 0, result.stderr)
        actual = {subprocess.check_output(["dpkg-deb", "-f", str(deb), "Package"], universal_newlines=True).strip()
                  for deb in output.glob("*.deb")}
        self.assertEqual(actual, {"ros-noetic-xgc-" + name for name in
                                 ["cluttered-environment", "mockamap", "scene-generation", "scene-runtime",
                                  "world-lidar"]})
        expected = next(line.split()[1] for line in (ROOT / ".xgc2/product.yml").read_text().splitlines()
                        if line.strip().startswith("focal:"))
        for deb in output.glob("*.deb"):
            version = subprocess.check_output(["dpkg-deb", "-f", str(deb), "Version"], universal_newlines=True)
            self.assertEqual(version.strip(), expected)
            payload = root / deb.stem
            subprocess.check_call(["dpkg-deb", "-x", str(deb), str(payload)])
            self.assertFalse(any("xgc2_geometry_msgs" in str(path) for path in payload.rglob("*")))
            cp_path = payload / "usr/share/doc" / deb.name.split("_", 1)[0] / "copyright"
            self.assertTrue(cp_path.is_file() and cp_path.stat().st_size > 0)
            cp_text = cp_path.read_text(encoding="utf-8")
            self.assertNotIn("\r", cp_text)
            self.assertNotIn("PENDING", cp_text.upper())
            self.assertNotIn("TODO", cp_text.upper())
            self.assertNotIn("LicenseRef-XGC-NonCommercial-1.0", cp_text)
            if deb.name.startswith("ros-noetic-xgc-scene-runtime_"):
                self.assertIn("MIT License", cp_text)
            if deb.name.startswith("ros-noetic-xgc-world-lidar_"):
                self.assertIn("MIT License", cp_text)
                self.assertNotIn("GPL-2.0-only", cp_text)
                self.assertIn("https://github.com/XGroundControl/xgc-scene-generation", cp_text)
                self.assertNotIn("Corresponding-Source", cp_text)
                self.assertFalse((payload / "usr/share/xgc2/gpl-source").exists())
            if deb.name.startswith("ros-noetic-xgc-cluttered-environment_"):
                self.assertIn("Zhepei Wang", cp_text)
            if deb.name.startswith("ros-noetic-xgc-mockamap_"):
                self.assertIn("Version 3, 29 June 2007", cp_text)
                self.assertIn("KEN PERLIN", cp_text)
                self.assertIn("Corresponding-Source: /usr/share/xgc2/gpl-source/ros-noetic-xgc-mockamap/", cp_text)
                subprocess.check_call([
                    "python3", str(ROOT / ".xgc2/scripts/bundle_gpl_source.py"), "verify",
                    "--root", str(payload),
                    "--package", "ros-noetic-xgc-mockamap",
                    "--version", expected,
                    "--forbid-path-substring", "world_lidar",
                    "--forbid-path-substring", "cluttered_environment",
                    "--forbid-path-substring", "xgc2_scene_runtime",
                ])
            if (deb.name.startswith("ros-noetic-xgc-scene-runtime_")
                    or deb.name.startswith("ros-noetic-xgc-cluttered-environment_")
                    or deb.name.startswith("ros-noetic-xgc-scene-generation_")):
                self.assertFalse((payload / "usr/share/xgc2/gpl-source").exists())
            if deb.name.startswith("ros-noetic-xgc-world-lidar_"):
                self.assertTrue((payload / "opt/ros/noetic/lib/libxgc2_world_lidar.a").is_file())
                self.assertFalse((payload / "opt/ros/noetic/lib/libxgc2_world_lidar_cloud_gpu.a").exists())
                self.assertFalse((payload / "opt/ros/noetic/lib/xgc2_world_lidar/world_lidar_node").exists())
            if deb.name.startswith("ros-noetic-xgc-scene-runtime_"):
                cli = payload / "opt/ros/noetic/lib/xgc2_scene_runtime/scene_generate.py"
                python = payload / "opt/ros/noetic/lib/python3/dist-packages"
                module = python / "xgc2_scene_runtime/scene_sources.py"
                runtime = ROOT / "runtime/scene_runtime"
                self.assertTrue(os.access(cli, os.X_OK))
                self.assertEqual(cli.read_bytes(), (runtime / "scripts/scene_generate.py").read_bytes())
                self.assertEqual(module.read_bytes(), (runtime / "src/xgc2_scene_runtime/scene_sources.py").read_bytes())
                environment = dict(os.environ, PYTHONPATH=str(python), PYTHONDONTWRITEBYTECODE="1")
                catalog = json.loads(subprocess.check_output([str(cli), "--describe"], env=environment))
                authority = runpy.run_path(str(runtime / "src/xgc2_scene_runtime/scene_sources.py"))["SOURCE_CATALOG"]
                self.assertEqual(catalog, authority)

    def test_reference_and_numerical_packages_do_not_keep_retired_ros_dependencies(self):
        _, output, result = self.assemble("noetic")
        self.assertEqual(result.returncode, 0, result.stderr)
        for package in ("scene-runtime", "world-lidar"):
            deb = next(output.glob("ros-noetic-xgc-{}_*.deb".format(package)))
            depends = subprocess.check_output(["dpkg-deb", "-f", str(deb), "Depends"], universal_newlines=True)
            if package == "scene-runtime":
                self.assertIn("python3-xgc-math-geometry (>= 0.6.0-12~focal)", depends)
                self.assertNotIn("libxgc-math-dev", depends)
                self.assertIn("python3-xgc-xrpc (>= 0.2.1-9~focal)", depends)
            else:
                self.assertIn("libxgc-math-scene-dev (>= 0.6.0-12~focal)", depends)
                self.assertNotIn("libpcl-dev", depends)
            self.assertNotIn("libxgc-math-dev", depends)
            self.assertNotIn("libxgc-math-geometry-dev", depends)
            self.assertNotIn("libxgc-sensing-", depends)
            for retired in ("ros-noetic-rospy", "ros-noetic-geometry-msgs", "ros-noetic-xgc-geometry-msgs", "libxgc-xrpc3", "libjsoncpp1"):
                self.assertNotIn(retired, depends)

    def test_cluttered_environment_does_not_install_its_build_sdk(self):
        _, output, result = self.assemble("noetic")
        self.assertEqual(result.returncode, 0, result.stderr)
        deb = next(output.glob("ros-noetic-xgc-cluttered-environment_*.deb"))
        depends = subprocess.check_output(["dpkg-deb", "-f", str(deb), "Depends"], text=True)
        self.assertNotIn("libxgc-math-", depends)
        self.assertNotIn("ros-noetic-xgc-geometry-msgs", depends)
        self.assertIn("ros-noetic-geometry-msgs", depends)
        for name in ("mockamap", "scene-generation"):
            deb = next(output.glob("ros-noetic-xgc-{}_*.deb".format(name)))
            depends = subprocess.check_output(["dpkg-deb", "-f", str(deb), "Depends"], text=True)
            for unexpected in ("ros-noetic-rviz", "ros-noetic-xgc-geometry-msgs", "ros-noetic-xgc-world-lidar", "-dev"):
                self.assertNotIn(unexpected, depends)
            if name == "scene-generation":
                version = subprocess.check_output(["dpkg-deb", "-f", str(deb), "Version"], text=True).strip()
                self.assertEqual(set(depends.strip().split(", ")),
                                 {"ros-noetic-xgc-{} (= {})".format(part, version)
                                  for part in ("scene-runtime", "cluttered-environment", "mockamap")})

    def test_missing_implementation_install_fails_instead_of_empty_deb(self):
        _, _, result = self.assemble("noetic", missing_package="cluttered_environment")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing installed ROS package", result.stderr)

    def test_legacy_gpu_archive_is_rejected(self):
        _, output, result = self.assemble("noetic", include_legacy_gpu=True, only_packages=["ros-noetic-xgc-world-lidar"])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("legacy GPU archive must not be packaged", result.stderr)
        self.assertEqual(list(output.glob("*.deb")), [])

    def test_missing_cpu_archive_fails_packaging(self):
        _, output, result = self.assemble("noetic", omit_cpu_lib=True, only_packages=["ros-noetic-xgc-world-lidar"])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing installed CPU library", result.stderr)
        self.assertEqual(list(output.glob("*.deb")), [])

    def test_unverified_upstream_packages_fail_closed(self):
        _, output, result = self.assemble("noetic", with_upstream_licenses=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing verified license", result.stderr)
        self.assertEqual(list(output.glob("*.deb")), [])

    def test_unknown_distro_fails(self):
        _, _, result = self.assemble("rolling")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unsupported ROS_DISTRO", result.stderr)


    def test_gpl_source_bundles_are_deterministic(self):
        import hashlib
        digests = []
        expected = next(line.split()[1] for line in (ROOT / ".xgc2/product.yml").read_text().splitlines()
                        if line.strip().startswith("focal:"))
        for _ in range(2):
            root, output, result = self.assemble("noetic")
            self.assertEqual(result.returncode, 0, result.stderr)
            run_digests = {}
            for pkg in ("ros-noetic-xgc-mockamap",):
                deb = next(output.glob("{}_*.deb".format(pkg)))
                payload = root / deb.stem
                subprocess.check_call(["dpkg-deb", "-x", str(deb), str(payload)])
                tarball = payload / "usr/share/xgc2/gpl-source" / pkg / "{}_{}_source.tar.gz".format(pkg, expected)
                run_digests[pkg] = hashlib.sha256(tarball.read_bytes()).hexdigest()
            digests.append(run_digests)
        self.assertEqual(digests[0], digests[1])

    def test_clean_packages_build_individually_while_blocked_packages_fail_closed(self):
        expected = next(line.split()[1] for line in (ROOT / ".xgc2/product.yml").read_text().splitlines()
                        if line.strip().startswith("focal:"))
        root, output, result = self.assemble(
            "noetic",
            with_upstream_licenses=False,
            only_packages=["ros-noetic-xgc-world-lidar", "ros-noetic-xgc-scene-runtime"],
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        built = sorted(
            subprocess.check_output(["dpkg-deb", "-f", str(deb), "Package"], universal_newlines=True).strip()
            for deb in output.glob("*.deb")
        )
        self.assertEqual(built, ["ros-noetic-xgc-scene-runtime", "ros-noetic-xgc-world-lidar"])
        wl_payload = root / "wl_payload"
        sr_payload = root / "sr_payload"
        subprocess.check_call(["dpkg-deb", "-x", str(next(output.glob("ros-noetic-xgc-world-lidar_*.deb"))), str(wl_payload)])
        subprocess.check_call(["dpkg-deb", "-x", str(next(output.glob("ros-noetic-xgc-scene-runtime_*.deb"))), str(sr_payload)])
        self.assertFalse((wl_payload / "usr/share/xgc2/gpl-source").exists())
        self.assertFalse((sr_payload / "usr/share/xgc2/gpl-source").exists())

        for blocked in (
            "ros-noetic-xgc-mockamap",
            "ros-noetic-xgc-cluttered-environment",
            "ros-noetic-xgc-scene-generation",
        ):
            _, blocked_out, blocked_res = self.assemble(
                "noetic", with_upstream_licenses=False, only_packages=[blocked],
            )
            self.assertNotEqual(blocked_res.returncode, 0, blocked)
            self.assertEqual(list(blocked_out.glob("*.deb")), [], blocked)

    def test_bundle_gpl_source_rejects_symlinks_git_and_binaries(self):
        bundler = str(ROOT / ".xgc2/scripts/bundle_gpl_source.py")
        with tempfile.TemporaryDirectory(prefix="gpl-bundler-neg-") as tmp:
            base = Path(tmp)
            lic = base / "LICENSE.txt"
            lic.write_text("MIT License\n", encoding="utf-8")
            build_doc = base / "BUILD.md"
            build_doc.write_text("# Build\n", encoding="utf-8")
            pkg_root = base / "pkg_root"
            pkg_root.mkdir()

            def run_bundle(src_dir, install_subdir="usr/share/xgc2/gpl-source"):
                return subprocess.run(
                    [
                        "python3", bundler, "bundle",
                        "--pkg-root", str(pkg_root),
                        "--package", "ros-noetic-xgc-fixture",
                        "--version", "1.0.0-1",
                        "--source-dir", str(src_dir),
                        "--source-name", "fixture",
                        "--build-doc", str(build_doc),
                        "--license-spdx", "MIT",
                        "--license-file", "MIT.txt=" + str(lic),
                        "--build-dep", "cmake",
                        "--install-subdir", install_subdir,
                    ],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                )

            git_src = base / "git_src"
            (git_src / ".git").mkdir(parents=True)
            (git_src / "a.cpp").write_text("int x;\n", encoding="utf-8")
            res = run_bundle(git_src)
            self.assertNotEqual(res.returncode, 0)
            self.assertIn(".git", res.stderr)

            sym_src = base / "sym_src"
            sym_src.mkdir()
            (sym_src / "a.cpp").write_text("int x;\n", encoding="utf-8")
            os.symlink(str(lic), str(sym_src / "escape.txt"))
            res = run_bundle(sym_src)
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("symlink", res.stderr)

            bin_src = base / "bin_src"
            bin_src.mkdir()
            (bin_src / "libfoo.a").write_bytes(b"binary")
            res = run_bundle(bin_src)
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("forbidden binary", res.stderr)

            clean_src = base / "clean_src"
            clean_src.mkdir()
            (clean_src / "a.cpp").write_text("int x;\n", encoding="utf-8")
            res = run_bundle(clean_src, install_subdir="usr/share/doc/ros-noetic-xgc-fixture/source")
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("usr/share/doc", res.stderr)


if __name__ == "__main__":
    unittest.main()
