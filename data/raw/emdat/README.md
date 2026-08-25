# EM-DAT input, not redistributed

The four EM-DAT files this analysis uses are deliberately absent from the
repository and from the deposit. CRED licenses EM-DAT for use in research but
not for redistribution, and the files hold its records field for field, so
including them would breach the terms rather than help a reader.

Every other input is present, so this is the only step that requires an account.

## Reproducing them

1. Register free at https://public.emdat.be (academic use).
2. Query with:

   | Field | Value |
   |---|---|
   | Country | Indonesia |
   | Period | 2015 to 2025 |
   | Classification | Natural, all subgroups |

3. Export to xlsx and save as `data/raw/emdat/emdat_indonesia_2015_2025.xlsx`.
4. Run the parser, which writes the other three files:

   ```bash
   python scripts/parse_emdat.py
   ```

`scripts/parse_emdat.py` applies the area-of-interest filter described in
Section 3.2 of the manuscript and reduces 149 Indonesian records to the 47 that
touch the study corridor.

## Verifying you have the same data

`data/raw/MANIFEST.md` records the SHA-256 of each file as used in the published
analysis. Compare after regenerating:

```bash
python scripts/build_deposit_manifest.py
```

EM-DAT is revised as events are reassessed, so a download made later may differ.
If the checksums do not match, the manifest is the record of what the published
numbers were computed from.
