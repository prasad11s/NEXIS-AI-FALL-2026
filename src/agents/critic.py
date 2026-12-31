"""Critic agent (decision 11): checks every claim against the sources it cites.

Two layers:
1. Rule check (free, instant): a claim that cites a source id that does not exist is rejected.
2. LLM check (one call for all claims, through llm_guard): is every fact in the claim stated in its cited sources?
The critic sees only the cited text, never the rest of the evidence, so it judges support, not truth in general.
Dec 7 (decision 40, before the notebook 08 evaluation): a change of tense or certainty and added interpretation
count as not supported (found when 'announced' products came back as 'plans to launch').
If the LLM answer is broken, every remaining claim is marked unsupported (fail safe: the decision becomes HOLD).
"""
import json

from src import llm_guard
from src.contract import AgentOutput, CriticOutput, Verdict

MODEL = "gpt-4.1-mini"
SOURCE_CHARS = 2500  # same cut as the claim writers use, so the critic sees what the writer saw

SYSTEM = """You are a strict fact checker for a stock research dashboard.
For each claim, decide whether its cited sources support it.
Supported means every fact in the claim (numbers, years, quarters, direction of change, who did what) is stated in,
or directly computable from, the cited sources.
Not supported: a wrong number or year, a fact that is not in the cited sources, an exaggeration, or a reversed meaning.
Also not supported: a change of tense or certainty (something the sources say was announced, released or reported
described as planned or upcoming; "may" turned into "will"; or the reverse), and added interpretation or judgement that
the sources do not state or directly imply (for example "highlighting its market dominance").
Judge only against the cited sources, never your own knowledge.
Return JSON: {"verdicts": [{"claim_id": "...", "supported": true or false, "reason": "under 15 words"}]}
with exactly one verdict per claim."""


def _prompt(claims, sources):
    parts = []
    for c in claims:
        cited = "\n".join(f"[{sid}] {sources[sid].title}, {sources[sid].date}: {sources[sid].text[:SOURCE_CHARS]}"
                          for sid in c.source_ids)
        parts.append(f"Claim {c.claim_id}: {c.text}\nCited sources:\n{cited}")
    return "\n\n".join(parts)


def check(outputs: list[AgentOutput]) -> CriticOutput:
    sources = {s.source_id: s for o in outputs for s in o.sources}
    claims = [c for o in outputs for c in o.claims]
    verdicts = {}
    for c in claims:
        missing = [sid for sid in c.source_ids if sid not in sources]
        if missing:
            verdicts[c.claim_id] = Verdict(claim_id=c.claim_id, supported=False,
                                           reason=f"cites a source that does not exist: {missing[0]}")
    to_check = [c for c in claims if c.claim_id not in verdicts]
    error = None
    if to_check:
        try:
            text = llm_guard.chat(MODEL, [{"role": "system", "content": SYSTEM},
                                          {"role": "user", "content": _prompt(to_check, sources)}],
                                  temperature=0, response_format={"type": "json_object"})
            for v in json.loads(text)["verdicts"]:
                v = Verdict(**v)
                if v.claim_id in {c.claim_id for c in to_check}:
                    verdicts[v.claim_id] = v
        except Exception as e:  # broken JSON, API error or spend stop: fail safe
            error = f"{type(e).__name__}: {e}"
    for c in to_check:
        verdicts.setdefault(c.claim_id, Verdict(claim_id=c.claim_id, supported=False,
                                                reason="critic gave no verdict"))
    ordered = [verdicts[c.claim_id] for c in claims]
    return CriticOutput(verdicts=ordered, all_supported=bool(ordered) and all(v.supported for v in ordered),
                        error=error)
