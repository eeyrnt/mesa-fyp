"""Usage: python -m ml.run_baselines data/raw   (or data/synthetic for a plumbing test)"""
import sys
from . import config
from .ingest import build_table
from .baselines import text_baseline

if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    df = build_table(sys.argv[1])
    print(f"{int(df.included.sum())}/{len(df)} sessions included")
    print(df.loc[~df.included, ["participant", "exclude_reason"]].to_string(index=False))
    for sub in config.SUBSCALES:
        print(sub, text_baseline(df, sub))
