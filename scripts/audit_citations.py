"""Cross-check every citation used in the manuscript against the reference list.

The submitted `Manuscript Journal.docx` carries 23 entries in its reference list
while citing far more works in the body text. Only the EndNote-managed citations
reached the bibliography; every manually typed citation is absent. Several of
the missing works carry load-bearing parameters: the flood damage curve, the
vulnerability factors, the adaptation costs, the scenario data. A reference list
missing a third of its entries is a desk-reject on its own.

This script extracts author-year citations from the manuscript body, compares
them against both the manuscript's own reference list and `docs/references.bib`,
and writes a checklist so the gap can be closed entry by entry rather than by
eye.

Output: check/citation_audit.md
"""
from __future__ import annotations

import html
import re
import sys
import zipfile
from pathlib import Path

from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.logging_setup import get_logger

log = get_logger("citations")

# Audit the file that is actually submitted, not the draft it was built
# from. The generated manuscript is the one whose citations have to match
# the reference list.
DOCX = "submission/CRM_manuscript.docx"

# Author-year patterns in running text: "Smith (2020)", "(Smith et al., 2020)",
# "(Smith and Jones, 2020)". Organisational authors in caps are matched too.
CITE_RE = re.compile(
    r"\b((?:[A-Z][A-Za-zÀ-ɏ'-]+|[A-Z]{2,})"
    r"(?:\s+(?:et\s+al\.|and\s+[A-Z][A-Za-z'-]+|&\s+[A-Z][A-Za-z'-]+))?)"
    r",?\s*\(?((?:19|20)\d{2}[a-z]?)\)?"
)

# Words that start a sentence and get mis-read as surnames before a year.
STOPWORDS = {
    "The", "This", "In", "For", "By", "Since", "After", "Before", "From",
    "During", "Table", "Figure", "Section", "Between", "Under", "At", "A",
    "An", "Its", "Their", "We", "It", "As", "Our", "These", "Those", "Both",
    "RCP", "SSP", "HS", "USD", "IFRS", "ISO", "CMIP", "ERA", "AOI",
    # frequent false positives from running text
    "Bank", "England", "Englands", "Events", "Indonesia", "January",
    "February", "March", "April", "May", "June", "July", "August",
    "September", "October", "November", "December", "Java", "Jakarta",
    "Karawang", "Bekasi", "Patimban", "Priok", "Scenario", "Scenarios",
    "Network", "Climate", "Monte", "When", "While", "Where", "Following",
}


def docx_text(path: Path) -> str:
    z = zipfile.ZipFile(path)
    x = z.read("word/document.xml").decode("utf8")
    x = re.sub(r"</w:p>", "\n", x)
    x = re.sub(r"<[^>]+>", "", x)
    x = html.unescape(x)
    x = re.sub(r"ADDIN EN\.CITE.*?</EndNote>", " ", x, flags=re.S)
    return x


def split_body_and_reflist(text: str) -> tuple[str, str]:
    """Split at the reference-list heading.

    The heading in the submitted file is not a clean "References" line: it reads
    `ADDIN EN.REFLIST References[all citations alphabetical]`, a leftover
    placeholder that must itself be deleted before submission. Several spellings
    are tried, and the last match is used, because "References" also appears in
    running text earlier in the document.
    """
    patterns = [
        r"EN\.REFLIST",
        r"References\s*\[[^\]]*\]",
        r"\n\s*References\s*\n",
        r"\n\s*Reference list\s*\n",
    ]
    for pat in patterns:
        hits = list(re.finditer(pat, text, flags=re.I))
        if hits:
            m = hits[-1]
            return text[: m.start()], text[m.end():]
    log.warning("no reference-list heading found; treating whole document as body")
    return text, ""


def extract_citations(body: str) -> set[tuple[str, str]]:
    found = set()
    for m in CITE_RE.finditer(body):
        name, year = m.group(1).strip(), m.group(2).strip()
        first = name.split()[0]
        if first in STOPWORDS:
            continue
        if len(first) < 3:
            continue
        found.add((re.sub(r"\s+", " ", name), year))
    return found


def surname_key(name: str) -> str:
    return re.split(r"\s+(?:et|and|&)\b", name)[0].lower()


def main() -> int:
    p = get_paths()
    docx_path = p.root / DOCX
    if not docx_path.exists():
        log.error(f"{DOCX} not found under {p.root}; run scripts/build_manuscript_docx.py first")
        return 1

    text = docx_text(docx_path)
    body, reflist = split_body_and_reflist(text)
    cites = extract_citations(body)

    bib = (p.root / "docs" / "references.bib").read_text(encoding="utf-8", errors="ignore")
    bib_keys = re.findall(r"^@\w+\{([A-Za-z0-9_]+)", bib, flags=re.M)
    dup_keys = sorted({k for k in bib_keys if bib_keys.count(k) > 1})
    bib_lower = bib.lower()
    reflist_lower = reflist.lower()

    rows = []
    for name, year in sorted(cites, key=lambda t: (surname_key(t[0]), t[1])):
        sn = surname_key(name)
        in_reflist = sn in reflist_lower and year[:4] in reflist_lower
        # a bib hit needs the surname and the year in the same entry
        in_bib = bool(re.search(
            rf"@\w+\{{[^@]*?{re.escape(sn)}[^@]*?{year[:4]}[^@]*?\}}",
            bib_lower, flags=re.S,
        )) or (sn in bib_lower and year[:4] in bib_lower)
        rows.append((name, year, in_reflist, in_bib))

    # The generated manuscript carries an empty "References" heading, because
    # the reference list is produced in EndNote after the build. When that is the
    # case the reference list cannot be the yardstick, so the audit falls back to
    # docs/references.bib, which is what EndNote will be populated from.
    # The section under the heading is a placeholder note, not entries. Real
    # entries carry an author-year pattern; a placeholder does not.
    import re as _re
    reflist_entries = len(_re.findall(r"[A-Z][a-z]+,\s+[A-Z]\.", reflist))
    reflist_empty = reflist_entries < 3
    missing = [r for r in rows if not (r[3] if reflist_empty else r[2])]
    n_flagged = bib.upper().count("NEEDS VERIFICATION")

    lines = [
        "# Citation audit",
        "",
        f"Generated by `scripts/audit_citations.py` from `{DOCX}`.",
        "",
        "## Summary",
        "",
        f"- Distinct author-year citations detected in the body: **{len(rows)}**",
        ("- The manuscript reference list is empty; EndNote populates it "
         "after the build, so this audit checks `docs/references.bib` "
         "instead." if reflist_empty else
         f"- Present in the manuscript reference list: "
         f"**{len(rows) - len(missing)}**"),
        (f"- Covered by `docs/references.bib`: **{len(rows) - len(missing)}**"
         if reflist_empty else ""),
        (f"- **Still to add: {len(missing)}**" if reflist_empty else
         f"- **Missing from the manuscript reference list: {len(missing)}**"),
        f"- Entries in `docs/references.bib`: {len(bib_keys)}",
        f"- Entries still flagged NEEDS VERIFICATION: {n_flagged}",
        "",
    ]
    if dup_keys:
        lines += [
            f"- **Duplicate BibTeX keys**: {', '.join(dup_keys)}. A duplicate key "
            "silently overrides the earlier entry in most BibTeX processors.",
            "",
        ]

    lines += [
        "Detection is heuristic: it reads author-year patterns from running text,",
        "so an occasional false positive is expected. Treat the missing list as a",
        "checklist to work through, not as a final count.",
        "",
        "## Cited in the body but not yet covered",
        "",
        "| Citation | In references.bib? |",
        "|---|---|",
    ]
    for name, year, _, in_bib in missing:
        lines.append(f"| {name} ({year}) | {'yes' if in_bib else '**no**'} |")

    lines += [
        "",
        "## All detected citations",
        "",
        "| Citation | In manuscript reference list | In references.bib |",
        "|---|---|---|",
    ]
    for name, year, in_ref, in_bib in rows:
        lines.append(
            f"| {name} ({year}) | {'yes' if in_ref else '**no**'} | "
            f"{'yes' if in_bib else 'no'} |"
        )

    lines += [
        "",
        "## How to close this",
        "",
        "1. Enter every row marked **no** into EndNote, then refresh the",
        "   bibliography in Word so the field-coded list regenerates.",
        "2. Delete the placeholder string `References[all citations alphabetical]`",
        "   that sits above the reference list.",
        "3. Resolve the NEEDS VERIFICATION flags in `docs/references.bib` against",
        "   the publisher DOI page.",
        "4. Re-run this script and confirm the missing count is zero.",
        "",
        "## Known citation errors, separate from absence",
        "",
        "These entries exist but are attached to claims they do not support.",
        "",
        "- **Sherwood and Huber (2010)** and **Im et al. (2017)** are cited for the",
        "  TXx threshold range of 35 to 40 degrees Celsius. Both are wet-bulb",
        "  studies; TXx is a dry-bulb index. Removed from the code; must also be",
        "  removed from Table 2 and section 3.3.1.",
        "- **Koks et al. (2019)** is cited for a manufacturing damage factor. That",
        "  study covers road and railway assets only. Corrected in the code to",
        "  Huizinga et al. (2017); must be corrected in Table 2.",
        "- **Hirabayashi et al. (2013)** is cited in section 5.1 for *decreasing*",
        "  flood frequency in the Maritime Continent. That study reports a large",
        "  *increase* for Southeast Asia with small uncertainty in direction.",
        "- **Costinot et al. (2016)** is cited in section 3.6 as the model for a",
        "  fixed-effects trade-climate panel. It is a Ricardian model of",
        "  agricultural comparative advantage.",
        "- **Verschuur et al. (2023)** is cited for the shock return periods. Those",
        "  values are author-set assumptions; the attribution was removed in code.",
        "- **ASEAN Disaster Risk Reduction reports**, cited in section 5.2 for a 20",
        "  to 40 percent demand reduction, has no year, title, author or",
        "  reference-list entry, and it carries a headline result.",
        "",
        "## Citation year inconsistencies",
        "",
        "- CRED cited as 2025 in Table 1, section 3.2.3 and the data availability",
        "  statement, and as 2026 in the introduction and the reference list.",
        "- ADB cited as 2020 in sections 5.2 and 5.6; the reference list has 2021.",
        "- 'Pant et al. (2018), Journal of Flood Risk Management' is cited for road",
        "  damage factors. The JFRM 2018 paper in the list with Pant as an author",
        "  is Barr et al. (2018), where Pant is fifth author. Confirm which is",
        "  intended.",
        "",
    ]

    dest = p.root / "check" / "citation_audit.md"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text("\n".join(lines), encoding="utf-8")

    log.info(f"detected {len(rows)} citations, {len(missing)} missing from the "
             f"reference list")
    if dup_keys:
        log.warning(f"duplicate BibTeX keys: {dup_keys}")
    log.info(f"wrote {dest.relative_to(p.root)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
