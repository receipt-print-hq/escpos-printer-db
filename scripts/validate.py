#!/usr/bin/env python3

"""
Validate the collated capabilities files in dist/.

Checks, for both dist/capabilities.json and dist/capabilities.yml:

- the document matches schema/capabilities.schema.json,
- every code page a profile names exists in 'encodings',
- every encoding is used by at least one profile.

It then checks that both files hold the same data.

The YAML output writes the keys of codePages, colors and fonts as integers,
while JSON object keys are always strings. Before validating, those keys are
turned into strings, so both files are checked against the same schema. A
non-string key anywhere else is reported as an error.

Exit status is 0 when everything is valid and 1 otherwise.
"""

import argparse
import json
import os
import sys

import jsonschema
import yaml

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEFAULT_SCHEMA = os.path.join(ROOT, "schema", "capabilities.schema.json")
DEFAULT_JSON = os.path.join(ROOT, "dist", "capabilities.json")
DEFAULT_YML = os.path.join(ROOT, "dist", "capabilities.yml")

# Maps whose keys are numeric indices; YAML writes these keys as integers.
INDEX_MAPS = ("codePages", "colors", "fonts")


def load_schema(path=DEFAULT_SCHEMA):
    """Load the schema and check that it is itself a valid JSON Schema."""
    with open(path, encoding="utf-8") as f:
        schema = json.load(f)
    jsonschema.Draft202012Validator.check_schema(schema)
    return schema


def load_json(path):
    """Load a JSON capabilities file."""
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_yaml(path):
    """
    Load a YAML capabilities file.

    Returns the data with integer keys of the index maps turned into strings,
    and a list of errors for non-string keys found anywhere else.
    """
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    errors = []
    return _stringify_index_keys(data, (), errors), errors


def _stringify_index_keys(node, path, errors):
    if isinstance(node, list):
        return [
            _stringify_index_keys(v, path + (i,), errors) for i, v in enumerate(node)
        ]
    if not isinstance(node, dict):
        return node
    in_index_map = bool(path) and path[-1] in INDEX_MAPS
    result = {}
    for key, value in node.items():
        if not isinstance(key, str):
            if in_index_map and isinstance(key, int) and not isinstance(key, bool):
                key = str(key)
            else:
                errors.append(f"{format_path(path)}: key {key!r} is not a string")
                key = str(key)
        result[key] = _stringify_index_keys(value, path + (key,), errors)
    return result


def format_path(path):
    """Render a path like ('profiles', 'TM-T88V', 'fonts') as profiles/TM-T88V/fonts."""
    return "/".join(str(p) for p in path) or "(root)"


def schema_errors(data, schema):
    """Return schema violations as sorted, readable messages."""
    validator = jsonschema.Draft202012Validator(schema)
    messages = [
        f"{format_path(error.absolute_path)}: {error.message}"
        for error in validator.iter_errors(data)
    ]
    return sorted(messages)


def reference_errors(data):
    """
    Return errors a schema cannot express: code page references must resolve,
    and every encoding must be used by some profile.
    """
    if not isinstance(data, dict):
        return []
    profiles = data.get("profiles")
    encodings = data.get("encodings")
    if not isinstance(profiles, dict) or not isinstance(encodings, dict):
        return []
    errors = []
    used = set()
    for profile_name, profile in sorted(profiles.items()):
        code_pages = profile.get("codePages") if isinstance(profile, dict) else None
        if not isinstance(code_pages, dict):
            continue
        for index, encoding in sorted(code_pages.items()):
            used.add(encoding)
            if encoding not in encodings:
                errors.append(
                    f"profiles/{profile_name}/codePages/{index}: unknown encoding {encoding!r}"
                )
    for encoding in sorted(set(encodings) - used):
        errors.append(f"encodings/{encoding}: not used by any profile")
    return errors


def validate_document(data, schema):
    """Return all schema and reference errors for one loaded document."""
    return schema_errors(data, schema) + reference_errors(data)


def consistency_errors(json_data, yml_data):
    """Return an error for each path where the two documents differ."""
    errors = []
    _compare(json_data, yml_data, (), errors)
    return errors


def _compare(a, b, path, errors):
    where = format_path(path)
    if isinstance(a, dict) and isinstance(b, dict):
        for key in sorted(set(a) - set(b)):
            errors.append(f"{format_path(path + (key,))}: only in JSON")
        for key in sorted(set(b) - set(a)):
            errors.append(f"{format_path(path + (key,))}: only in YAML")
        for key in sorted(set(a) & set(b)):
            _compare(a[key], b[key], path + (key,), errors)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            errors.append(f"{where}: {len(a)} items in JSON, {len(b)} in YAML")
        for i, (x, y) in enumerate(zip(a, b)):
            _compare(x, y, path + (i,), errors)
    elif type(a) is not type(b) or a != b:
        errors.append(f"{where}: JSON has {a!r}, YAML has {b!r}")


def validate_files(json_path, yml_path, schema_path=DEFAULT_SCHEMA):
    """
    Validate both output files and their consistency.

    Returns a dict mapping a short label to its list of errors; every list is
    empty when the files are valid.
    """
    schema = load_schema(schema_path)
    json_data = load_json(json_path)
    yml_data, yml_key_errors = load_yaml(yml_path)
    return {
        os.path.basename(json_path): validate_document(json_data, schema),
        os.path.basename(yml_path): yml_key_errors
        + validate_document(yml_data, schema),
        "JSON/YAML consistency": consistency_errors(json_data, yml_data),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument(
        "--schema", default=DEFAULT_SCHEMA, help="schema file (default: %(default)s)"
    )
    parser.add_argument(
        "--json",
        default=DEFAULT_JSON,
        help="JSON output to check (default: %(default)s)",
    )
    parser.add_argument(
        "--yml", default=DEFAULT_YML, help="YAML output to check (default: %(default)s)"
    )
    args = parser.parse_args(argv)

    results = validate_files(args.json, args.yml, args.schema)
    failed = False
    for label, errors in results.items():
        if errors:
            failed = True
            print(f"{label}: {len(errors)} error(s)")
            for error in errors:
                print(f"  {error}")
        else:
            print(f"{label}: OK")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
