"""NEXIS Streamlit app (decisions 10, 17, 31).

Start it from the project folder in PowerShell:
    .venv\\Scripts\\activate
    streamlit run src/app.py

Pick a company. Buy, sell or hold gives the signal; Ask the reports answers questions from the 10-K and 10-Q.
The three agents run at the same time, the critic checks each agent's claims, a fixed rule decides,
and the explanation is written last. Every step appears on screen as soon as it finishes.
Step 1 (Dec 7): price chart with 1M to 1Y buttons, a read link on every headline, a link to the
SEC filing behind every report answer.
Decision 39 (Dec 7): two views. "Buy, sell or hold" runs the agents (no question). "Ask the reports" is its own
RAG pipeline (report_agent.answer): direct answer, every sentence fact checked, with links to the filings.
Decisions 41 and 42 (Dec 7): a third view, "For you" (the advisor): the visitor's position, the evidence read for
their horizon, and what fits their goal by a fixed rule table (src/advisor.py).
"""
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from datetime import time as dtime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import altair as alt
import pandas as pd
import streamlit as st

from src import advisor, graph, llm_guard
from src.agents import market_agent, report_agent
from src.questions import BIG_QUESTIONS, EXAMPLES

st.set_page_config(page_title="NEXIS", layout="wide", initial_sidebar_state="collapsed")
# Syracuse colors on the main button even if the browser kept an old theme choice
st.markdown("""<style>
button[kind^="primary"], [data-testid^="stBaseButton-primary"] {background-color:#F76900 !important;
  border-color:#F76900 !important; color:#FFFFFF !important;}
button[kind^="primary"]:hover, [data-testid^="stBaseButton-primary"]:hover {background-color:#D74100 !important;
  border-color:#D74100 !important;}
</style>""", unsafe_allow_html=True)

NAVY, ORANGE = "#000E54", "#F76900"                       # Syracuse University blue and orange
COLORS = {"BUY": "#1a7f37", "SELL": "#cf222e", "HOLD": NAVY}  # HOLD is neutral navy, not orange
TITLES = {"market": "Market agent", "news": "News agent", "report": "Report agent"}
SHORT = {"market": "Prices", "news": "News", "report": "Reports"}
COMPANIES = {"Apple (AAPL)": "AAPL"}                      # grows when the 10 companies are added
ET = "US/Eastern"
CLOUD = os.getenv("NEXIS_CLOUD", "0") == "1"   # public deploy: stored answers only, no presenter settings, no spend lines
if CLOUD:
    llm_guard.OFFLINE = True
PERIODS = {"1M": 1, "2M": 2, "3M": 3, "6M": 6, "1Y": 12}  # chart buttons, in calendar months
HONEST = ("Not financial advice. In our tests the price model was right about as often as a coin flip, "
          "so NEXIS says HOLD unless every piece of evidence agrees.")


def current_moment():
    """The moment the answers are for. Locally it is the clock. In the cloud it is the moment the daily job
    prepared (data/latest_moment.json), because only that moment has stored answers."""
    if CLOUD:
        return pd.Timestamp(graph.latest_moment()).tz_localize(ET)
    return pd.Timestamp.now(tz=ET)


@st.cache_data(ttl=120, show_spinner=False)
def live_price(ticker):
    """Latest trade price from Yahoo, for context only (never used in the signal). None if Yahoo does not answer."""
    try:
        import yfinance as yf
        p = float(yf.Ticker(ticker).fast_info["last_price"])
        return round(p, 2) if p == p and p > 0 else None
    except Exception:
        return None


def signal_line(state):
    """'Signal for Monday, Dec 7, made with the Dec 4 close and news up to 2026-12-04 15:30 ET.'"""
    m, n = state["outputs"]["market"], state["outputs"]["news"]
    if m.error:
        return ""
    news = "" if n.error or not n.data.get("latest_article") else f" and news up to {n.data['latest_article']} ET"
    return (f"Signal for {nice_day(m.data['predicts_for'])}, made with the {nice_day(m.data['close_date'])} close"
            f"{news}.")


def md(text):
    """Streamlit reads $...$ as math; escape dollar signs in our text."""
    return str(text).replace("$", "\\$")


@st.cache_resource(show_spinner="Getting NEXIS ready (prices, news, reports and models)...")
def boot():
    t = time.perf_counter()
    graph.warm_up()
    return round(time.perf_counter() - t, 1)


def nice_day(iso):
    ts = pd.Timestamp(iso)
    return f"{ts:%A}, {ts:%b} {ts.day}"


def price_window(closes, label):
    """Closes from the last stored day back the chosen number of months (for the chart)."""
    end = closes["date"].max()
    return closes[closes["date"] >= end - pd.DateOffset(months=PERIODS[label])].reset_index(drop=True)


def change_text(win, label):
    """'Up 4.2% over 3 months' from the first and last close in the window."""
    pct = (win["close"].iloc[-1] / win["close"].iloc[0] - 1) * 100
    months = PERIODS[label]
    span = "1 year" if months == 12 else f"{months} month" + ("s" if months > 1 else "")
    return f"{'Up' if pct >= 0 else 'Down'} {abs(pct):.1f}% over {span}"


def price_chart(ticker, company):
    """Share price line with period buttons. Orange line so it shows in light and dark mode."""
    d = market_agent.load()[ticker][["date", "close"]].dropna()
    pick = st.segmented_control("Period", list(PERIODS), default="3M", key="period",
                                label_visibility="collapsed") or "3M"   # clicking the chosen button again clears it
    win = price_window(d, pick)
    last = win.iloc[-1]
    st.markdown(f"**{company.split(' (')[0]} share price** · {change_text(win, pick)} · "
                f"last close \\${last['close']:.2f} on {nice_day(last['date'])}")
    live = live_price(ticker)
    if live is not None:
        st.caption(f"Live price \\${live:.2f} from Yahoo (a few minutes delayed). Shown for context only, "
                   "not used in the signal.")
    chart = (alt.Chart(win).mark_line(color=ORANGE, strokeWidth=2.5)
             .encode(x=alt.X("date:T", title=None, axis=alt.Axis(format="%b %d")),
                     y=alt.Y("close:Q", title="Price (USD)", scale=alt.Scale(zero=False)),
                     tooltip=[alt.Tooltip("date:T", title="Day", format="%a %b %d, %Y"),
                              alt.Tooltip("close:Q", title="Close (USD)", format=".2f")])
             .properties(height=260))
    st.altair_chart(chart)


def headlines_block(state, n=3):
    """The newest headlines behind the news score, each with a link to read it."""
    news = state["outputs"]["news"]
    arts = [] if news.error else news.data.get("articles", [])[:n]
    if not arts:
        return ""
    lines = []
    for a in arts:
        link = f" [read]({a['url']})" if a.get("url") else ""
        lines.append(f"* {md(a['headline'])}  \n  <span style='font-size:0.8rem;opacity:0.7'>"
                     f"{md(a['source'])}, {a['published_et']} ET</span>{link}")
    return "**Latest news NEXIS read:**\n\n" + "\n".join(lines)


def latest_finished_session(now):
    """Last NYSE trading day whose 4 pm close is before now (weekends and holidays skipped)."""
    try:
        import pandas_market_calendars as mcal
        days = mcal.get_calendar("NYSE").valid_days(start_date=(now - pd.Timedelta(days=10)).date(), end_date=now.date())
        days = [pd.Timestamp(d).tz_localize(None).normalize() for d in days]
    except Exception:
        days = list(pd.bdate_range(now.date() - pd.Timedelta(days=10), now.date()))
    done = [d for d in days if (d + pd.Timedelta(hours=16)).tz_localize(ET) <= now]
    return done[-1] if done else None


# ---------- the Ask the reports view ----------
SMALL = "<span style='font-size:0.8rem;opacity:0.7'>"


def qa_block(res):
    """One answer from report_agent.answer: fixed note, checked sentences with their filings, what was removed."""
    err = res.get("error") or ""
    if err and not res["sentences"]:
        if "offline" in err.lower():
            body = "Offline mode: this question was not asked before, so there is no stored answer."
        elif "SpendLimit" in err:
            body = "The OpenAI spending cap is reached, so new questions can't be answered."
        else:
            body = "NEXIS could not answer right now. Please try again."
        return f"**Q: {md(res['question'])}**\n\n{body}"
    lines = [f"**Q: {md(res['question'])}**"]
    if res["note"]:
        lines.append(md(res["note"]))
    for x in res["sentences"]:
        where = ", ".join(dict.fromkeys(f"{s['title'].split(',')[0]} filed {s['date']}" for s in x["sources"]))
        links = " · ".join(dict.fromkeys(f"[read the {s['title'].split()[0]}]({s['url']})" for s in x["sources"] if s["url"]))
        lines.append(f"* {md(x['text'])}  \n  {SMALL}✅ checked against {md(where)}</span> {links}")
    n = res["removed"]
    if n:
        lines.append(f"{SMALL}{n} sentence{'s' if n > 1 else ''} removed because {'they' if n > 1 else 'it'} "
                     f"failed the fact check.</span>")
    fy = res["filters"].get("fiscal_year")
    lines.append(f"{SMALL}Searched {'fiscal ' + str(fy) if fy else 'all stored'} reports in {res['seconds']} s. "
                 "Answers come only from the company's 10-K and 10-Q reports, and every sentence is checked "
                 "against the passage it cites.</span>")
    return "\n\n".join(lines)


# ---------- the For you view (advisor) ----------
ARROW = {"up": "⬆️", "down": "⬇️", "flat": "➖", None: "❔"}
LEAN_WORDS = {"positive": "mostly positive", "mixed": "mixed", "negative": "mostly negative"}


def money(x):
    return f"\\${x:,.2f}"


def bn(x):
    return f"\\${x / 1e9:,.1f} bn"


def advisor_name(ticker):
    return next((k.split(" (")[0] for k, v in COMPANIES.items() if v == ticker), ticker)


def run_advisor(ticker, horizon, owns, paid, since, goal, target, limit, first):
    """Signal, position and (long horizon) the bigger picture, run at the same time. Returns one dict."""
    now = current_moment()
    as_of = now.strftime("%Y-%m-%d %H:%M")
    long_view = horizon == "Months or years"
    before, t0 = llm_guard.total_spend(), time.perf_counter()
    res = {"horizon": horizon, "owns": owns, "goal": goal, "long": long_view, "error": None, "qa": [],
           "company": advisor_name(ticker)}
    with ThreadPoolExecutor(max_workers=3) as ex:
        sig = ex.submit(graph.run, as_of, None, ticker, True, False)       # explain=False: the rule only
        qas = [ex.submit(report_agent.answer, q, now.tz_localize(None), ticker) for q in BIG_QUESTIONS] if long_view else []
        res["position"] = advisor.position(ticker, paid, since, as_of) if owns else None
        res["history"] = advisor.return_range(ticker, as_of, 252 if long_view else 21)
        res["picture"] = advisor.bigger_picture(ticker, as_of) if long_view else None
        try:
            state = sig.result()
            res["action"], res["state"] = state["decision"].action, state
        except Exception as e:
            res["action"], res["state"], res["error"] = "HOLD", None, f"{type(e).__name__}: {e}"
        res["signal_s"] = round(time.perf_counter() - t0, 1)
        res["qa"] = [f.result() for f in qas]
    res["total_s"] = round(time.perf_counter() - t0, 1)
    res["lean"] = res["picture"]["lean"] if long_view else advisor.signal_lean(res["action"])
    gain = res["position"]["gain_pct"] if owns else None
    res["fits"] = advisor.fits(goal, res["lean"], owns, gain, target, limit, first == "Yes")
    res["target"], res["limit"] = target, limit
    out = res["state"]["outputs"] if res["state"] is not None else {}
    m, n = out.get("market"), out.get("news")
    res["snapshot"] = (advisor.snapshot(ticker, as_of, m.data if m is not None and not m.error else None,
                                        n.data if n is not None and not n.error else None)
                       if (not owns or not long_view) else None)
    res["cost"] = llm_guard.total_spend() - before
    return res


def position_md(p):
    up = "up" if p["gain_pct"] >= 0 else "down"
    y = p["years"]
    span = f"{y:.1f} years" if y >= 1 else f"{y * 12:.0f} months" if y * 12 >= 1 else f"{y * 365.25:.0f} days"
    per_year = (f" ({p['per_year_pct']:.1f}% a year)" if p["per_year_pct"] is not None
                else " (held under a year, so no per year figure)")
    return (f"**Your position.** Latest price {money(p['price'])} ({nice_day(p['date'])}). You paid {money(p['paid'])} "
            f"on {pd.Timestamp(p['since']):%b %d, %Y}: **{up} {abs(p['gain_pct']):.1f}%** in {span}{per_year}.  \n"
            f"Over the same time a safe bond (about {advisor.BENCHMARKS['safe_bond']:.0%} a year) would have paid about "
            f"{p['bond_same_time_pct']:.1f}%, and the market average (about {advisor.BENCHMARKS['market_avg']:.0%} a year) "
            f"about {p['market_same_time_pct']:.1f}%.  \n"
            f"The price is {p['below_high_pct']:.1f}% below its past year high of {money(p['year_high'])} "
            f"({nice_day(p['year_high_date'])}).")


def snapshot_md(s):
    def pct(x, what):
        return f"{'up' if x >= 0 else 'down'} {abs(x):.1f}% over {what}" if x is not None else f"no data for {what}"

    lines = [f"**Today's snapshot.** Last close {money(s['close'])} ({nice_day(s['date'])}): "
             f"{pct(s['chg_5d_pct'], 'the last 5 trading days')}, {pct(s['chg_1m_pct'], 'the last month')}, "
             f"{s['below_high_pct']:.1f}% below the past year high."]
    parts = []
    if s["news_3d"]:
        parts.append(f"{s['news_3d']['mean']:+.3f} over the last 3 trading days ({s['news_3d']['n']} articles)")
    if s["news_30d"]:
        parts.append(f"{s['news_30d']['mean']:+.3f} over the last 30 days ({s['news_30d']['n']} articles)")
    if parts:
        lines.append(f"News mood: {', '.join(parts)}; between -{advisor.NEUTRAL} and +{advisor.NEUTRAL} counts as neutral.")
    r = s["range"]
    if r:
        jumpy = " The day ahead looks unusually jumpy." if r["high_risk"] else ""
        lines.append(f"{nice_day(r['day'])}: a normal day's range is about {money(r['low'])} to {money(r['high'])} "
                     f"(about {r['pct']:.1f}% from high to low; in our tests this estimate was off by about a third "
                     f"on a typical day).{jumpy}")
        lines.append(f"**A price to watch:** if you'd rather pay less, a limit order near {money(r['low'])} (the lower "
                     f"end of that range) fills only if the price dips that far, and it may not.")
    lines.append("NEXIS can't tell whether the price will rise or fall next week: in our tests the direction model "
                 "was right about as often as a coin flip.")
    return "  \n".join(lines)


def history_md(h, company):
    if not h:
        return ""
    span = "1 year" if h["days"] >= 252 else "1 month"
    return (f"**What history shows (not a forecast).** Since {h['since']}, holding {company} for {span}, starting on any "
            f"day, changed the price by between {h['worst_pct']:+.1f}% and {h['best_pct']:+.1f}%, with a middle value of "
            f"{h['median_pct']:+.1f}%. It was up in {h['share_up_pct']}% of those periods.  \n"
            f"{SMALL}Price change only, dividends not included. The periods overlap, and the past does not promise the "
            f"future.</span>")


def evidence_md(res, ticker):
    action = res["action"]
    if not res["long"]:
        line = f"**The evidence for days or weeks: the next day signal is {action}** ({res['lean']})."
        if res["state"] is not None:
            line += "  \n" + md(plain_reasons(res["state"]["decision"], res["state"]["outputs"])[0])
        return line + "  \nSee *Buy, sell or hold* for every check behind it."
    links = report_agent.filing_links(ticker)
    out = [f"**The evidence for months or years: {LEAN_WORDS[res['lean']]}** "
           f"(at least 2 of these 3 must point the same way, with none against)."]
    for c in res["picture"]["checks"]:
        if c["direction"] is None:
            out.append(f"* {ARROW[None]} {c['name']}: {c['text']}")
        elif c["name"] == "News mood":
            out.append(f"* {ARROW[c['direction']]} News mood, last 30 days: {c['mean']:+.3f} on a -1 to +1 scale across "
                       f"{c['n']} articles ({c['from']} to {c['to']}); beyond ±{advisor.NEUTRAL} counts.")
        else:
            url = links.get((c["form"], c["filed"]))
            link = f" [read the 10-K]({url})" if url else ""
            out.append(f"* {ARROW[c['direction']]} {c['name']}: {c['direction']} {abs(c['change_pct']):.1f}% in fiscal "
                       f"{c['fiscal_year']} vs the year before ({bn(c['latest'])} vs {bn(c['previous'])}, 10-K filed "
                       f"{c['filed']}).{link}")
    out.append(f"\nFor a trade tomorrow, NEXIS says **{action}**. Your months or years plan uses the three checks "
               f"above instead.")
    return "\n".join(out)


def fits_html(res):
    main, rest = res["fits"][0], res["fits"][1:]
    more = "".join(f"<div style='font-size:0.95rem;color:#000E54;margin-top:4px'>{md(t)}</div>" for _, t in rest)
    return (f"<div style='border:1px solid #DDE2F0;border-left:10px solid {ORANGE};padding:12px 20px;"
            f"background:#FFFFFF;color:#000E54;border-radius:6px'>"
            f"<div style='font-size:0.95rem;color:#4A5480'>What fits your goal ({md(res['goal'].lower())}, "
            f"{res['horizon'].lower()})</div>"
            f"<div style='font-size:1.5rem;font-weight:700;color:#000E54;line-height:1.3'>{md(main[1])}</div>{more}"
            f"<div style='font-size:0.75rem;color:#4A5480;margin-top:6px'>Rule {main[0]} of a fixed table written "
            f"before any test.</div>"
            f"<div style='font-size:0.8rem;color:#4A5480;margin-top:8px'>{advisor.HONEST}</div></div>")


def show_advisor(res, ticker):
    if res["error"]:
        st.warning("The next day signal could not be computed, so it counts as HOLD.")
    st.markdown(fits_html(res), unsafe_allow_html=True)
    if res.get("state") is not None:
        st.caption(signal_line(res["state"]))
    if res["position"]:
        with st.container(border=True):
            st.markdown(position_md(res["position"]))
    if res.get("snapshot"):
        with st.container(border=True):
            st.markdown(snapshot_md(res["snapshot"]))
    if res.get("history"):
        with st.container(border=True):
            st.markdown(history_md(res["history"], res["company"]), unsafe_allow_html=True)
    with st.container(border=True):
        st.markdown(evidence_md(res, ticker))
    if res["long"]:
        with st.expander("What the reports say about sales, profit and risks (fact checked)"):
            for r in res["qa"]:
                st.markdown(qa_block(r), unsafe_allow_html=True)
        heads = res["picture"]["headlines"]
        if heads:
            with st.expander("The strongest news of the last 30 days"):
                st.markdown("\n".join(f"* {md(h['headline'])} {SMALL}{md(h['source'])}, {h['published_et']}, "
                                       f"{h['label']}</span>" + (f" [read]({h['url']})" if h.get("url") else "")
                                       for h in heads), unsafe_allow_html=True)
    extra = f"; the bigger picture added {max(res['total_s'] - res['signal_s'], 0):.1f} s" if res["long"] else ""
    cost_txt = "" if CLOUD else f"OpenAI cost \\${res['cost']:.4f}. "
    st.caption(f"Signal ready in {res['signal_s']} s, everything in {res['total_s']} s{extra}. "
               f"{cost_txt}Nothing you enter is saved.")


# ---------- the answer card ----------
def plain_reasons(dec, outputs):
    c, a = dec.checks, dec.action
    if a in ("BUY", "SELL"):
        way = "up" if a == "BUY" else "down"
        return [f"Prices, news and our fact check all point {way}, and the day ahead looks normal."]
    out, p, direction = [], c.get("prob_up"), c.get("direction")
    if outputs["market"].error:
        out.append("Our price model is not available right now.")
    elif direction is None:
        out.append(f"Our price model can't tell whether the price will rise or fall ({p:.0%} chance of rising).")
    if direction is not None and c.get("news_lean") != direction:
        out.append("Recent news is mixed, so it doesn't confirm the price model." if c.get("news_lean") is None
                   else "Recent news points the other way.")
    if not c.get("critic_all_supported"):
        out.append("Some evidence failed our fact check.")
    if c.get("high_risk"):
        out.append("The day ahead looks unusually jumpy.")
    return out or ["The evidence does not agree."]


def decision_html(dec, outputs):
    color = COLORS[dec.action]
    m = outputs.get("market")
    target = nice_day(m.data["predicts_for"]) if m is not None and not m.error else "the next trading day"
    reasons = plain_reasons(dec, outputs)
    more = "".join(f"<div style='font-size:0.95rem;color:#000E54'>{md(r)}</div>" for r in reasons[1:])
    return (f"<div style='border:1px solid #DDE2F0;border-left:10px solid {color};padding:12px 20px;"
            f"background:#FFFFFF;color:#000E54;border-radius:6px'>"
            f"<div style='font-size:0.95rem;color:#4A5480'>Signal for {target}</div>"
            f"<div style='font-size:3.2rem;font-weight:800;color:{color};line-height:1.1'>{dec.action}</div>"
            f"<div style='font-size:1.1rem;font-weight:600;color:#000E54'>{md(reasons[0])}</div>{more}"
            f"<div style='font-size:0.8rem;color:#4A5480;margin-top:8px'>{HONEST}</div></div>")


def checks_line(dec):
    c = dec.checks
    direction = c.get("direction")
    items = [("Price model has a view", direction is not None),
             ("News agrees", direction is not None and c.get("news_lean") == direction),
             ("Fact check passed", bool(c.get("critic_all_supported"))), ("Normal day ahead", c.get("high_risk") is False)]
    return "BUY or SELL needs all four: " + "   ".join(f"{'✅' if ok else '❌'} {name}" for name, ok in items)


def progress_line(status):
    return " · ".join(f"**{SHORT[n]}** {status.get(n, '⏳')}" for n in graph.AGENTS)


def answer_block(state, question, company):
    """The answer to the visitor's question: report claims the critic supported, with their filing."""
    if not question:
        return ""
    rep = state["outputs"]["report"]
    ok = {v.claim_id for v in state["critic"].verdicts if v.supported}
    src = {s.source_id: s for s in rep.sources}
    lines = []
    for c in rep.claims:
        if c.claim_id in ok:
            refs = [src[s] for s in c.source_ids if s in src]
            where = ", ".join(dict.fromkeys(f"{r.title.split(',')[0]} filed {r.date}" for r in refs))
            links = " · ".join(dict.fromkeys(f"[read the {r.title.split()[0]}]({r.url})" for r in refs if r.url))
            lines.append(f"* {md(c.text)}  \n  <span style='font-size:0.8rem;opacity:0.7'>✅ checked against "
                         f"{md(where)}</span> {links}")
    if rep.error:
        body = "The company reports could not be searched right now."
    elif lines:
        body = "\n".join(lines)
    else:
        body = f"{company}'s annual and quarterly reports don't answer this."
    return (f"**Your question:** {md(question)}\n\n{body}\n\n"
            f"<span style='font-size:0.8rem;opacity:0.7'>Answers come only from the company's 10-K and 10-Q reports, "
            f"and each one is fact checked.</span>")


def check_tiles(dec):
    c = dec.checks
    direction = c.get("direction")
    p = c.get("prob_up")
    tiles = [
        ("Direction model", f"{p:.1%} chance up" if p is not None else "not available",
         direction is not None, "BUY needs 55% or more, SELL 45% or less"),
        ("News lean", f"mean sentiment {c.get('news_mean_sentiment')} ({c.get('news_lean') or 'neutral'})",
         direction is not None and c.get("news_lean") == direction, "between -0.05 and +0.05 is neutral; must agree with the direction"),
        ("Critic", "every claim supported" if c.get("critic_all_supported") else "a claim failed or no claims",
         bool(c.get("critic_all_supported")), "every claim must be backed by its cited source"),
        ("Risk filter", "high risk day" if c.get("high_risk") else "normal risk day",
         c.get("high_risk") is False, "expected range not in the top 20% of the past year"),
    ]
    cols = st.columns(4)
    for col, (title, value, passed, rule) in zip(cols, tiles):
        col.markdown(f"**{'✅' if passed else '❌'} {title}**  \n{md(value)}  \n<span style='font-size:0.8rem;opacity:0.7'>{md(rule)}</span>",
                     unsafe_allow_html=True)


def details(state, cost):
    dec, crit = state["decision"], state["critic"]
    with st.expander("How NEXIS decided: the four checks, every claim and its source"):
        check_tiles(dec)
        st.markdown("**Rule reasons:** " + md("; ".join(dec.reasons)))
        verdict = {v.claim_id: v for v in crit.verdicts}
        sources = {s.source_id: s for o in state["outputs"].values() for s in o.sources}
        rows = []
        for name in graph.AGENTS:
            for c in state["outputs"][name].claims:
                v = verdict.get(c.claim_id)
                src = "; ".join(f"{sources[s].title} ({sources[s].date})" if s in sources else f"{s} (missing)" for s in c.source_ids)
                url = next((sources[s].url for s in c.source_ids if s in sources and sources[s].url), None)
                rows.append({"check": "OK" if v and v.supported else "NO", "id": c.claim_id, "claim": c.text,
                             "critic says": v.reason if v else "no verdict", "source": src, "link": url})
        if rows:
            st.dataframe(pd.DataFrame(rows), hide_index=True,
                         column_config={"link": st.column_config.LinkColumn("link", display_text="read")})
        if crit.error:
            st.warning(f"Critic problem: {crit.error}")
        st.markdown("**What the critic read** (only these texts, never the internet):")
        cited = list(dict.fromkeys(s for o in state["outputs"].values() for c in o.claims for s in c.source_ids))
        for sid in cited:
            if sid in sources:
                s = sources[sid]
                st.markdown(f"*[{sid}] {md(s.title)}, {s.date}:* {md(s.text[:500])}{'...' if len(s.text) > 500 else ''}")
        news = state["outputs"]["news"]
        if not news.error and news.data.get("articles"):
            st.markdown("**Newest headlines behind the news score:**")
            arts = pd.DataFrame(news.data["articles"][:12])[["published_et", "source", "headline", "label", "sentiment", "url"]]
            st.dataframe(arts, hide_index=True,
                         column_config={"url": st.column_config.LinkColumn("link", display_text="read")})

    with st.expander("Speed and cost"):
        t = state["timings"]
        a, b, c = st.columns(3)
        a.metric("Signal on screen", f"{t.get('decision_at', 0):.1f} s")
        b.metric("Full answer", f"{t.get('total', 0):.1f} s")
        if not CLOUD:
            c.metric("OpenAI cost", f"${cost:.4f}")
        steps = pd.DataFrame([{"branch": TITLES[n], "agent (s)": t.get(n), "critic check (s)": t.get(f"{n}_check")}
                              for n in graph.AGENTS])
        st.dataframe(steps, hide_index=True)
        st.caption(f"Explanation: {t.get('explanation', 0)} s. The three branches run at the same time, so the signal "
                   "waits only for the slowest one. A repeated question comes from the cache.")


def notes(state, now):
    out = state["outputs"]
    if out["report"].error:
        st.info("The company reports were unavailable, so this signal uses prices and news only.")
    m = out["market"]
    now = pd.Timestamp.now(tz=ET)      # the real clock, also in the cloud: a stale refresh must stay visible
    if not m.error:
        fin = latest_finished_session(now)
        if fin is not None and fin > pd.Timestamp(m.data["close_date"]):
            st.warning(f"Our prices end on {nice_day(m.data['close_date'])}, but {nice_day(fin)} has closed since. "
                       "The daily update has not caught up yet." if CLOUD else "Update the data for a current signal.")


def show_final(state, cost, slots, question, company, now):
    dec, out = state["decision"], state["outputs"]
    slots["decision"].markdown(decision_html(dec, out), unsafe_allow_html=True)
    slots["asof"].caption(signal_line(state))
    slots["checks"].markdown(checks_line(dec))
    slots["progress"].markdown(progress_line({n: "✅" for n in graph.AGENTS}))
    slots["explanation"].markdown(md(dec.explanation))
    slots["answer"].markdown(answer_block(state, question, company), unsafe_allow_html=True)
    slots["news"].markdown(headlines_block(state), unsafe_allow_html=True)
    notes(state, now)
    details(state, cost)


# ---------- page ----------
warm = boot()
st.markdown(f"<div style='background:{NAVY};padding:14px 22px;border-radius:8px;border-bottom:5px solid {ORANGE}'>"
            f"<span style='color:white;font-size:2rem;font-weight:800;letter-spacing:1px'>NEXIS</span>"
            f"<span style='color:#FFD3B0;font-size:1rem;margin-left:14px'>Buy, sell or hold for the next trading day, "
            f"and fact checked answers from the company's reports</span></div>", unsafe_allow_html=True)
st.caption("Three AI agents read the price history, the latest news and the company's reports. A fact checker tests "
           "every claim against its source, and a fixed rule gives the signal.")

if not CLOUD:
    with st.sidebar:
        st.header("Presenter settings")
        offline = st.toggle("Offline mode (stored answers only)", value=llm_guard.OFFLINE,
                            help="No internet needed. Questions asked before still work; new ones can't be answered.")
        llm_guard.OFFLINE = offline
        st.caption(f"Ready in {warm} s. OpenAI spend so far ${llm_guard.total_spend():.2f} of the ${llm_guard.HARD_STOP:.0f} cap.")
else:
    st.markdown("<style>[data-testid='stSidebar'], [data-testid='stSidebarCollapsedControl'] {display:none}</style>",
                unsafe_allow_html=True)

top_left, top_right = st.columns([1, 3])
company = top_left.selectbox("Company", list(COMPANIES))
view = top_right.segmented_control("View", ["Buy, sell or hold", "For you", "Ask the reports"], default="Buy, sell or hold",
                                   key="view") or "Buy, sell or hold"   # a control, not tabs, so it survives reruns
ticker = COMPANIES[company]

if view == "For you":
    name = company.split(" (")[0]
    st.markdown("**Tell NEXIS about you.** NEXIS reads the same evidence against your own goal and rules.")
    c1, c2, c3 = st.columns(3)
    invested = c1.radio("Have you invested in stocks before?", ["Yes", "No"], horizontal=True, key="fy_before")
    first = "Yes" if invested == "No" else "No"       # first time investor = never invested before
    horizon = c2.radio("How long do you plan to hold?", ["Days or weeks", "Months or years"], horizontal=True, key="fy_h")
    if first == "Yes":                     # a first time investor owns nothing yet: skip the ownership questions
        owns = False
        c3.caption("First time investor: NEXIS skips the questions about shares you already own.")
    else:
        owns = c3.radio(f"Do you own {name} shares now?", ["No", "Yes"], horizontal=True, key="fy_own") == "Yes"
    paid = since = None
    target, limit = advisor.DEFAULT_TARGET, advisor.DEFAULT_LIMIT
    if owns:
        a, b, c = st.columns(3)
        paid = a.number_input("Price you paid per share (USD)", min_value=0.01, value=250.0, step=1.0, key="fy_paid")
        since = b.date_input("Bought on", value=date(2025, 1, 2), max_value=date.today(), key="fy_since")
        goal = c.selectbox("Your goal", advisor.GOALS_OWN, key="fy_goal")
        d, e = st.columns(2)
        target = d.number_input("Your profit target (%)", min_value=1.0, max_value=1000.0, value=advisor.DEFAULT_TARGET,
                                step=1.0, key="fy_target")
        limit = e.number_input("Your loss limit (%)", min_value=1.0, max_value=100.0, value=advisor.DEFAULT_LIMIT,
                               step=1.0, key="fy_limit")
    else:
        goal = st.radio("Your goal", advisor.GOALS_NEW, horizontal=True, key="fy_goal_new")
    inputs = (ticker, first, horizon, owns, paid, str(since), goal, target, limit)
    if st.button("Show what fits me", type="primary"):
        with st.spinner("Reading prices, news and reports for your situation..."):
            res = run_advisor(ticker, horizon, owns, paid, since, goal, target, limit, first)
            res["inputs"] = inputs
            st.session_state["fy_last"] = res
    last = st.session_state.get("fy_last")
    if last is not None and last.get("inputs") != inputs:   # never show advice for answers the visitor has changed
        st.info("Your answers changed. Press Show what fits me to update the advice.")
    elif last is not None:
        show_advisor(last, ticker)
    else:
        st.info("Fill in your situation and press Show what fits me.")
    with st.container(border=True):
        price_chart(ticker, company)
elif view == "Ask the reports":
    with st.form("qa"):
        q = st.text_input("Your question about the company's annual and quarterly reports",
                          placeholder="What did they launch this year?")
        ask = st.form_submit_button("Ask the reports", type="primary")
    st.caption("Try: " + " · ".join(EXAMPLES))
    history = st.session_state.setdefault("qa_history", [])   # not "qa": that name belongs to the form
    if ask and q.strip():
        with st.spinner("Searching the reports, writing the answer and fact checking it..."):
            before = llm_guard.total_spend()
            res = report_agent.answer(q.strip(), as_of=current_moment().tz_localize(None), ticker=ticker)
            res["cost"] = llm_guard.total_spend() - before
        history.insert(0, res)
        del history[5:]                                # keep the last 5 answers on screen
    for k, res in enumerate(history):
        with st.container(border=True):
            st.markdown(qa_block(res), unsafe_allow_html=True)
            if k == 0 and not CLOUD:
                st.caption(f"OpenAI cost of this answer: ${res.get('cost', 0):.4f}")
    if not history:
        st.info("Ask anything about the company's 10-K and 10-Q reports. NEXIS answers only from those reports, "
                "fact checks every sentence, and links to the filing.")
else:
    go = st.button("Ask NEXIS", type="primary")
    question = ""                                      # report questions now live in the Ask the reports view
    slots = {"decision": st.empty(), "asof": st.empty(), "checks": st.empty(), "progress": st.empty(), "explanation": st.empty(),
             "answer": st.empty(), "news": st.empty()}
    with st.container(border=True):                    # the chart does not wait for the agents
        price_chart(ticker, company)
    if go:
        now = current_moment()
        as_of = now.strftime("%Y-%m-%d %H:%M")
        before = llm_guard.total_spend()
        status = {}
        slots["decision"].info("Reading prices, news and reports...")
        slots["progress"].markdown(progress_line(status))
        outs, text, state = {}, "", None
        try:
            for ev in graph.stream_run(as_of, None, ticker=ticker):
                kind = ev[0]
                if kind == "agent":
                    _, name, out, t = ev
                    outs[name] = out
                    status[name] = "⚠️" if out.error else "🔎 fact checking"
                    slots["progress"].markdown(progress_line(status))
                elif kind == "checked":
                    _, name, check, t = ev
                    ok = sum(v.supported for v in check.verdicts)
                    status[name] = "✅" if not check.verdicts or ok == len(check.verdicts) else "❌"
                    slots["progress"].markdown(progress_line(status))
                elif kind == "decision":
                    _, dec, crit, t = ev
                    slots["decision"].markdown(decision_html(dec, outs), unsafe_allow_html=True)
                    if len(outs) == len(graph.AGENTS):
                        slots["asof"].caption(signal_line({"outputs": outs}))
                    slots["checks"].markdown(checks_line(dec))
                    slots["explanation"].markdown("✍️ writing the explanation...")
                elif kind == "text":
                    text += ev[1]
                    slots["explanation"].markdown(md(text) + " ▌")
                elif kind == "done":
                    state = ev[1]
        except Exception as e:
            slots["decision"].error(f"NEXIS stopped: {type(e).__name__}: {e}")
        if state is not None:
            cost = llm_guard.total_spend() - before
            st.session_state["last"] = (state, cost, question, company, now)
            slots["explanation"].markdown(md(state["decision"].explanation))
            slots["news"].markdown(headlines_block(state), unsafe_allow_html=True)
            notes(state, now)
            details(state, cost)
    elif "last" in st.session_state:
        show_final(*st.session_state["last"][:2], slots, *st.session_state["last"][2:])
    else:
        slots["decision"].info("Press Ask NEXIS for the signal for the next trading day "
                               "(today, if the market has not closed yet).")
