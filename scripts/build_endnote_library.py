"""Build an EndNote-importable library from the citations in the manuscript.

The author's EndNote library was empty, so the reference list has to be built
from scratch. Doing that by hand from a 48-entry BibTeX file is slow, and the
failure mode is silent: a mistyped year or a wrong volume survives into the
published reference list without anything complaining.

This script reads the citations out of the submitted manuscript, matches each
one against `docs/references.bib`, and writes RIS, the format EndNote imports
natively. It also writes a worklist naming every citation the bib cannot cover,
quoting the sentence it appears in, so the author can find the source they
actually read rather than guess at it.

Nothing here invents a reference. A citation with no entry is reported as
missing, never filled with a plausible-looking record.

Outputs
  submission/references.ris      import into EndNote
  check/CITATION_WORKLIST.md     what is covered, what is missing, with links
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import docx

from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.logging_setup import get_logger

log = get_logger("endnote")

# BibTeX entry type to RIS reference type
RIS_TYPE = {
    "article": "JOUR",
    "inproceedings": "CPAPER",
    "conference": "CPAPER",
    "book": "BOOK",
    "inbook": "CHAP",
    "incollection": "CHAP",
    "techreport": "RPRT",
    "misc": "GEN",
    "dataset": "DATA",
    "online": "ELEC",
}

# Cited in the text but not literature: the study's own deposit, which cannot
# have an entry until the DOI is minted.
NON_LITERATURE = {
    "Simangunsong and Azis": "The study's own data deposit. The reference entry "
                             "is written once the DOI is minted.",
}

# Institutional and edited works are cited by the body that issued them but
# stored under an editor or a full institutional name, so a surname match cannot
# find them. Maps the name used in the text to the BibTeX key.
ALIAS = {
    ("ipcc", "2022"): "ipcc2022ar6wg2asia",
    ("ipcc", "2014"): "ipcc2014ar5wg2",
    ("wmo", "2012"): "wmo2012spi",
    ("un comtrade", "2025"): "uncomtrade",
    ("cred", "2025"): "cred2025emdat",
    ("openstreetmap contributors", "2025"): "osm2025",
    ("adb", "2021"): "adb2021indonesia",
}


def parse_bib(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    out = []
    for m in re.finditer(r"@(\w+)\{([^,]+),(.*?)\n\}", text, re.S):
        kind, key, body = m.group(1).lower(), m.group(2).strip(), m.group(3)
        fields = {}
        pattern = r"(\w+)\s*=\s*[{\"](.*?)[}\"]\s*,?\s*(?=\n\s*\w+\s*=|\s*$)"
        for fm in re.finditer(pattern, body, re.S):
            fields[fm.group(1).lower()] = " ".join(fm.group(2).split())
        fields["_type"] = kind
        fields["_key"] = key
        out.append(fields)
    return out


def surname(author_field: str) -> str:
    """First author's surname, with LaTeX accent braces stripped."""
    first = author_field.split(" and ")[0]
    sn = first.split(",")[0] if "," in first else first.split()[-1]
    sn = re.sub(r"\\[a-zA-Z]+", "", sn)
    return sn.replace("{", "").replace("}", "").replace("~", "").strip()


def citations(doc_path: Path) -> dict[str, str]:
    """Every author-year citation in the body, with the sentence around it."""
    paras = [p.text for p in docx.Document(doc_path).paragraphs]
    text = " ".join(paras).split("To be finalised in Elsevier")[0]
    found: dict[str, str] = {}

    def record(name: str, year: str, at: int) -> None:
        key = f"{name} ({year})"
        if key in found:
            return
        seg = text[max(0, at - 200):at + 120]
        cut = seg.find(". ")
        if 0 <= cut < 120:
            seg = seg[cut + 2:]
        found[key] = " ".join(seg.split())

    for m in re.finditer(r"\(([^()]*\d{4}[a-z]?[^()]*)\)", text):
        for part in m.group(1).split(";"):
            mm = re.match(r"\s*([A-Z][^,]*?),\s*(\d{4}[a-z]?)\s*$", part.strip())
            if mm:
                record(mm.group(1).strip(), mm.group(2), m.start())

    narrative = (r"\b([A-Z][A-Za-zÀ-ſ'\-]+"
                 r"(?:\s+(?:et al\.|and\s+[A-Z][A-Za-zÀ-ſ'\-]+))?)"
                 r"\s*\((\d{4}[a-z]?)\)")
    for m in re.finditer(narrative, text):
        record(m.group(1).strip(), m.group(2), m.start())
    return found


def to_ris(e: dict) -> str:
    lines = [f"TY  - {RIS_TYPE.get(e['_type'], 'GEN')}"]
    for a in e.get("author", "").split(" and "):
        a = re.sub(r"\\[a-zA-Z]+", "", a).replace("{", "").replace("}", "")
        a = a.replace("~", "").strip()
        if a:
            lines.append(f"AU  - {a}")
    lines.append("TI  - " + e.get("title", "").replace("{", "").replace("}", ""))
    if e.get("journal"):
        lines.append(f"JO  - {e['journal']}")
    if e.get("booktitle"):
        lines.append(f"T2  - {e['booktitle']}")
    if e.get("institution"):
        lines.append(f"PB  - {e['institution']}")
    if e.get("publisher"):
        lines.append(f"PB  - {e['publisher']}")
    if e.get("year"):
        lines.append(f"PY  - {e['year']}")
    if e.get("volume"):
        lines.append(f"VL  - {e['volume']}")
    if e.get("number"):
        lines.append(f"IS  - {e['number']}")
    if e.get("pages"):
        pages = e["pages"].replace("--", "-")
        if "-" in pages:
            sp, ep = pages.split("-", 1)
            lines += [f"SP  - {sp.strip()}", f"EP  - {ep.strip()}"]
        else:
            lines.append(f"SP  - {pages}")
    where = e.get("address") or e.get("place_published")
    if where:
        lines.append(f"CY  - {where}")
    if e.get("doi"):
        lines.append(f"DO  - {e['doi']}")
        lines.append(f"UR  - https://doi.org/{e['doi']}")
    elif e.get("url"):
        lines.append(f"UR  - {e['url']}")
    if e.get("note"):
        lines.append(f"N1  - {e['note']}")
    lines.append("ER  - ")
    return "\n".join(lines)


def link_for(e: dict) -> str:
    if e.get("doi"):
        return f"https://doi.org/{e['doi']}"
    return e.get("url", "")


def match(cites: dict[str, str], entries: list[dict]):
    by_surname: dict[str, list[dict]] = {}
    for e in entries:
        by_surname.setdefault(surname(e.get("author", "?")).lower(), []).append(e)

    matched, missing, non_lit = [], [], []
    for cite, context in sorted(cites.items()):
        name, year = cite.rsplit(" (", 1)
        year = year.rstrip(")")
        # `\b` after the full stop in "et al." never matches, because a word
        # boundary needs a word character on one side and the next character is
        # a space. The split silently failed and every "X et al." citation went
        # unmatched.
        base = re.split(r"\s+(?:et al\.?|and)(?:\s|$)", name)[0].strip().lower()
        hit = None
        alias_key = ALIAS.get((name.strip().lower(), year))
        if alias_key:
            hit = next((e for e in entries if e["_key"] == alias_key), None)
        for cand in [] if hit else by_surname.get(base, []):
            if cand.get("year", "").startswith(year[:4]):
                hit = cand
                break
        if hit is None:
            # institutional authors are stored whole, so try containment
            for e in entries:
                if base and base in e.get("author", "").lower() \
                        and e.get("year", "").startswith(year[:4]):
                    hit = e
                    break
        if hit is not None:
            matched.append((cite, hit))
        elif any(k in cite for k in NON_LITERATURE):
            non_lit.append((cite, context))
        else:
            missing.append((cite, context))
    return matched, missing, non_lit


def main() -> int:
    p = get_paths()
    doc = p.root / "submission" / "CRM_manuscript.docx"
    if not doc.exists():
        log.error("submission/CRM_manuscript.docx not found; "
                  "run scripts/build_manuscript_docx.py first")
        return 1

    entries = parse_bib(p.root / "docs" / "references.bib")
    cites = citations(doc)
    matched, missing, non_lit = match(cites, entries)

    ris = p.root / "submission" / "references.ris"
    ris.parent.mkdir(parents=True, exist_ok=True)
    seen, blocks = set(), []
    for _cite, e in matched:
        if e["_key"] in seen:
            continue
        seen.add(e["_key"])
        blocks.append(to_ris(e))
    ris.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")

    flagged = sum(1 for e in entries
                  if "NEEDS VERIFICATION" in str(e.get("note", "")).upper())

    lines = [
        "# Citation worklist",
        "",
        "Generated by `scripts/build_endnote_library.py` from "
        "`submission/CRM_manuscript.docx` and `docs/references.bib`.",
        "",
        "## Summary",
        "",
        f"- Citations in the manuscript body: **{len(cites)}**",
        f"- Covered by a reference entry: **{len(matched)}**",
        f"- Not literature, handled separately: **{len(non_lit)}**",
        f"- **Still to supply: {len(missing)}**",
        "",
        "## Importing into EndNote",
        "",
        "`submission/references.ris` holds every covered entry in RIS, which "
        "EndNote imports natively.",
        "",
        "1. In EndNote, File, Import, File.",
        "2. Choose `submission/references.ris`.",
        "3. Set Import Option to **Reference Manager (RIS)**.",
        "4. Duplicates: **Import All** for a fresh library.",
        "5. Set the output style to an Elsevier name-year style, for example "
        "*Elsevier Harvard (with titles)*, before inserting citations.",
        "",
        "Once the records are in EndNote the links below serve no further "
        "purpose. They are here so each record can be checked against its "
        "source before importing.",
        "",
        "## Covered",
        "",
        "| Citation | Reference | Link |",
        "|---|---|---|",
    ]
    for cite, e in sorted(matched, key=lambda t: t[0]):
        au = surname(e.get("author", "?"))
        title = e.get("title", "").replace("{", "").replace("}", "")
        if len(title) > 85:
            title = title[:82] + "..."
        link = link_for(e)
        link_md = f"[link]({link})" if link else "no DOI or URL on record"
        lines.append(f"| {cite} | {au}, {e.get('year', '?')}. {title} | {link_md} |")

    if non_lit:
        lines += ["", "## Not literature", "",
                  "| Citation | How it is handled |", "|---|---|"]
        for cite, _ in non_lit:
            why = next(v for k, v in NON_LITERATURE.items() if k in cite)
            lines.append(f"| {cite} | {why} |")

    lines += [
        "",
        "## Still to supply",
        "",
        "These appear in Section 2, the literature review carried across from "
        "the original draft. No entry exists for them, and none was invented. "
        "Copy each record from the source you read. Where a source cannot be "
        "found, delete the sentence rather than leave an unverifiable citation: "
        "every one of these supports a background statement, not a result.",
        "",
        "| Citation | Sentence it appears in |",
        "|---|---|",
    ]
    for cite, ctx in sorted(missing):
        lines.append(f"| **{cite}** | {ctx[:240]} |")

    lines += [
        "",
        "## Entries flagged for verification",
        "",
        f"{flagged} entries in `docs/references.bib` carry a "
        "`% NEEDS VERIFICATION` comment: the work is real but the DOI or page "
        "range was not confirmed against the publisher record. Search the file "
        "for that string and check each one before submitting.",
        "",
    ]

    dest = p.root / "check" / "CITATION_WORKLIST.md"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text("\n".join(lines), encoding="utf-8")

    log.info(f"{len(matched)}/{len(cites)} citations covered, "
             f"{len(missing)} to supply")
    log.info(f"wrote {ris.relative_to(p.root)} with {len(blocks)} RIS records")
    log.info(f"wrote {dest.relative_to(p.root)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
