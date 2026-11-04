"""Speech baseline from CP1: openSMILE ComParE_2016 functionals + SVM. Needs: pip install opensmile.
Usage: python -m ml.speech_baseline data/raw"""
import sys

import numpy as np
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

from . import config, dass, speech_prep
from .embed import cached, file_key
from .evaluate import make_folds, report
from .ingest import build_table


def compare_features(path: str) -> np.ndarray:
    import opensmile
    smile = opensmile.Smile(feature_set=opensmile.FeatureSet.ComParE_2016,
                            feature_level=opensmile.FeatureLevel.Functionals)
    return smile.process_signal(speech_prep.prepare(path), config.SR).to_numpy().ravel()


def run(data_dir, collapse3=True, cache_dir=config.EMB_DIR):
    df = build_table(str(data_dir))
    inc = df[df.included].reset_index(drop=True)
    X = np.stack([cached(cache_dir, "opensmile", r.participant, file_key(r.audio_path, "ComParE_2016"), lambda r=r: compare_features(r.audio_path))
                  for r in inc.itertuples()])
    out = {}
    for sub in config.SUBSCALES:
        y = inc[f"{sub}_band"].to_numpy()
        if collapse3:
            y = np.array([dass.COLLAPSE_3[v] for v in y])
        pred = np.zeros_like(y)
        for tr, te in make_folds(y):
            m = make_pipeline(StandardScaler(), SVC(kernel="rbf", class_weight="balanced"))
            pred[te] = m.fit(X[tr], y[tr]).predict(X[te]) if len(set(y[tr])) > 1 else y[tr][0]
        out[sub] = report(y, pred)
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    for s, m in run(sys.argv[1]).items():
        print(s, m)
