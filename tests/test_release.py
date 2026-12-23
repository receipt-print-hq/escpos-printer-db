import json

import pytest
import release


@pytest.fixture
def built(tmp_path):
    out = tmp_path / "release"
    manifest = release.build("v26.12.22", str(out))
    return out, manifest


def test_build_and_verify(built):
    out, manifest = built
    assert manifest["version"] == "26.12.22"
    assert manifest["tag"] == "v26.12.22"
    assert len(manifest["commit"]) == 40
    assert sorted(manifest["files"]) == [
        "capabilities.json",
        "capabilities.schema.json",
        "capabilities.yml",
    ]
    assert json.loads((out / "release.json").read_text()) == manifest
    assert release.verify(str(out)) == []


def test_build_is_reproducible(built, tmp_path):
    out, _ = built
    again = tmp_path / "again"
    release.build("v26.12.22", str(again))
    for path in out.iterdir():
        assert path.read_bytes() == (again / path.name).read_bytes(), path.name


def test_verify_detects_tampering(built):
    out, _ = built
    with open(out / "capabilities.json", "a") as f:
        f.write(" ")
    assert release.verify(str(out)) == [
        "capabilities.json: SHA-256 does not match SHA256SUMS"
    ]


def test_verify_detects_manifest_mismatch(built):
    out, _ = built
    manifest = json.loads((out / "release.json").read_text())
    manifest["files"]["capabilities.yml"]["size"] += 1
    (out / "release.json").write_text(json.dumps(manifest))
    sums = (out / "SHA256SUMS").read_text().splitlines()
    sums = [line for line in sums if not line.endswith("release.json")]
    sums.append(f"{release.sha256_of(str(out / 'release.json'))}  release.json")
    (out / "SHA256SUMS").write_text("\n".join(sums) + "\n")
    assert release.verify(str(out)) == [
        "capabilities.yml: hash or size in release.json does not match the file"
    ]


def test_verify_rejects_paths_outside_release(built):
    out, _ = built
    with open(out / "SHA256SUMS", "a") as f:
        f.write("0" * 64 + "  ../etc/passwd\n")
    assert (
        "SHA256SUMS lists a path outside the release: ../etc/passwd"
        in release.verify(str(out))
    )


@pytest.mark.parametrize("version", ["26.12.22", "v26.12.22", "v26.12.22.1"])
def test_parse_version_accepts(version):
    assert release.parse_version(version).startswith("26.12.22")


@pytest.mark.parametrize("version", ["1.0", "v2026.12.22", "latest", "v26.12.22-rc1"])
def test_parse_version_rejects(version):
    with pytest.raises(ValueError):
        release.parse_version(version)
