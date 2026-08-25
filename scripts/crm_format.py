"""Formatting helpers and a compliance checker for Climate Risk Management.

Requirements encoded here come from the journal's Guide for Authors
(Elsevier, Climate Risk Management, ISSN 2212-0963), read 2026-08-25:

  * Original Research: up to 8,000 words, counting main body text plus table
    and figure captions, excluding references.
  * Abstract: 250 words maximum, must stand alone, avoid references and
    non-standard abbreviations.
  * Keywords: 1 to 7, avoiding multi-word keywords that use "and" or "of".
  * Highlights: 3 to 5 bullets, each at most 85 characters including spaces,
    submitted as a separate file with "highlights" in the filename.
  * Numbered sections, 1 then 1.1 then 1.1.1. The abstract is not numbered.
    Cross-references use the section number, never "the text".
  * Acknowledgements in their own section directly before the reference list.
  * CRediT author statement.
  * A generative-AI declaration in its own section before the reference list.
  * Research data Option C: deposit in a repository, then cite and link the
    dataset, with a [dataset] tag on the reference.
  * Tables as editable text, no vertical rules and no cell shading, captions
    with the table, notes below the body.
  * Figures as separate files named Figure_1, Figure_2 and so on, each with a
    caption giving a brief title and a description, at least 300 dpi.
  * Maps must show only the area studied and must carry the note that map
    lines delineate study areas and do not necessarily depict accepted
    national boundaries.
  * Equations as editable text, numbered consecutively, variables in italic.
  * Single-column Word layout, .docx.
"""
from __future__ import annotations

import re

from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

WORD_LIMIT = 8000
ABSTRACT_LIMIT = 250
HIGHLIGHT_CHARS = 85
HIGHLIGHT_MIN, HIGHLIGHT_MAX = 3, 5
KEYWORD_MAX = 7

MAP_NOTE = ("Map lines delineate study areas and do not necessarily depict "
            "accepted national boundaries.")


def horizontal_rules_only(table) -> None:
    """Strip vertical rules and shading, which the journal asks authors to avoid.

    Leaves top, bottom and inside-horizontal borders so the table stays legible
    in the classic scientific style the journal typesets into.
    """
    tbl = table._tbl
    pr = tbl.tblPr
    for old in pr.findall(qn("w:tblBorders")):
        pr.remove(old)
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "bottom", "insideH"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "6")
        el.set(qn("w:color"), "000000")
        borders.append(el)
    for edge in ("left", "right", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "none")
        el.set(qn("w:sz"), "0")
        borders.append(el)
    pr.append(borders)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for row in table.rows:
        for cell in row.cells:
            tcPr = cell._tc.get_or_add_tcPr()
            for sh in tcPr.findall(qn("w:shd")):
                tcPr.remove(sh)


def count_words(doc) -> dict:
    """Word count as the journal defines it for the limit."""
    body, captions, abstract = 0, 0, 0
    in_abstract = False
    for p in doc.paragraphs:
        t = p.text.strip()
        if not t:
            continue
        style = p.style.name
        if style.startswith("Heading") and t.lower().startswith("abstract"):
            in_abstract = True
            continue
        if style.startswith("Heading") and not t.lower().startswith("abstract"):
            in_abstract = False
        n = len(t.split())
        if in_abstract:
            abstract += n
            continue
        if re.match(r"^(Table|Fig(ure)?\.?)\s+\d+\.", t):
            captions += n
        elif t.lower().startswith("references"):
            break
        else:
            body += n
    return {"body": body, "captions": captions,
            "counted_total": body + captions, "abstract": abstract}


def check(doc, highlights: list[str], keywords: list[str]) -> list[str]:
    """Return a list of compliance problems. Empty list means compliant."""
    problems = []
    wc = count_words(doc)
    if wc["counted_total"] > WORD_LIMIT:
        problems.append(
            f"word count {wc['counted_total']} exceeds the {WORD_LIMIT} limit "
            f"by {wc['counted_total'] - WORD_LIMIT}"
        )
    if wc["abstract"] > ABSTRACT_LIMIT:
        problems.append(
            f"abstract {wc['abstract']} words exceeds the {ABSTRACT_LIMIT} limit"
        )
    if not (HIGHLIGHT_MIN <= len(highlights) <= HIGHLIGHT_MAX):
        problems.append(
            f"{len(highlights)} highlights, the journal asks for "
            f"{HIGHLIGHT_MIN} to {HIGHLIGHT_MAX}"
        )
    for h in highlights:
        if len(h) > HIGHLIGHT_CHARS:
            problems.append(
                f"highlight is {len(h)} characters, over the "
                f"{HIGHLIGHT_CHARS} limit: {h[:60]}..."
            )
    if len(keywords) > KEYWORD_MAX:
        problems.append(f"{len(keywords)} keywords, maximum is {KEYWORD_MAX}")
    for k in keywords:
        if re.search(r"\b(and|of)\b", k, re.I):
            problems.append(f"keyword uses 'and' or 'of': {k}")

    text = "\n".join(p.text for p in doc.paragraphs)
    for required in ("Acknowledgements", "CRediT",
                     "Declaration of generative AI"):
        if required.lower() not in text.lower():
            problems.append(f"missing required section: {required}")
    if "[dataset]" not in text:
        problems.append(
            "no [dataset] reference; the journal applies research data "
            "Option C, which requires depositing the data and citing it"
        )
    return problems
