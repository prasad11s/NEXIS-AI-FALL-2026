"""Aggregator (decision 28, the agreement rule): BUY, SELL or HOLD by a fixed rule in code, then a short
LLM explanation that may cite only claims the critic supported.

BUY needs all four:  prob_up >= 0.55, recent news mean sentiment > +0.05, every claim supported, not a high risk day.
SELL is the mirror:  prob_up <= 0.45, recent news mean sentiment < -0.05, every claim supported, not a high risk day.
(The +-0.05 neutral zone is decision 30, added on Dec 6 after the first replay counts were seen.)
Anything else is HOLD, and every failed condition is listed as a reason.
The numbers were fixed before any replay and are not tuned for accuracy afterward.
"""
import re

from src import llm_guard
from src.contract import AgentOutput, CriticOutput, Decision

MODEL = "gpt-4.1-mini"
UP, DOWN = 0.55, 0.45
NEUTRAL = 0.05  # decision 30: news mean sentiment between -0.05 and +0.05 has no lean

SYSTEM = """You explain a stock research decision to a poster visitor who is not an expert.
Write 2 to 4 short plain sentences that say why the decision is what it is, using only the reasons and claims given.
Put a claim id in square brackets, like [M1], only right after a sentence that states what that claim says.
Never cite a claim when you talk about the reasons or about rejected claims.
Do not add facts, predictions or advice.
End with: NEXIS is a research demo, not financial advice."""


def rule(market: AgentOutput, news: AgentOutput, critic: CriticOutput):
    """The decision 28 rule. Returns (action, reasons, checks)."""
    prob = market.data.get("direction", {}).get("prob_up") if not market.error else None
    risk = market.data.get("range", {}).get("high_risk") if not market.error else None
    share = market.data.get("range", {}).get("share_of_past_year_below")
    sent = news.data.get("signal", {}).get("window", {}).get("mean_sentiment") if not news.error else None

    direction = None if prob is None else "up" if prob >= UP else "down" if prob <= DOWN else None
    news_lean = None if sent is None else "up" if sent > NEUTRAL else "down" if sent < -NEUTRAL else None
    checks = {"prob_up": prob, "direction": direction, "news_mean_sentiment": sent, "news_lean": news_lean,
              "critic_all_supported": critic.all_supported, "high_risk": risk}

    reasons = []
    if market.error:
        reasons.append(f"market agent failed ({market.error})")
    elif direction is None:
        reasons.append(f"direction model unsure (chance of up {prob:.0%}; BUY needs {UP:.0%} or more, SELL {DOWN:.0%} or less)")
    if direction and news_lean != direction:
        if sent is None:
            reasons.append("no recent news to confirm the direction")
        elif news_lean is None:
            reasons.append(f"news is neutral (mean sentiment {sent}, needs beyond +-{NEUTRAL})")
        else:
            reasons.append(f"news does not agree (mean sentiment {sent}, direction {direction})")
    if critic.error:
        reasons.append(f"critic could not run ({critic.error})")
    for v in critic.verdicts:
        if not v.supported:
            reasons.append(f"critic rejected claim {v.claim_id}: {v.reason}")
    if risk:
        reasons.append(f"high risk day (expected range above {share:.0%} of the past year)")
    elif risk is None and not market.error:
        reasons.append("risk level unknown")

    if not reasons and direction in ("up", "down"):
        action = "BUY" if direction == "up" else "SELL"
        reasons = [f"all four checks agree: direction {direction}, news {news_lean}, every claim supported, normal risk"]
    else:
        action = "HOLD"
    return action, reasons, checks


def _explain_messages(action, reasons, outputs: list[AgentOutput], critic: CriticOutput):
    """The prompt for the explanation, plus the ids of claims the critic supported."""
    ok = {v.claim_id for v in critic.verdicts if v.supported}
    claims = [c for o in outputs for c in o.claims if c.claim_id in ok]
    lines = "\n".join(f"[{c.claim_id}] {c.text}" for c in claims) or "(no supported claims)"
    user = f"Decision: {action}\nReasons:\n- " + "\n- ".join(reasons) + f"\n\nSupported claims:\n{lines}"
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}], ok


def finish_explanation(text, ok):
    """Removes any citation the critic did not support and tidies spaces. Returns (text, cited_ids)."""
    cited = [i for i in dict.fromkeys(re.findall(r"\[([A-Z]\d+)\]", text))]
    for bad in [i for i in cited if i not in ok]:   # never show a citation the critic did not support
        text = text.replace(f"[{bad}]", "")
    text = re.sub(r"\s+([.,;])", r"\1", re.sub(r" {2,}", " ", text)).strip()
    return text, [i for i in cited if i in ok]


def fallback_text(action, reasons, error):
    return f"{action}: " + "; ".join(reasons) + f" (explanation unavailable: {type(error).__name__})"


def explain(action, reasons, outputs: list[AgentOutput], critic: CriticOutput):
    """Short explanation citing supported claims only. Returns (text, cited_ids)."""
    messages, ok = _explain_messages(action, reasons, outputs, critic)
    try:
        text = llm_guard.chat(MODEL, messages, max_tokens=220, temperature=0)
    except Exception as e:
        text = fallback_text(action, reasons, e)
    return finish_explanation(text, ok)


def explain_stream(action, reasons, outputs: list[AgentOutput], critic: CriticOutput):
    """Same prompt and cache as explain(), but yields the text in pieces (the app shows it as it is written).
    Returns nothing; the caller joins the pieces and calls finish_explanation with explain_ok()."""
    messages, _ = _explain_messages(action, reasons, outputs, critic)
    yield from llm_guard.chat_stream(MODEL, messages, max_tokens=220, temperature=0)


def explain_ok(critic: CriticOutput):
    return {v.claim_id for v in critic.verdicts if v.supported}


def decide(ticker, as_of, outputs: dict, critic: CriticOutput, timings=None, with_explanation=True) -> Decision:
    """The rule decides (instant). with_explanation=False skips the LLM text (replays, and the app streams it)."""
    action, reasons, checks = rule(outputs["market"], outputs["news"], critic)
    text, cited = explain(action, reasons, list(outputs.values()), critic) if with_explanation else ("", [])
    return Decision(ticker=ticker, as_of=as_of, action=action, reasons=reasons, checks=checks,
                    explanation=text, cited_claims=cited, timings=timings or {})
