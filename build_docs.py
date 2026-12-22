# /// script
# requires-python = ">=3.12"
# dependencies = ["pylode==3.6.1", "rdflib==7.6.0", "html5lib==1.1", "lxml==6.2.1"]
# ///
"""Build scores.html from scores.ttl. Run with uv run build_docs.py [--check]."""

import argparse
import json
import logging
from collections import Counter
from pathlib import Path

import html5lib
import pylode
from lxml import etree
from rdflib import OWL, URIRef

ROOT = Path(__file__).resolve().parent
ONTOLOGY = URIRef("https://linked.data.gov.au/def/scores")

# Published fragments, indexed by term IRI suffix. pyLODE can derive different
# fragments from the same terms when presentation order or labels change.
ANCHORS = {
    "Score": ("Score",),
    "CareScore": ("CareScore", "CAREScore"),
    "FairScore": ("FairScore", "FAIRScore"),
    "LcLabelsScore": ("LcLabelsScore", "LocalContextLabelsScore"),
    "hasScore": ("hasScore",),
    "refResource": ("refResource", "ReferenceResource"),
    "refTime": ("refTime", "ReferenceTime"),
    "scoreValue": ("scorevalue",),
    "fairScoreValue": ("fairScoreValue",),
    "careScoreValue": ("careScoreValue",),
    "fairFScore": ("fairFScore",),
    "fairAScore": ("fairAScore",),
    "fairIScore": ("fairIScore",),
    "fairRScore": ("fairRScore",),
}


def add_overview(doc):
    for name in ("scores.png", "scores.svg"):
        if not (ROOT / name).is_file():
            raise FileNotFoundError(ROOT / name)

    section = etree.fromstring(b"""<div class="section" id="overview">
        <h2>Overview</h2>
        <figure>
          <a href="scores.svg"><img src="scores.png" style="max-width:100%;height:auto" alt="A resource links to a score, which groups observations. CARE and FAIR point values are non-negative integers."/></a>
          <figcaption>Scores, observations and point values. <a href="scores.svg">View the full diagram</a>.</figcaption>
        </figure>
      </div>""")
    section.tail = "\n      "
    doc.find('.//div[@id="classes"]').addprevious(section)
    item = etree.fromstring(b'<li><h4><a href="#overview">Overview</a></h4></li>')
    item.tail = "\n        "
    doc.xpath('//*[@id="toc"]//li[h4/a/@href="#classes"]')[0].addprevious(item)


def preserve_anchors(doc):
    terms = {
        div.findtext(".//code"): div
        for div in doc.findall('.//div[@class="property entity"]')
    }
    for suffix, anchors in ANCHORS.items():
        iri = f"{ONTOLOGY}/{suffix}"
        if iri not in terms:
            raise ValueError(f"Missing documentation for published term {iri}")
        section = terms[iri]
        for anchor in anchors:
            if section.get("id") != anchor:
                alias = etree.Element("span", id=anchor)
                alias.tail = section.text
                section.insert(0, alias)

    # Retain the older namespace links even when pyLODE omits those prefixes.
    sdo = doc.find('.//dt[@id="sdo"]')
    sdo.text = None
    etree.SubElement(sdo, "span", id="schema").text = "sdo"
    if doc.find('.//dt[@id="prov"]') is None:
        term = etree.fromstring(b'<dt id="prov">prov</dt>')
        value = etree.fromstring(b"<dd><code>http://www.w3.org/ns/prov#</code></dd>")
        term.tail = value.tail = "\n          "
        sdo.addprevious(term)
        sdo.addprevious(value)

    # The SVG in the creator's ORCID link repeats the same ID three times.
    for i, node in enumerate(doc.findall('.//*[@id="Path"]')[1:], start=1):
        node.set("id", f"orcid-path-{i}")
    # html5lib serialises the unused xmlns:xlink declaration as an xlink attribute.
    for svg in doc.findall(".//{http://www.w3.org/2000/svg}svg"):
        svg.attrib.pop("{http://www.w3.org/2000/xmlns/}xlink", None)


def build():
    if pylode.__version__ != "3.6.1":
        raise ValueError("Use pyLODE 3.6.1 for this build")
    page = pylode.OntPub(ROOT / "scores.ttl", sort_subjects=False)
    doc = html5lib.parse(page.make_html(), treebuilder="lxml", namespaceHTMLElements=False)
    add_overview(doc)
    preserve_anchors(doc)

    # The version IRI identifies a resource outside this HTML document.
    version = page.ont.value(ONTOLOGY, OWL.versionIRI, any=False)
    if version:
        link, = doc.xpath(
            '//dt[a/@href=$predicate]/following-sibling::dd[1]/a',
            predicate=str(OWL.versionIRI),
        )
        link.set("href", str(version))
    doc.find('.//a[@id="version"]').set(
        "href", f"https://github.com/RDFLib/pyLODE/releases/tag/{pylode.__version__}"
    )

    # RDF iteration order can vary between runs.
    script = doc.find('.//script[@type="application/ld+json"]')
    nodes = sorted(json.loads(script.text), key=lambda node: node["@id"])
    script.text = "\n" + json.dumps(nodes, indent=2, sort_keys=True).replace("<", "\\u003c") + "\n"

    ids = Counter(doc.xpath("//@id"))
    duplicates = {key for key, count in ids.items() if count > 1}
    links = {href[1:] for href in doc.xpath("//@href") if href.startswith("#")}
    missing = links - ids.keys()
    if missing or duplicates:
        raise ValueError(f"Missing HTML targets {missing}, duplicate IDs {duplicates}")

    rendered = html5lib.serialize(
        doc, tree="lxml", omit_optional_tags=False,
        quote_attr_values="always", use_best_quote_char=False,
    )
    return "\n".join(line.rstrip() for line in rendered.splitlines()) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check scores.html without writing it")
    args = parser.parse_args()
    logging.getLogger().setLevel(logging.WARNING)
    output = ROOT / "scores.html"
    page = build()
    if args.check:
        if not output.exists() or output.read_text(encoding="utf-8") != page:
            raise SystemExit("scores.html is out of date. Run uv run build_docs.py")
        print("scores.html is up to date")
    else:
        output.write_text(page, encoding="utf-8")
        print("Built scores.html")
