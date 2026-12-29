#!/usr/bin/env python3
"""Create and verify deterministic, minimal GPL corresponding-source bundles.

Designed to be repo-agnostic and Python 3.8+ compatible (stdlib only).
Installs bundles under a dpkg-excludes-safe directory (default:
usr/share/xgc2/gpl-source/<package>/) so /etc/dpkg/dpkg.cfg.d/excludes
never removes required corresponding source on Ubuntu/Debian containers.
"""

import argparse
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import sys
import tarfile
from typing import Dict, List, Optional, Sequence, Set, Tuple


SCHEMA = "xgc2.gpl-source-manifest.v1"
DEFAULT_INSTALL_SUBDIR = "usr/share/xgc2/gpl-source"

FORBIDDEN_PATH_COMPONENTS = frozenset({
    ".git",
    ".github",
    ".work",
    ".xgc2",
    "build",
    "devel",
    "install",
    "debs",
    "vendored",
    "__pycache__",
    "node_modules",
})

FORBIDDEN_SUFFIXES = (".o", ".a", ".so", ".deb", ".pyc", ".pyo")

BANNED_TOKEN_RE = re.compile(r"PENDING|\bTODO\b|LicenseRef-XGC-NonCommercial-1\.0", re.IGNORECASE)
SAFE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]*$")
SAFE_VERSION_RE = re.compile(r"^[0-9][0-9A-Za-z.+:~-]*$")
SO_VERSION_RE = re.compile(r"\.so\.")


def die(message: str) -> None:
    sys.stderr.write("bundle_gpl_source: " + message + "\n")
    raise SystemExit(2)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def validate_token(value: str, label: str, pattern: "re.Pattern[str]") -> str:
    if not pattern.match(value):
        die("invalid {}: {!r}".format(label, value))
    return value


def validate_relpath(relpath: str, label: str) -> str:
    if not relpath or relpath.startswith("/") or "\\" in relpath or "\x00" in relpath:
        die("invalid {}: {!r}".format(label, relpath))
    parts = relpath.split("/")
    if any(p in ("", ".", "..") for p in parts):
        die("invalid path segment in {}: {!r}".format(label, relpath))
    return "/".join(parts)


def validate_install_subdir(subdir: str) -> str:
    clean = subdir.rstrip("/")
    if not clean or clean.startswith("/") or "\\" in clean or "\x00" in clean:
        die("invalid --install-subdir: {!r}".format(subdir))
    parts = clean.split("/")
    if any(p in ("", ".", "..") for p in parts):
        die("invalid segment in --install-subdir: {!r}".format(subdir))
    norm = "/".join(parts)
    if norm == "usr/share/doc" or norm.startswith("usr/share/doc/"):
        die("--install-subdir must not live under usr/share/doc (stripped by dpkg.cfg.d/excludes): {!r}".format(subdir))
    return norm


def check_forbidden_relpath(relpath: str, context: str) -> None:
    parts = relpath.split("/")
    for part in parts:
        if part in FORBIDDEN_PATH_COMPONENTS:
            die("forbidden path component {!r} in {}: {}".format(part, context, relpath))
    filename = parts[-1]
    lower = filename.lower()
    if lower.endswith(FORBIDDEN_SUFFIXES) or SO_VERSION_RE.search(lower):
        die("forbidden binary/build artifact in {}: {}".format(context, relpath))


def check_text_clean(data: bytes, label: str) -> None:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        die("{} is not valid UTF-8: {}".format(label, exc))
    if "\r" in text:
        die("{} must use LF line endings (found CR)".format(label))
    match = BANNED_TOKEN_RE.search(text)
    if match:
        die("{} contains banned token {!r}".format(label, match.group(0)))


def check_license_clean(data: bytes, label: str) -> None:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        die("{} is not valid UTF-8: {}".format(label, exc))
    match = BANNED_TOKEN_RE.search(text)
    if match:
        die("{} contains banned token {!r}".format(label, match.group(0)))


def parse_license_spec(spec: str) -> Tuple[str, Path]:
    if "=" not in spec:
        die("invalid --license-file (expected DEST=SRC): {!r}".format(spec))
    dest, src = spec.split("=", 1)
    dest_clean = validate_relpath(dest, "license destination path")
    check_forbidden_relpath(dest_clean, "license destination")
    src_path = Path(src)
    if not src_path.is_file() or src_path.is_symlink():
        die("license source file missing or symlink: {}".format(src))
    if src_path.stat().st_size == 0:
        die("license source file is empty: {}".format(src))
    return dest_clean, src_path


def collect_source_entries(
    source_dir: Path,
    exclude_relpaths: Set[str],
) -> List[Tuple[str, bytes, int]]:
    if not source_dir.exists() or not source_dir.is_dir():
        die("--source-dir does not exist or is not a directory: {}".format(source_dir))
    if source_dir.is_symlink():
        die("--source-dir must not be a symlink: {}".format(source_dir))

    entries: List[Tuple[str, bytes, int]] = []
    for dirpath, dirnames, filenames in os.walk(str(source_dir), followlinks=False):
        dirnames.sort()
        filenames.sort()
        current = Path(dirpath)
        rel_dir = "" if current == source_dir else current.relative_to(source_dir).as_posix()

        for dname in list(dirnames):
            dpath = current / dname
            drel = dname if not rel_dir else rel_dir + "/" + dname
            if dpath.is_symlink():
                die("symlink forbidden inside --source-dir: {}".format(drel))
            if drel in exclude_relpaths:
                dirnames.remove(dname)
                continue
            if dname in FORBIDDEN_PATH_COMPONENTS:
                die("forbidden directory component {!r} inside --source-dir: {}".format(dname, drel))

        for fname in filenames:
            fpath = current / fname
            frel = fname if not rel_dir else rel_dir + "/" + fname
            if frel in exclude_relpaths:
                continue
            st = os.lstat(str(fpath))
            if stat.S_ISLNK(st.st_mode):
                die("symlink forbidden inside --source-dir: {}".format(frel))
            if not stat.S_ISREG(st.st_mode):
                die("non-regular file forbidden inside --source-dir: {}".format(frel))
            check_forbidden_relpath(frel, "--source-dir")
            data = fpath.read_bytes()
            mode = 0o755 if (st.st_mode & 0o111) else 0o644
            entries.append((frel, data, mode))

    if not entries:
        die("no source files collected from {}".format(source_dir))
    entries.sort(key=lambda item: item[0])
    return entries


def write_deterministic_tar_gz(
    output_path: Path,
    archive_root: str,
    files: Sequence[Tuple[str, bytes, int]],
) -> None:
    dirs: Set[str] = {archive_root}
    for relpath, _, _ in files:
        parent = os.path.dirname(relpath)
        while parent:
            dirs.add(archive_root + "/" + parent)
            parent = os.path.dirname(parent)

    sorted_dirs = sorted(dirs)
    sorted_files = sorted(files, key=lambda item: item[0])

    with output_path.open("wb") as raw_file:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw_file, compresslevel=9, mtime=0) as gz_file:
            with tarfile.open(fileobj=gz_file, mode="w", format=tarfile.GNU_FORMAT) as tf:
                for dpath in sorted_dirs:
                    tinfo = tarfile.TarInfo(name=dpath)
                    tinfo.type = tarfile.DIRTYPE
                    tinfo.mode = 0o755
                    tinfo.uid = 0
                    tinfo.gid = 0
                    tinfo.uname = "root"
                    tinfo.gname = "root"
                    tinfo.mtime = 0
                    tf.addfile(tinfo)
                for relpath, data, mode in sorted_files:
                    tinfo = tarfile.TarInfo(name=archive_root + "/" + relpath)
                    tinfo.type = tarfile.REGTYPE
                    tinfo.size = len(data)
                    tinfo.mode = mode
                    tinfo.uid = 0
                    tinfo.gid = 0
                    tinfo.uname = "root"
                    tinfo.gname = "root"
                    tinfo.mtime = 0
                    tf.addfile(tinfo, io.BytesIO(data))
    os.chmod(str(output_path), 0o644)


def cmd_bundle(args: argparse.Namespace) -> None:
    package = validate_token(args.package, "--package", SAFE_NAME_RE)
    version = validate_token(args.version, "--version", SAFE_VERSION_RE)
    source_name = validate_token(args.source_name, "--source-name", SAFE_NAME_RE)
    install_subdir = validate_install_subdir(args.install_subdir)

    pkg_root = Path(args.pkg_root)
    if not pkg_root.exists() or not pkg_root.is_dir():
        die("--pkg-root does not exist or is not a directory: {}".format(pkg_root))

    source_dir = Path(args.source_dir)
    exclude_relpaths = {validate_relpath(p, "--exclude-relpath") for p in args.exclude_relpath}
    required_files = [validate_relpath(p, "--require-source-file") for p in args.require_source_file]

    if not args.license_spdx:
        die("at least one --license-spdx is required")
    if not args.license_file:
        die("at least one --license-file is required")
    if not args.build_dep:
        die("at least one --build-dep is required")

    build_doc_path = Path(args.build_doc)
    if not build_doc_path.is_file() or build_doc_path.is_symlink():
        die("--build-doc missing or symlink: {}".format(build_doc_path))
    build_doc_bytes = build_doc_path.read_bytes()
    if not build_doc_bytes:
        die("--build-doc is empty: {}".format(build_doc_path))
    check_text_clean(build_doc_bytes, "--build-doc {}".format(build_doc_path))

    source_entries = collect_source_entries(source_dir, exclude_relpaths)
    collected_map: Dict[str, Tuple[bytes, int]] = {
        relpath: (data, mode) for relpath, data, mode in source_entries
    }

    for req in required_files:
        if req not in collected_map or len(collected_map[req][0]) == 0:
            die("required source file missing or empty under --source-dir: {}".format(req))

    license_entries: List[Tuple[str, bytes, int]] = []
    seen_dests: Set[str] = set()
    for spec in args.license_file:
        dest_rel, src_path = parse_license_spec(spec)
        target_rel = "LICENSES/" + dest_rel
        if target_rel in seen_dests:
            die("duplicate license destination: {}".format(target_rel))
        if target_rel in collected_map:
            die("license destination collides with source file: {}".format(target_rel))
        data = src_path.read_bytes()
        check_license_clean(data, "license file {}".format(src_path))
        seen_dests.add(target_rel)
        license_entries.append((target_rel, data, 0o644))

    if "BUILD.md" in collected_map:
        die("BUILD.md already exists in --source-dir; refusing to overwrite")
    if "SOURCE-MANIFEST.json" in collected_map:
        die("SOURCE-MANIFEST.json already exists in --source-dir; refusing to overwrite")

    all_content_files: List[Tuple[str, bytes, int]] = list(source_entries) + license_entries
    all_content_files.append(("BUILD.md", build_doc_bytes, 0o644))
    all_content_files.sort(key=lambda item: item[0])

    archive_root = "{}-{}".format(source_name, version)
    tarball_name = "{}_{}_source.tar.gz".format(package, version)
    manifest = {
        "schema": SCHEMA,
        "package": package,
        "version": version,
        "source_name": source_name,
        "archive_root": archive_root,
        "tarball": tarball_name,
        "install_path": "/{}/{}".format(install_subdir, package),
        "upstream_url": args.upstream_url or "",
        "license_spdx": list(args.license_spdx),
        "build_dependencies": list(args.build_dep),
        "runtime_dependencies": list(args.runtime_dep),
        "optional_runtime_dependencies": list(args.optional_runtime_dep),
        "files": [
            {
                "path": relpath,
                "size": len(data),
                "sha256": sha256_bytes(data),
            }
            for relpath, data, _ in all_content_files
        ],
    }
    manifest_bytes = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode("utf-8")
    check_text_clean(manifest_bytes, "generated SOURCE-MANIFEST.json")

    tar_files = list(all_content_files)
    tar_files.append(("SOURCE-MANIFEST.json", manifest_bytes, 0o644))
    tar_files.sort(key=lambda item: item[0])

    dest_dir = pkg_root / install_subdir / package
    dest_dir.mkdir(parents=True, exist_ok=True)
    # Normalize parent directories created under pkg_root to 0755.
    cur = dest_dir
    while cur != pkg_root and cur != cur.parent:
        os.chmod(str(cur), 0o755)
        cur = cur.parent

    tarball_path = dest_dir / tarball_name
    build_out = dest_dir / "BUILD.md"
    manifest_out = dest_dir / "SOURCE-MANIFEST.json"
    sums_out = dest_dir / "SOURCE-SHA256SUMS"

    write_deterministic_tar_gz(tarball_path, archive_root, tar_files)
    build_out.write_bytes(build_doc_bytes)
    os.chmod(str(build_out), 0o644)
    manifest_out.write_bytes(manifest_bytes)
    os.chmod(str(manifest_out), 0o644)

    sums_targets = sorted(("BUILD.md", "SOURCE-MANIFEST.json", tarball_name))
    sums_lines = [
        "{}  {}\n".format(sha256_bytes((dest_dir / name).read_bytes()), name)
        for name in sums_targets
    ]
    sums_out.write_text("".join(sums_lines), encoding="utf-8")
    os.chmod(str(sums_out), 0o644)


def parse_sha256sums(sums_path: Path) -> Dict[str, str]:
    parsed: Dict[str, str] = {}
    for lineno, line in enumerate(sums_path.read_text(encoding="utf-8").splitlines(), 1):
        if not line:
            continue
        if "  " not in line:
            die("malformed line {} in {}: {!r}".format(lineno, sums_path, line))
        digest, name = line.split("  ", 1)
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            die("invalid sha256 digest on line {} of {}".format(lineno, sums_path))
        if name in parsed or "/" in name or name in ("", ".", ".."):
            die("invalid or duplicate filename on line {} of {}: {!r}".format(lineno, sums_path, name))
        parsed[name] = digest
    return parsed


def cmd_verify(args: argparse.Namespace) -> None:
    package = validate_token(args.package, "--package", SAFE_NAME_RE)
    version = validate_token(args.version, "--version", SAFE_VERSION_RE)
    install_subdir = validate_install_subdir(args.install_subdir)
    root = Path(args.root)
    bundle_dir = root / install_subdir / package
    tarball_name = "{}_{}_source.tar.gz".format(package, version)

    if not bundle_dir.is_dir():
        die("bundle directory missing: {}".format(bundle_dir))

    required_top = ("BUILD.md", "SOURCE-MANIFEST.json", "SOURCE-SHA256SUMS", tarball_name)
    for name in required_top:
        fpath = bundle_dir / name
        if not fpath.is_file() or fpath.is_symlink() or fpath.stat().st_size == 0:
            die("required bundle file missing, symlink, or empty: {}".format(fpath))

    sums = parse_sha256sums(bundle_dir / "SOURCE-SHA256SUMS")
    expected_sum_names = sorted(("BUILD.md", "SOURCE-MANIFEST.json", tarball_name))
    if sorted(sums.keys()) != expected_sum_names:
        die("SOURCE-SHA256SUMS file list mismatch: got {}, expected {}".format(
            sorted(sums.keys()), expected_sum_names))
    for name, expected_digest in sums.items():
        actual_digest = sha256_bytes((bundle_dir / name).read_bytes())
        if actual_digest != expected_digest:
            die("checksum mismatch for {}: got {}, expected {}".format(
                name, actual_digest, expected_digest))

    manifest_bytes = (bundle_dir / "SOURCE-MANIFEST.json").read_bytes()
    build_bytes = (bundle_dir / "BUILD.md").read_bytes()
    check_text_clean(manifest_bytes, "installed SOURCE-MANIFEST.json")
    check_text_clean(build_bytes, "installed BUILD.md")

    manifest = json.loads(manifest_bytes.decode("utf-8"))
    if manifest.get("schema") != SCHEMA:
        die("unexpected manifest schema: {!r}".format(manifest.get("schema")))
    if manifest.get("package") != package or manifest.get("version") != version:
        die("manifest package/version mismatch: got {}/{}".format(
            manifest.get("package"), manifest.get("version")))
    if manifest.get("tarball") != tarball_name:
        die("manifest tarball mismatch: {!r}".format(manifest.get("tarball")))
    if not manifest.get("license_spdx"):
        die("manifest missing license_spdx entries")
    if not manifest.get("build_dependencies"):
        die("manifest missing build_dependencies entries")
    archive_root = manifest.get("archive_root", "")
    validate_token(archive_root, "manifest archive_root", SAFE_NAME_RE)
    expected_install = "/{}/{}".format(install_subdir, package)
    if manifest.get("install_path") != expected_install:
        die("manifest install_path mismatch: got {!r}, expected {!r}".format(
            manifest.get("install_path"), expected_install))

    expected_files: Dict[str, Tuple[int, str]] = {}
    for item in manifest.get("files", []):
        rel = validate_relpath(item["path"], "manifest file entry")
        if rel in expected_files:
            die("duplicate path in manifest: {}".format(rel))
        expected_files[rel] = (int(item["size"]), str(item["sha256"]))
    if not expected_files:
        die("manifest contains no files")

    forbid_subs = list(args.forbid_path_substring)
    tarball_path = bundle_dir / tarball_name
    extracted: Dict[str, Tuple[bytes, int]] = {}
    seen_members: Set[str] = set()

    with tarfile.open(str(tarball_path), mode="r:gz") as tf:
        for member in tf.getmembers():
            name = member.name.rstrip("/")
            if not name or name.startswith("/") or "\\" in name or "\x00" in name:
                die("unsafe tar member name: {!r}".format(member.name))
            parts = name.split("/")
            if any(p in ("", ".", "..") for p in parts):
                die("unsafe segment in tar member: {!r}".format(member.name))
            if parts[0] != archive_root:
                die("tar member outside archive_root {!r}: {!r}".format(archive_root, member.name))
            if name in seen_members:
                die("duplicate tar member: {!r}".format(member.name))
            seen_members.add(name)

            if member.issym() or member.islnk() or member.isdev() or member.isfifo():
                die("forbidden non-regular/non-dir tar member: {!r}".format(member.name))

            if member.isdir():
                if len(parts) > 1:
                    rel_dir = "/".join(parts[1:])
                    for p in parts[1:]:
                        if p in FORBIDDEN_PATH_COMPONENTS:
                            die("forbidden directory in tarball: {}".format(rel_dir))
                    for sub in forbid_subs:
                        if sub in rel_dir:
                            die("forbidden substring {!r} in tarball dir: {}".format(sub, rel_dir))
                continue

            if not member.isfile():
                die("unsupported tar member type: {!r}".format(member.name))
            if len(parts) < 2:
                die("regular file at archive root instead of inside {!r}: {!r}".format(archive_root, member.name))
            rel = "/".join(parts[1:])
            check_forbidden_relpath(rel, "tarball")
            for sub in forbid_subs:
                if sub in rel:
                    die("forbidden substring {!r} in tarball path: {}".format(sub, rel))
            fobj = tf.extractfile(member)
            if fobj is None:
                die("failed to read tar member: {!r}".format(member.name))
            data = fobj.read()
            mode = 0o755 if (member.mode & 0o111) else 0o644
            extracted[rel] = (data, mode)

    if "SOURCE-MANIFEST.json" not in extracted:
        die("tarball missing SOURCE-MANIFEST.json")
    tar_manifest_bytes = extracted.pop("SOURCE-MANIFEST.json")[0]
    if tar_manifest_bytes != manifest_bytes:
        die("SOURCE-MANIFEST.json inside tarball differs from installed copy")

    if sorted(extracted.keys()) != sorted(expected_files.keys()):
        extra = sorted(set(extracted.keys()) - set(expected_files.keys()))
        missing = sorted(set(expected_files.keys()) - set(extracted.keys()))
        die("tarball/manifest file set mismatch: extra={}, missing={}".format(extra, missing))

    for rel, (exp_size, exp_sha) in sorted(expected_files.items()):
        data, _ = extracted[rel]
        if len(data) != exp_size or sha256_bytes(data) != exp_sha:
            die("integrity mismatch for tarball file {}".format(rel))

    if "BUILD.md" not in extracted or extracted["BUILD.md"][0] != build_bytes:
        die("BUILD.md inside tarball missing or differs from installed copy")

    if args.unpack_to:
        unpack_root = Path(args.unpack_to)
        unpack_root.mkdir(parents=True, exist_ok=True)
        base_out = unpack_root / archive_root
        if base_out.exists():
            die("--unpack-to target already exists: {}".format(base_out))
        base_out.mkdir(parents=True, exist_ok=False)
        for rel, (data, mode) in sorted(extracted.items()):
            out_path = base_out / rel
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(data)
            os.chmod(str(out_path), mode)
        manifest_out = base_out / "SOURCE-MANIFEST.json"
        manifest_out.write_bytes(manifest_bytes)
        os.chmod(str(manifest_out), 0o644)
        print(str(base_out))
    else:
        print("OK {} {} ({} files, sha256={})".format(
            package, version, len(extracted), sums[tarball_name]))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command")
    sub.required = True

    p_bundle = sub.add_parser("bundle", help="Create and install a deterministic GPL source bundle")
    p_bundle.add_argument("--pkg-root", required=True)
    p_bundle.add_argument("--package", required=True)
    p_bundle.add_argument("--version", required=True)
    p_bundle.add_argument("--source-dir", required=True)
    p_bundle.add_argument("--source-name", required=True)
    p_bundle.add_argument("--build-doc", required=True)
    p_bundle.add_argument("--upstream-url", default="")
    p_bundle.add_argument("--install-subdir", default=DEFAULT_INSTALL_SUBDIR)
    p_bundle.add_argument("--license-spdx", action="append", default=[])
    p_bundle.add_argument("--license-file", action="append", default=[])
    p_bundle.add_argument("--require-source-file", action="append", default=[])
    p_bundle.add_argument("--build-dep", action="append", default=[])
    p_bundle.add_argument("--runtime-dep", action="append", default=[])
    p_bundle.add_argument("--optional-runtime-dep", action="append", default=[])
    p_bundle.add_argument("--exclude-relpath", action="append", default=[])
    p_bundle.set_defaults(func=cmd_bundle)

    p_verify = sub.add_parser("verify", help="Verify an installed GPL source bundle and optionally unpack it")
    p_verify.add_argument("--root", default="/")
    p_verify.add_argument("--package", required=True)
    p_verify.add_argument("--version", required=True)
    p_verify.add_argument("--install-subdir", default=DEFAULT_INSTALL_SUBDIR)
    p_verify.add_argument("--unpack-to", default="")
    p_verify.add_argument("--forbid-path-substring", action="append", default=[])
    p_verify.set_defaults(func=cmd_verify)

    return parser


def main(argv: Optional[Sequence[str]] = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
