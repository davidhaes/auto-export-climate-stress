# Manuscript source input

`scripts/build_manuscript_docx.py` generates the manuscript from the processed
data, with one exception: Section 2, the literature review, is authored prose
and is carried across verbatim from `literature_review_source.docx`.

That file is not in this repository. It is the manuscript prepared for the
journal, and this repository publishes the method and the code rather than the
paper. A clone therefore reproduces every number, table and figure, but not the
manuscript document itself.

If you are working from the author's copy, edit this file to change Section 2
and rebuild. Do not edit the generated document; the next build overwrites it.
