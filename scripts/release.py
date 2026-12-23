#!/usr/bin/env python3

"""
Build and verify the release assets of the printer database.

  release.py build --version v26.12.22 --out release/
  release.py verify release/
  release.py notes release/

'build' validates dist/ (see validate.py) and writes to the output directory:

- capabilities.json, capabilities.yml: copies of dist/
- capabilities.schema.json: the schema the data was validated against
- release.json: version, git commit, schema version, profile and encoding
  counts, and size and SHA-256 of each file above
- SHA256SUMS: SHA-256 of every file above plus release.json, in the format
  that `sha256sum --check` reads

The output contains no timestamps apart from the commit date, so building the
same commit with the same version gives byte-identical files.

'verify' checks a downloaded or built release directory: every hash in
SHA256SUMS, the hashes and sizes in release.json, and the data itself
against the bundled schema.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

import validate

NAME = "escpos-printer-db"
MANIFEST = "release.json"
CHECKSUMS = "SHA256SUMS"
DATA_FILES = ("capabilities.json", "capabilities.yml")
SCHEMA_FILE = "capabilities.schema.json"
# CalVer as used by the existing tags (v26.07.27), with an optional counter
# for a second release on the same day (v26.07.27.1).
VERSION_PATTERN = re.compile(r"^v?(\d{2}\.\d{2}\.\d{2}(?:\.\d+)?)$")


def parse_version(text):
    """Return the version without the leading 'v', or raise ValueError."""
    match = VERSION_PATTERN.match(text)
    if not match:
        raise ValueError(
            f"version {text!r} does not look like vYY.MM.DD or vYY.MM.DD.N"
        )
    return match.group(1)


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git(*args):
    return subprocess.run(
        ["git", "-C", validate.ROOT, *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def build(version, out_dir, commit=None):
    """Validate dist/, then write the release assets to out_dir. Returns the manifest."""
    version = parse_version(version)
    json_path = os.path.join(validate.ROOT, "dist", DATA_FILES[0])
    yml_path = os.path.join(validate.ROOT, "dist", DATA_FILES[1])
    results = validate.validate_files(json_path, yml_path, validate.DEFAULT_SCHEMA)
    problems = [
        f"{label}: {error}" for label, errors in results.items() for error in errors
    ]
    if problems:
        raise ValueError("dist/ is not valid:\n  " + "\n  ".join(problems))

    commit = commit or git("rev-parse", "HEAD")
    commit_date = git("show", "-s", "--format=%cI", commit)

    os.makedirs(out_dir, exist_ok=True)
    shutil.copyfile(json_path, os.path.join(out_dir, DATA_FILES[0]))
    shutil.copyfile(yml_path, os.path.join(out_dir, DATA_FILES[1]))
    shutil.copyfile(validate.DEFAULT_SCHEMA, os.path.join(out_dir, SCHEMA_FILE))

    data = validate.load_json(json_path)
    schema = validate.load_schema(validate.DEFAULT_SCHEMA)
    files = {}
    for name in DATA_FILES + (SCHEMA_FILE,):
        path = os.path.join(out_dir, name)
        files[name] = {"sha256": sha256_of(path), "size": os.path.getsize(path)}
    manifest = {
        "name": NAME,
        "version": version,
        "tag": f"v{version}",
        "commit": commit,
        "commitDate": commit_date,
        "schemaVersion": schema["version"],
        "profiles": len(data["profiles"]),
        "encodings": len(data["encodings"]),
        "files": files,
    }
    with open(
        os.path.join(out_dir, MANIFEST), "w", encoding="utf-8", newline="\n"
    ) as f:
        json.dump(manifest, f, indent=4, sort_keys=True)
        f.write("\n")

    with open(
        os.path.join(out_dir, CHECKSUMS), "w", encoding="utf-8", newline="\n"
    ) as f:
        for name in sorted(DATA_FILES + (SCHEMA_FILE, MANIFEST)):
            f.write(f"{sha256_of(os.path.join(out_dir, name))}  {name}\n")
    return manifest


def read_checksums(path):
    """Parse a SHA256SUMS file into {file name: hash}."""
    sums = {}
    with open(path, encoding="utf-8") as f:
        for number, line in enumerate(f, 1):
            line = line.rstrip("\n")
            if not line:
                continue
            match = re.match(r"^([0-9a-f]{64}) [ *](\S+)$", line)
            if not match:
                raise ValueError(f"{CHECKSUMS} line {number} is malformed: {line!r}")
            sums[match.group(2)] = match.group(1)
    return sums


def _check_checksums(release_dir, sums):
    """Every expected file is listed, inside the release, present and unchanged."""
    problems = [
        f"{CHECKSUMS} does not list {name}"
        for name in DATA_FILES + (SCHEMA_FILE, MANIFEST)
        if name not in sums
    ]
    for name, expected in sorted(sums.items()):
        path = os.path.join(release_dir, name)
        if os.path.basename(name) != name:
            problems.append(f"{CHECKSUMS} lists a path outside the release: {name}")
        elif not os.path.isfile(path):
            problems.append(f"{name}: missing")
        elif sha256_of(path) != expected:
            problems.append(f"{name}: SHA-256 does not match {CHECKSUMS}")
    return problems


def _check_manifest(release_dir, sums, manifest):
    """The hashes and sizes in release.json agree with the files."""
    problems = []
    for name in DATA_FILES + (SCHEMA_FILE,):
        entry = manifest.get("files", {}).get(name)
        size = os.path.getsize(os.path.join(release_dir, name))
        if not entry:
            problems.append(f"{MANIFEST} does not list {name}")
        elif entry.get("sha256") != sums[name] or entry.get("size") != size:
            problems.append(
                f"{name}: hash or size in {MANIFEST} does not match the file"
            )
    return problems


def _check_data(release_dir, manifest):
    """The data is valid against the shipped schema and matches the counts."""
    results = validate.validate_files(
        os.path.join(release_dir, DATA_FILES[0]),
        os.path.join(release_dir, DATA_FILES[1]),
        os.path.join(release_dir, SCHEMA_FILE),
    )
    problems = [
        f"{label}: {error}" for label, errors in results.items() for error in errors
    ]
    data = validate.load_json(os.path.join(release_dir, DATA_FILES[0]))
    counts = (len(data["profiles"]), len(data["encodings"]))
    if (manifest.get("profiles"), manifest.get("encodings")) != counts:
        problems.append(
            f"profile or encoding count in {MANIFEST} does not match the data"
        )
    return problems


def verify(release_dir):
    """Return a list of problems with a release directory; empty if it is intact."""
    try:
        sums = read_checksums(os.path.join(release_dir, CHECKSUMS))
    except (OSError, ValueError) as error:
        return [str(error)]
    problems = _check_checksums(release_dir, sums)
    if problems:
        return problems
    with open(os.path.join(release_dir, MANIFEST), encoding="utf-8") as f:
        manifest = json.load(f)
    return _check_manifest(release_dir, sums, manifest) or _check_data(
        release_dir, manifest
    )


def release_notes(release_dir):
    """Short release notes built from release.json."""
    with open(os.path.join(release_dir, MANIFEST), encoding="utf-8") as f:
        m = json.load(f)
    return (
        f"Printer database {m['tag']}: {m['profiles']} profiles, "
        f"{m['encodings']} encodings, schema version {m['schemaVersion']}.\n\n"
        f"Commit: {m['commit']}\n\n"
        f"Check the downloads with `sha256sum --check {CHECKSUMS}`, or with "
        f"`python scripts/release.py verify <directory>`, which also validates "
        f"the data against the schema.\n"
    )


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Build and verify release assets of the printer database."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    build_parser = commands.add_parser(
        "build", help="validate dist/ and write release assets"
    )
    build_parser.add_argument(
        "--version", required=True, help="release version or tag, e.g. v26.12.22"
    )
    build_parser.add_argument("--out", required=True, help="output directory")
    build_parser.add_argument("--commit", help="commit to record (default: HEAD)")
    verify_parser = commands.add_parser(
        "verify", help="check the hashes and data of a release directory"
    )
    verify_parser.add_argument("directory")
    notes_parser = commands.add_parser(
        "notes", help="print release notes for a built release"
    )
    notes_parser.add_argument("directory")
    args = parser.parse_args(argv)

    if args.command == "build":
        try:
            manifest = build(args.version, args.out, args.commit)
        except ValueError as error:
            print(error, file=sys.stderr)
            return 1
        print(
            f"Built {manifest['tag']} ({manifest['profiles']} profiles) in {args.out}"
        )
        return 0

    if args.command == "notes":
        print(release_notes(args.directory), end="")
        return 0

    problems = verify(args.directory)
    for problem in problems:
        print(problem)
    print(
        "Release is intact." if not problems else f"{len(problems)} problem(s) found."
    )
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
