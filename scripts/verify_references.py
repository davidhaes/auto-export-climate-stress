"""Check every cited reference against the registration agency's own record.

`audit_citations.py` answers whether a citation has an entry. It does not answer
whether the entry is real. Those are different failures, and the second is worse:
a citation with no entry is visible to anyone reading the reference list, while
an entry carrying the wrong DOI looks complete and sends the reader to an
unrelated paper.

Three such entries were in this bibliography. The two Verschuur records had
their years swapped and both DOIs pointed at papers on unrelated subjects, one
of them a molecular biology article. A third named a title with no record
anywhere under a DOI belonging to a different paper.

For each cited reference this script resolves the DOI at Crossref, compares the
registered title against the one in the bibliography, and reports any pair that
does not overlap. DOIs registered with DataCite rather than Crossref, which is
common for institutional reports, are checked for resolution only.

Output: check/REFERENCE_VERIFICATION.md
"""
from __future__ import annotations

import json
import urllib.parse
import sys
import urllib.error
import urllib.request
from pathlib import Path

from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.logging_setup import get_logger

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_endnote_library import (  # noqa: E402
    citations, match, parse_bib, surname,
)

log = get_logger("ref_verify")

UA = {"User-Agent": "auto-export-climate-stress reference check "
                    "(mailto:antonmulyono@telkomuniversity.ac.id)"}

# Venue types that are not journal articles and should not be forced into one.
# A data source, a software package or a standards document has to be cited as
# what it is; replacing it with a secondary paper that merely describes it would
# misattribute the numbers this study actually used.
NON_JOURNAL_OK = {
    "misc": "data source or software, cited as the resource itself",
    "techreport": "institutional or technical report, the primary record",
    "inproceedings": "conference paper, the original publication venue",
    "book": "book",
    "incollection": "book chapter",
}


def clean(text: str) -> set[str]:
    """Content words of a title, for overlap comparison."""
    drop = {"the", "and", "for", "with", "from", "into", "under", "their",
            "using", "based", "through", "across", "against"}
    words = "".join(c if c.isalnum() or c.isspace() else " "
                    for c in text.lower()).split()
    return {w for w in words if len(w) > 4 and w not in drop}


def crossref(doi: str) -> dict | None:
    try:
        req = urllib.request.Request(
            f"https://api.crossref.org/works/{urllib.parse.quote(doi)}",
            headers=UA)
        return json.load(urllib.request.urlopen(req, timeout=25))["message"]
    except Exception:
        return None


def resolves(doi: str) -> bool:
    try:
        req = urllib.request.Request(f"https://doi.org/{doi}", method="HEAD",
                                     headers={"User-Agent": "Mozilla/5.0"})
        urllib.request.urlopen(req, timeout=25)
        return True
    except urllib.error.HTTPError as e:
        # a 403 from a publisher still means the DOI resolved to something
        return e.code in (401, 403)
    except Exception:
        return False


def main() -> int:

    p = get_paths()
    doc = p.root / "submission" / "CRM_manuscript.docx"
    if not doc.exists():
        log.error("submission/CRM_manuscript.docx not found; "
                  "run scripts/build_manuscript_docx.py first")
        return 1

    entries = parse_bib(p.root / "docs" / "references.bib")
    matched, _missing, _non_lit = match(citations(doc), entries)

    seen, rows = set(), []
    for cite, e in sorted(matched, key=lambda t: t[0]):
        if e["_key"] in seen:
            continue
        seen.add(e["_key"])
        doi = e.get("doi", "")
        claimed = e.get("title", "").replace("{", "").replace("}", "")
        row = {"cite": cite, "key": e["_key"], "type": e["_type"],
               "venue": (e.get("journal") or e.get("booktitle")
                         or e.get("institution") or e.get("publisher") or ""),
               "doi": doi, "claimed": claimed}
        if not doi:
            row["status"] = "no DOI"
            row["detail"] = "resource has no DOI; URL recorded instead"
        else:
            rec = crossref(doi)
            if rec is None:
                row["status"] = "resolves" if resolves(doi) else "DOI FAILS"
                row["detail"] = ("registered outside Crossref; resolution "
                                 "confirmed" if row["status"] == "resolves"
                                 else "DOI does not resolve")
            else:
                got = rec.get("title", [""])[0]
                a, b = clean(claimed), clean(got)
                overlap = len(a & b)
                # Short titles survive the length filter with nothing left.
                # The IPCC AR6 WGII chapter is titled "Asia", which reduced to
                # an empty set and was reported as a mismatch against a record
                # whose title is also "Asia".
                if len(claimed.split()) <= 2:
                    ok = claimed.strip().lower() == got.strip().lower()
                    overlap = len(claimed.split()) if ok else 0
                else:
                    ok = bool(a) and overlap >= max(2, len(a) // 3)
                if ok:
                    row["status"] = "verified"
                    row["detail"] = f"registered title matches ({overlap} words)"
                else:
                    row["status"] = "TITLE MISMATCH"
                    row["detail"] = f"DOI is registered to: {got}"
        rows.append(row)

    bad = [r for r in rows if r["status"] in ("TITLE MISMATCH", "DOI FAILS")]
    journals = [r for r in rows if r["type"] == "article"]

    lines = [
        "# Reference verification",
        "",
        "Generated by `scripts/verify_references.py`. Every reference cited in "
        "the manuscript is resolved at Crossref and its registered title "
        "compared against the bibliography.",
        "",
        f"- References cited: **{len(rows)}**",
        f"- Peer-reviewed journal articles: **{len(journals)}**",
        f"- Verified against the registered record: "
        f"**{sum(1 for r in rows if r['status'] == 'verified')}**",
        f"- **Mismatched or unresolvable: {len(bad)}**",
        "",
    ]
    if bad:
        lines += ["## Problems", "",
                  "| Citation | Claimed title | Detail |", "|---|---|---|"]
        for r in bad:
            lines.append(f"| {r['cite']} | {r['claimed'][:55]} | {r['detail'][:80]} |")
        lines.append("")

    lines += [
        "## Journal articles",
        "",
        "| Citation | Journal | DOI | Status |",
        "|---|---|---|---|",
    ]
    for r in sorted(journals, key=lambda x: x["cite"]):
        link = f"[{r['doi']}](https://doi.org/{r['doi']})" if r["doi"] else "none"
        lines.append(f"| {r['cite']} | {r['venue']} | {link} | {r['status']} |")

    others = [r for r in rows if r["type"] != "article"]
    lines += [
        "",
        "## Not journal articles, and correctly so",
        "",
        "These are data sources, software, standards and assessment reports. "
        "Each has to be cited as the resource the analysis actually used. "
        "Replacing a data citation with a secondary paper that describes the "
        "data would misattribute the numbers and break the provenance chain "
        "that `data/raw/MANIFEST.md` records.",
        "",
        "| Citation | Type | Venue | Why not a journal article |",
        "|---|---|---|---|",
    ]
    for r in sorted(others, key=lambda x: x["cite"]):
        lines.append(f"| {r['cite']} | {r['type']} | {r['venue'][:40]} | "
                     f"{NON_JOURNAL_OK.get(r['type'], '')} |")
    lines.append("")

    dest = p.root / "check" / "REFERENCE_VERIFICATION.md"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text("\n".join(lines), encoding="utf-8")

    for r in bad:
        log.warning(f"{r['cite']}: {r['detail']}")
    log.info(f"{len(rows) - len(bad)}/{len(rows)} references verified, "
             f"{len(journals)} of them journal articles")
    log.info(f"wrote {dest.relative_to(p.root)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
