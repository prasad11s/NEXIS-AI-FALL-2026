"""Report agent, retrieval part (decision 24): finds the 10-K and 10-Q passages that answer a question.

Settings come from data/index/retrieval_config.json (made in notebook 05):
variant D chunks, number questions to FAISS, text questions to Hybrid (FAISS + BM25 fused with RRF),
metadata filters (fiscal_year, form, quarter), top_k 5.
New here: as_of. Only filings with filing_date on or before as_of can be returned, so a decision
made on a given day never sees a report that was filed later (no look ahead).
Questions are embedded through llm_guard.embed (spend counter, cache, hard stop).
"""
import json
import re
from pathlib import Path

import faiss
import numpy as np
import pandas as pd
from rank_bm25 import BM25Okapi

from src import llm_guard

ROOT = Path(__file__).resolve().parents[2]
INDEX = ROOT / "data" / "index"
CFG = json.loads((INDEX / "retrieval_config.json").read_text())
NUMBER_STARTS = ("what was", "what were", "how much")
_store = {}  # loaded once, then reused


def load():
    """Load chunks, the FAISS index and BM25 for the configured variant (only the first time)."""
    if not _store:
        v = CFG["variant"]
        chunks = pd.read_parquet(INDEX / "chunks.parquet")
        part = chunks[chunks["variant"] == v].reset_index(drop=True)  # same row order as the index
        part["filing_date"] = pd.to_datetime(part["filing_date"])
        index = faiss.read_index(str(INDEX / f"faiss_{v}.index"))
        if index.ntotal != len(part):
            raise ValueError(f"faiss_{v}.index has {index.ntotal} vectors but there are {len(part)} chunks")
        _store.update(part=part, index=index, bm25=BM25Okapi([tokenize(t) for t in part["text"]]))
    return _store


def tokenize(text):
    return re.findall(r"\d[\d,]*(?:\.\d+)?|[a-z]+", text.lower())


def route(question):
    """'number' questions go to FAISS, 'text' questions to Hybrid (rule from notebook 05)."""
    return "number" if question.lower().strip().startswith(NUMBER_STARTS) else "text"


def parse_filters(question):
    q = question.lower()
    f = {}
    year = re.search(r"\b(20\d\d)\b", q)
    if year:
        f["fiscal_year"] = int(year.group(1))
    qtr = re.search(r"\b(first|second|third)\s+quarter\b", q)
    if qtr:
        f["form"] = "10-Q"
        f["quarter"] = {"first": 1, "second": 2, "third": 3}[qtr.group(1)]
    return f


def allowed(filters, as_of=None):
    """True for chunks that pass every filter and were filed on or before as_of."""
    part = load()["part"]
    ok = np.ones(len(part), dtype=bool)
    for key, val in filters.items():
        ok &= (part[key] == val).to_numpy()
    if as_of is not None:
        ok &= (part["filing_date"] <= pd.Timestamp(as_of)).to_numpy()
    return ok


def faiss_ids(question, ok, n=20):
    s = load()
    q = np.array(llm_guard.embed([question]), dtype="float32")
    faiss.normalize_L2(q)
    ids = s["index"].search(q, s["index"].ntotal)[1][0]
    return ids[ok[ids]][:n].tolist()


def bm25_ids(question, ok, n=20):
    ids = np.argsort(-load()["bm25"].get_scores(tokenize(question)))
    return ids[ok[ids]][:n].tolist()


def hybrid_ids(question, ok, n=20, c=60):
    points = {}
    for ids in (faiss_ids(question, ok, n), bm25_ids(question, ok, n)):
        for rank, i in enumerate(ids, start=1):
            points[i] = points.get(i, 0) + 1 / (c + rank)
    return sorted(points, key=points.get, reverse=True)


METHODS = {"faiss_ids": faiss_ids, "bm25_ids": bm25_ids, "hybrid_ids": hybrid_ids}


def search(question, as_of=None, filters=None, k=None):
    """Top k chunks for a question. filters: dict like {"fiscal_year": 2026}; parsed from the question if None.
    Returns a dict with the route, filters used and a list of passages with their source."""
    k = k or CFG["top_k"]
    filters = parse_filters(question) if filters is None else filters
    r = route(question)
    ok = allowed(filters, as_of)
    ids = METHODS[CFG["routes"][r]](question, ok)[:k] if ok.any() else []
    cols = ["chunk_id", "form", "fiscal_year", "quarter", "section", "filing_date", "kind", "text"]
    hits = load()["part"].iloc[ids][cols].assign(filing_date=lambda d: d["filing_date"].dt.date.astype(str))
    return {"question": question, "as_of": str(as_of) if as_of else None, "route": r,
            "filters": filters, "passages": hits.to_dict("records")}
