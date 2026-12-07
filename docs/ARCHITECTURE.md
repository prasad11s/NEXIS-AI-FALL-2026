# NEXIS Architecture

Status as of Sunday, December 6, 2026, evening (agents and graph done; app and evaluation on Monday). Green is done, amber is next, gray is later.
This diagram is written in Mermaid: plain text that GitHub, VS Code and mermaid.live draw as a picture. Edit the text and the picture updates.

```mermaid
flowchart TB
  subgraph PRE["Prepared ahead of time"]
    P1["Prices<br/>yfinance, to Dec 4"] --> P2["Price model<br/>direction + range, walk forward test"]
    N1["News<br/>Finnhub, 9.9k articles"] --> N2["LLM sentiment<br/>gpt-4.1-mini, 9.9k scored"]
    F1["Reports<br/>3 10-Ks, 3 10-Qs"] --> F2["Search index<br/>FAISS + BM25, routed + filtered"]
  end
  subgraph Q["When someone asks (LangGraph)"]
    A1["Market agent<br/>direction probability + range"]
    A2["News agent"]
    A3["Report agent"]
    C["Critic agent<br/>checks every claim"]
    D["Decision agent<br/>BUY, SELL or HOLD"]
  end
  P2 --> A1
  N2 --> A2
  F2 --> A3
  A1 --> C
  A2 --> C
  A3 --> C
  C --> D
  D --> APP["Streamlit app<br/>view card, timings"]
  D --> EV["Evaluation<br/>vs baselines"]

  classDef done fill:#E1F5EE,stroke:#0F6E56,color:#085041
  classDef today fill:#FAEEDA,stroke:#854F0B,color:#633806
  classDef later fill:#F1EFE8,stroke:#5F5E5A,color:#444441
  class P1,N1,F1,P2,F2,N2,A1,A2,A3,C,D done
  class APP,EV today
```
