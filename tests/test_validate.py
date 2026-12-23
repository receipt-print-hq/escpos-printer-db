import copy

import pytest
import validate


@pytest.fixture(scope="module")
def schema():
    return validate.load_schema()


@pytest.fixture(scope="module")
def dist():
    return validate.load_json(validate.DEFAULT_JSON)


@pytest.fixture
def data(dist):
    return copy.deepcopy(dist)


def test_dist_is_valid():
    results = validate.validate_files(validate.DEFAULT_JSON, validate.DEFAULT_YML)
    assert results == {name: [] for name in results}


def test_yaml_index_keys_become_strings():
    yml, errors = validate.load_yaml(validate.DEFAULT_YML)
    assert errors == []
    assert all(isinstance(k, str) for k in yml["profiles"]["default"]["codePages"])


def test_yaml_non_string_key_outside_index_maps(tmp_path):
    path = tmp_path / "bad.yml"
    path.write_text("profiles:\n  1: {}\nencodings: {}\n", encoding="utf-8")
    _, errors = validate.load_yaml(str(path))
    assert errors == ["profiles: key 1 is not a string"]


@pytest.mark.parametrize(
    "mutate, expected",
    [
        (
            lambda d: d["profiles"]["default"]["features"].pop("qrCode"),
            "'qrCode' is a required property",
        ),
        (
            lambda d: d["profiles"]["default"]["features"].update(qrcode=True),
            "Additional properties",
        ),
        (
            lambda d: d["profiles"]["default"]["codePages"].update({"01": "CP437"}),
            "does not match",
        ),
        (
            lambda d: d["profiles"]["default"]["media"].update(dpi=0),
            "is not valid under any",
        ),
        (
            lambda d: d["profiles"]["default"]["media"]["width"].pop("pixels"),
            "'pixels' is a required",
        ),
        (lambda d: d["profiles"].pop("default"), "'default' is a required property"),
        (lambda d: d.update(meta={}), "Additional properties"),
    ],
)
def test_schema_rejects(schema, data, mutate, expected):
    mutate(data)
    errors = validate.validate_document(data, schema)
    assert any(expected in e for e in errors), errors


def test_unknown_encoding_reference(schema, data):
    data["profiles"]["default"]["codePages"]["254"] = "NO-SUCH-ENCODING"
    errors = validate.reference_errors(data)
    assert errors == [
        "profiles/default/codePages/254: unknown encoding 'NO-SUCH-ENCODING'"
    ]


def test_unused_encoding(data):
    data["encodings"]["UNUSED"] = {"name": "Unused"}
    assert validate.reference_errors(data) == [
        "encodings/UNUSED: not used by any profile"
    ]


def test_consistency_reports_differences(dist, data):
    data["profiles"]["default"]["name"] = "Changed"
    del data["encodings"][next(iter(data["encodings"]))]
    errors = validate.consistency_errors(dist, data)
    assert "profiles/default/name: JSON has 'Default', YAML has 'Changed'" in errors
    assert any(e.endswith("only in JSON") for e in errors)


def test_consistency_detects_type_difference():
    assert validate.consistency_errors({"a": 1}, {"a": 1.0}) == [
        "a: JSON has 1, YAML has 1.0"
    ]
