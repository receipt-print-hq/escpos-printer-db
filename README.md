# ESC/POS printer database

This is a community-maintained database of thermal receipt printer capabilities.

The capability data is shared by multiple open source receipt printing projects,
to allow improvements in hardware support, compatibility and localization.

Only features of ESC/POS printers are tracked at this stage. If you have a ZPL,
DPL, or ESC/P printer, it is not in-scope for being listed in this database.

## Browse

A browsable version of the printer database is hosted [here](https://mike42.me/escpos-printer-db). The single-page app that hosts this data is [also open to contributions](https://github.com/receipt-print-hq/escpos-printer-db-browser).

The [data/](https://github.com/receipt-print-hq/escpos-printer-db/tree/master/data) directory in this repository contains the actual printer data, and is where you should send corrections.

## Contribute

This project is open to any kind of contribution, eg.

- Submitting information about your printer
- Writing new profiles
- Typing up legacy code pages

### Add your printer

See: [How to get your printer included in the database](https://github.com/receipt-print-hq/escpos-printer-db/blob/master/doc/add-your-printer.md)

## Data format and releases

The collated database is in [dist/](dist/), as `capabilities.json` and
`capabilities.yml`. Both hold the same data. In the YAML file the keys of
`codePages`, `colors` and `fonts` are integers, while JSON keys are always
strings.

[schema/capabilities.schema.json](schema/capabilities.schema.json) is a
JSON Schema (draft 2020-12) for that data. Its `version` field is the schema
version; it changes only when the structure does.

To rebuild and check the database:

```bash
pip install pyyaml pyaml jsonschema
python scripts/collate.py   # rebuild dist/ from data/
python scripts/validate.py  # check both files against the schema and each other
```

Pushing a `vYY.MM.DD` tag publishes a GitHub Release with these assets:

- `capabilities.json`, `capabilities.yml`, `capabilities.schema.json`
- `release.json`: version, commit, schema version, profile and encoding
  counts, and the size and SHA-256 of each file
- `SHA256SUMS`: SHA-256 of all of the above

To check a downloaded release, run `sha256sum --check SHA256SUMS` in its
directory, or `python scripts/release.py verify <directory>`, which also
validates the data against the schema.

## License

This data and documentation is provided under [Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/). See LICENSE.md for details.

## Participating projects

- [python-escpos](https://github.com/python-escpos/python-escpos)
- [escpos-php](https://github.com/mike42/escpos-php)

