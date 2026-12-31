"""Writes copies of the two news tables WITHOUT the 'summary' column into the folder given as argument.
The app and the daily job never read old summaries (checked Dec 16): the news agent uses headline, source, url,
sentiment and label; the duplicate check compares headlines; summaries are only needed while a NEW article is
being scored, and by then they are in memory. The copies go to the deploy branch; your local files are untouched."""
import sys
from pathlib import Path

import pandas as pd

root = Path(__file__).resolve().parent.parent
out = Path(sys.argv[1])
for name in ("news_articles", "news_scored"):
    df = pd.read_parquet(root / "data" / "processed" / f"{name}.parquet")
    before = (root / "data" / "processed" / f"{name}.parquet").stat().st_size
    df = df.drop(columns=["summary"], errors="ignore")
    df.to_parquet(out / f"{name}.parquet", index=False)
    print(f"{name}: {before / 1e6:.2f} MB -> {(out / f'{name}.parquet').stat().st_size / 1e6:.2f} MB (no summary)")
