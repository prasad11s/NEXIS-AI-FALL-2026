"""Report agent, retrieval part (decision 24): finds the 10-K and 10-Q passages that answer a question.

Settings come from data/index/retrieval_config.json (made in notebook 05):
variant D chunks, number questions to FAISS, text questions to Hybrid (FAISS + BM25 fused with RRF),
metadata filters (fiscal_year, form, quarter), top_k 5.
New here: as_of. Only filings with filing_date on or before as_of can be returned, so a decision
made on a given day never sees a report that was filed later (no look ahead).
Questions are embedded through llm_guard.embed (spend counter, cache, hard stop).
Every passage carries a url: the filing on sec.gov, looked up from data/raw/filings/<ticker>_submissions.json
by form and filing date (step 1, Dec 7).

Answer part (decision 39, the "Ask the reports" tab): answer(question) is its own RAG pipeline.
Retrieve (search above, with "this year" read as the latest fiscal year filed), then generate a direct answer of
1 to 4 sentences that cite passages, then the critic checks every sentence; only supported sentences are shown.
If the reports don't answer, a fixed note says so (not LLM text). Every call goes through llm_guard.
"""
import json
import re
import time
from functools import lru_cache
from pathlib import Path

import faiss
import numpy as np
import pandas as pd
from rank_bm25 import BM25Okapi

from src import llm_guard
from src.agents import critic
from src.contract import AgentOutput, Claim, CriticOutput, Source

ROOT = Path(__file__).resolve().parents[2]
INDEX = ROOT / "data" / "index"
FILINGS = ROOT / "data" / "raw" / "filings"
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


@lru_cache(maxsize=None)
def filing_links(ticker="AAPL"):
    """{(form, filing_date): link to the filing on sec.gov}, from the saved SEC submissions file (no internet)."""
    path = FILINGS / f"{ticker}_submissions.json"
    if not path.exists():
        return {}
    sub = json.loads(path.read_text(encoding="utf-8"))
    cik, recent = int(sub["cik"]), sub["filings"]["recent"]
    return {(form, day): f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{doc}"
            for form, day, acc, doc in zip(recent["form"], recent["filingDate"],
                                           recent["accessionNumber"], recent["primaryDocument"])
            if form in ("10-K", "10-Q")}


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
    cols = ["chunk_id", "ticker", "form", "fiscal_year", "quarter", "section", "filing_date", "kind", "text"]
    hits = load()["part"].iloc[ids][cols].assign(filing_date=lambda d: d["filing_date"].dt.date.astype(str))
    hits["url"] = [filing_links(t).get((f, d)) for t, f, d in zip(hits["ticker"], hits["form"], hits["filing_date"])]
    return {"question": question, "as_of": str(as_of) if as_of else None, "route": r,
            "filters": filters, "passages": hits.to_dict("records")}


# ---------- answer part: the "Ask the reports" tab (decision 39) ----------
MODEL = "gpt-4.1-mini"
ANSWER_K = 6
NAMES = {"AAPL": "Apple"}
ANSWERER = """You answer a visitor's question about {company} using only passages from its 10-K and 10-Q reports.
Write 1 to 4 short sentences in plain words for a busy person who is not a finance expert.
Each sentence states facts from the passages and cites the ids of the passages it uses, exactly as written.
Copy numbers, years and quarters exactly. Never guess, predict or add outside knowledge.
Keep the filing's own verbs and tense: if a passage says products were announced or released, say announced or released.
Never describe past events as plans or future events. Call something a plan or intention only if the passage states it
as one (for example "the Company intends", "expects" or "plans").
Company reports describe what already happened and what the company says it intends; they rarely announce future products,
so a question about future plans or launches is "partly" unless the passages state such intentions.
"answered" is "yes" if the passages answer the question, "partly" if they answer only part of it or only something
close (then give the closest facts they contain), "no" if nothing in them is relevant (then no sentences).
Return JSON: {{"answered": "yes" or "partly" or "no", "sentences": [{{"text": "...", "source_ids": ["..."]}}]}}"""
NOTES = {"partly": "The reports don't fully answer this. Here is the closest thing they say:",
         "no": "{company}'s annual and quarterly reports don't answer this."}


def relative_year(question, as_of=None, ticker="AAPL"):
    """'this year', 'latest', 'current' -> the latest fiscal year filed by as_of; 'last year' -> the one before.
    None when the question has no such words (then no year filter, as before)."""
    q = question.lower()
    part = load()["part"]
    filed = part[part["ticker"] == ticker]
    if as_of is not None:
        filed = filed[filed["filing_date"] <= pd.Timestamp(as_of)]
    if filed.empty:
        return None
    latest = int(filed["fiscal_year"].max())
    if re.search(r"\b(last|previous|prior) (fiscal )?year\b", q):
        return latest - 1
    if re.search(r"\b(this|current|latest|most recent|recent) (fiscal )?(year|quarter|report|filing)s?\b", q):
        return latest
    return None


def _label(p):
    return f"{p['form']} FY{p['fiscal_year']}" + (f" Q{p['quarter']}" if p["quarter"] else "") + f", {p['section']}"


def answer(question, as_of=None, ticker="AAPL"):
    """Direct, fact checked answer from the reports. Returns a dict the app shows; never raises."""
    t = time.perf_counter()
    company = NAMES.get(ticker, ticker)
    out = {"question": question, "company": company, "filters": {}, "answered": "no", "sentences": [],
           "removed": 0, "error": None, "note": ""}
    try:
        filters = parse_filters(question)
        if "fiscal_year" not in filters:
            fy = relative_year(question, as_of, ticker)
            if fy:
                filters["fiscal_year"] = fy
        out["filters"] = dict(filters)
        hits = search(question, as_of=as_of, filters={**filters, "ticker": ticker}, k=ANSWER_K)
        sources = [Source(source_id=f"report:{p['chunk_id']}", agent="report", title=_label(p),
                          text=p["text"][:critic.SOURCE_CHARS], date=p["filing_date"], url=p.get("url"))
                   for p in hits["passages"]]
        if sources:
            material = "\n\n".join(f"[{s.source_id}] {s.title}, {s.date}: {s.text}" for s in sources)
            text = llm_guard.chat(MODEL, [{"role": "system", "content": ANSWERER.format(company=company)},
                                          {"role": "user", "content": f"Question: {question}\n\nPassages:\n{material}"}],
                                  temperature=0, response_format={"type": "json_object"})
            reply = json.loads(text)
            answered = reply.get("answered") if reply.get("answered") in ("yes", "partly", "no") else "partly"
            valid = {s.source_id for s in sources}

            def fix(sid):  # the LLM sometimes drops the "report:" part of an id
                sid = str(sid).strip().strip("[]")
                return sid if sid in valid else f"report:{sid}" if f"report:{sid}" in valid else sid

            claims = [Claim(claim_id=f"A{i}", agent="report", text=x["text"],
                            source_ids=[fix(i_) for i_ in x.get("source_ids") or []] or ["none"])
                      for i, x in enumerate(reply.get("sentences", [])[:4], start=1) if x.get("text")]
            check = (critic.check([AgentOutput(agent="report", ticker=ticker, as_of=str(as_of), claims=claims,
                                               sources=sources)]) if claims else CriticOutput())
            ok = {v.claim_id for v in check.verdicts if v.supported}
            src = {s.source_id: s for s in sources}
            out["sentences"] = [{"text": c.text,
                                 "sources": [{"title": src[i_].title, "date": src[i_].date, "url": src[i_].url}
                                             for i_ in c.source_ids if i_ in src]}
                                for c in claims if c.claim_id in ok]
            out["removed"] = len(claims) - len(out["sentences"])
            out["error"] = check.error
            out["answered"] = answered if out["sentences"] else "no"
    except Exception as e:   # offline miss, spend stop, API or JSON error: show a message, never crash the app
        out["error"] = f"{type(e).__name__}: {e}"
    failed = out["error"] and not out["sentences"]   # a failure is not the same as "the reports don't say"
    out["note"] = "" if failed else NOTES.get(out["answered"], "").format(company=company)
    out["seconds"] = round(time.perf_counter() - t, 2)
    return out
