"""Build the sports-science retrieval corpus from PubMed (NCBI E-utilities, free, stdlib only).

Writes data/papers/papers.jsonl (one record per paper with an abstract). Records keep PMID/DOI/journal/year so every
citation is verifiable. Abstracts are publisher-copyrighted metadata: they are NOT committed to git; rerun this script.
Usage: python scripts/build_corpus.py [--per-topic 40]
"""
import json
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
TOPICS = {
    "hamstring": "hamstring injury prevention eccentric strength athletes",
    "acl": "anterior cruciate ligament injury prevention athletes",
    "load": "training load monitoring injury risk team sport acute chronic workload ratio",
    "lacrosse": "lacrosse injury epidemiology players",
    "football": "american football collegiate players injury epidemiology",
    "rtp": "return to play after injury athletes criteria",
    "strength": "resistance training strength power performance athletes",
    "sleep": "sleep recovery performance athletes",
    "concussion": "sport-related concussion collegiate athletes",
    "heat": "exertional heat illness football players",
    "gps": "GPS wearable monitoring external load team sport",
    "vbt": "velocity-based resistance training",
    "plyo": "plyometric training sprint jump performance",
    "nutrition": "sports nutrition recovery athletes protein",
    "ml": "machine learning injury prediction athletes",
    "sprint": "sprint speed acceleration training team sport",
}


def get(url, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "apollo-data785-research/0.1"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except Exception:
            time.sleep(2 * (i + 1))
    raise RuntimeError("fetch failed: " + url)


def search(term, n):
    q = urllib.parse.urlencode({"db": "pubmed", "term": term + " AND hasabstract AND 2010:2026[dp]", "retmax": n,
                                "retmode": "json", "sort": "relevance", "tool": "apollo-data785"})
    return json.loads(get(BASE + "esearch.fcgi?" + q))["esearchresult"]["idlist"]


def fetch(ids):
    q = urllib.parse.urlencode({"db": "pubmed", "id": ",".join(ids), "retmode": "xml", "tool": "apollo-data785"})
    root = ET.fromstring(get(BASE + "efetch.fcgi?" + q))
    out = []
    for art in root.iter("PubmedArticle"):
        pmid = art.findtext(".//PMID")
        title = "".join(art.find(".//ArticleTitle").itertext()).strip() if art.find(".//ArticleTitle") is not None else ""
        parts = []
        for a in art.findall(".//Abstract/AbstractText"):
            label = a.get("Label")
            txt = "".join(a.itertext()).strip()
            parts.append(f"{label}: {txt}" if label else txt)
        abstract = " ".join(parts)
        if not (title and abstract):
            continue
        year = art.findtext(".//JournalIssue/PubDate/Year") or (art.findtext(".//JournalIssue/PubDate/MedlineDate") or "")[:4]
        doi = next((e.text for e in art.findall(".//ArticleId") if e.get("IdType") == "doi"), None)
        out.append({"id": f"PMID-{pmid}", "pmid": pmid, "title": title, "abstract": abstract, "journal": art.findtext(".//Journal/Title"),
                    "year": year, "doi": doi, "source": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"})
    return out


def main():
    per = int(sys.argv[sys.argv.index("--per-topic") + 1]) if "--per-topic" in sys.argv else 40
    seen, records, topic_of = set(), [], {}
    for key, term in TOPICS.items():
        ids = [i for i in search(term, per) if i not in seen]
        time.sleep(0.4)
        for i in range(0, len(ids), 50):
            for r in fetch(ids[i:i + 50]):
                if r["pmid"] not in seen:
                    seen.add(r["pmid"]); r["topic"] = key; records.append(r)
            time.sleep(0.4)
        print(key, len(ids), "->", len(records), flush=True)
    out = ROOT / "data" / "papers"
    out.mkdir(parents=True, exist_ok=True)
    (out / "papers.jsonl").write_text("\n".join(json.dumps(r) for r in records) + "\n")
    print("wrote", len(records), "papers")


if __name__ == "__main__":
    main()
