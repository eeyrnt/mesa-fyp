"""Insights: what the models pick up, where text and speech agree or fail, and which voice features and emotions track DASS scores.

Usage:  python -m ml.insights --data data/raw
Writes results/insights.json and results/insights.md. Everything here is DESCRIPTIVE and EXPLORATORY: with a small
sample, treat words and features as leads to discuss, not findings. Nothing here is a diagnosis.
"""
import argparse
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import mannwhitneyu, spearmanr
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression, RidgeCV
from sklearn.metrics import balanced_accuracy_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from . import config, dass, speech_prep
from .evaluate import macro_f1, make_folds
from .ingest import build_table
from .train import _features, cross_validate

CLASS_NAMES = dass.BANDS_3
FEATURES = ("duration_s", "speech_ratio", "pause_rate_per_min", "mean_pause_s",
            "loudness_variability_db", "f0_mean_hz", "f0_std_hz", "spectral_centroid_hz")
MIN_PAUSE_S = 0.3


# ---------- acoustic features (plain numpy, no extra installs) ----------
def _f0(x, sr, gate, lo=75, hi=400, win=0.04, hop=0.01):
    w, h = int(win * sr), int(hop * sr)
    a, b = int(sr / hi), int(sr / lo)
    out = []
    for s in range(0, len(x) - w, h):
        f = x[s:s + w] - x[s:s + w].mean()
        if np.sqrt((f ** 2).mean()) < gate:
            continue
        ac = np.fft.irfft(np.abs(np.fft.rfft(f, 2 * w)) ** 2)[:w]
        if ac[0] <= 0:
            continue
        ac = ac / ac[0]
        lag = a + int(np.argmax(ac[a:b]))
        if ac[lag] > 0.35:
            out.append(sr / lag)
    return np.array(out)


def acoustic_features(path: str) -> dict:
    """Interpretable voice measures. Loudness is relative to the loudest frame, because absolute level depends on
    microphone distance and gain rather than on the speaker."""
    x, sr = speech_prep.load_audio(path)
    x, sr = speech_prep.resample(x, sr), config.SR
    n = int(0.025 * sr)
    m = len(x) // n
    nan = float("nan")
    if m < 10:
        return {k: nan for k in FEATURES}
    fr = x[:m * n].reshape(m, n)
    rms = np.sqrt((fr ** 2).mean(axis=1)) + 1e-12
    db = 20 * np.log10(rms)
    speech = db >= db.max() - 30
    pauses, run = [], 0
    for v in speech:
        if not v:
            run += 1
        else:
            if run * 0.025 >= MIN_PAUSE_S:
                pauses.append(run * 0.025)
            run = 0
    dur = len(x) / sr
    f0 = _f0(x, sr, gate=rms.max() * 10 ** (-30 / 20))
    spec = np.abs(np.fft.rfft(fr[speech], axis=1)) if speech.any() else np.zeros((1, n // 2 + 1))
    freqs = np.fft.rfftfreq(n, 1 / sr)
    centroid = float(((spec * freqs).sum(axis=1) / (spec.sum(axis=1) + 1e-12)).mean())
    return {"duration_s": dur, "speech_ratio": float(speech.mean()),
            "pause_rate_per_min": len(pauses) / (dur / 60), "mean_pause_s": float(np.mean(pauses)) if pauses else 0.0,
            "loudness_variability_db": float(db[speech].std()),
            "f0_mean_hz": float(f0.mean()) if len(f0) >= 10 else nan,
            "f0_std_hz": float(f0.std()) if len(f0) >= 10 else nan,
            "spectral_centroid_hz": centroid}


def _rho_ci(a, b, B, rng):
    vals = []
    for _ in range(B):
        i = rng.integers(0, len(a), len(a))
        if np.ptp(a[i]) and np.ptp(b[i]):
            vals.append(spearmanr(a[i], b[i])[0])
    return [float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))] if len(vals) >= 20 else [None, None]


def _bh(p):
    """Benjamini-Hochberg adjusted p-values (q) for a list that may contain None."""
    idx = [i for i, v in enumerate(p) if v is not None]
    order = sorted(idx, key=lambda i: p[i])
    q, prev = [None] * len(p), 1.0
    for rank, i in reversed(list(enumerate(order, 1))):
        prev = min(prev, p[i] * len(order) / rank)
        q[i] = float(prev)
    return q


def voice_correlations(feats: pd.DataFrame, inc: pd.DataFrame, B: int, seed: int = config.SEED, cols=FEATURES) -> list:
    rng, rows = np.random.default_rng(seed), []
    for sub in config.SUBSCALES:
        y = inc[f"{sub}_score"].to_numpy(float)
        for f in cols:
            v = feats[f].to_numpy(float)
            ok = ~np.isnan(v)
            row = {"subscale": sub, "feature": f, "n": int(ok.sum()), "rho": None, "p": None, "ci95": [None, None]}
            if ok.sum() >= 8 and np.ptp(v[ok]) and np.ptp(y[ok]):
                rho, p = spearmanr(v[ok], y[ok])
                row.update(rho=float(rho), p=float(p), ci95=_rho_ci(v[ok], y[ok], B, rng))
            rows.append(row)
    for r, q in zip(rows, _bh([r["p"] for r in rows])):
        r["q_bh"] = q
    return rows


# ---------- words ----------
def top_words(inc: pd.DataFrame, sub: str, n: int = 10) -> dict:
    """Words linked to an elevated (mild or above) band. Words used by fewer than 2 participants are ignored."""
    y = (inc[f"{sub}_band"].map(dass.COLLAPSE_3).to_numpy() >= 1).astype(int)
    if len(set(y)) < 2:
        return {"note": "only one class present"}
    vec = TfidfVectorizer(stop_words="english", min_df=2, max_df=0.9)   # drop words nearly everyone uses
    try:
        X = vec.fit_transform(inc.text)
    except ValueError:
        return {"note": "no word is used by at least 2 participants"}
    coef = LogisticRegression(C=1.0, max_iter=2000, class_weight="balanced").fit(X, y).coef_[0]
    used = np.asarray((X > 0).sum(axis=0)).ravel()
    vocab = vec.get_feature_names_out()
    order = np.argsort(coef)
    pick = lambda ids: [{"word": str(vocab[i]), "weight": float(coef[i]), "participants": int(used[i])} for i in ids]
    up, down = [i for i in order[::-1][:n] if coef[i] > 0], [i for i in order[:n] if coef[i] < 0]
    return {"elevated": pick(up), "not_elevated": pick(down),
            "n_elevated": int(y.sum()), "n_not_elevated": int((1 - y).sum())}


# ---------- errors and modality contribution ----------
def error_analysis(y, probs, alphas, inc, feats) -> dict:
    pred = {c: p.argmax(axis=1) for c, p in probs.items()}
    t_ok, s_ok, f_ok = (pred[c] == y for c in ("text", "speech", "fusion"))
    a = float(np.mean(alphas))
    words = inc.text.str.split().str.len().to_numpy()
    dur = feats["duration_s"].to_numpy(float)
    wrong = [{"participant": inc.participant[i], "true": CLASS_NAMES[y[i]], "text": CLASS_NAMES[pred["text"][i]],
              "speech": CLASS_NAMES[pred["speech"][i]], "fusion": CLASS_NAMES[pred["fusion"][i]]}
             for i in np.where(~f_ok)[0]]
    return {
        "macro_f1": {c: macro_f1(y, p) for c, p in pred.items()},
        "mean_alpha_text_weight": a,
        "leans_on": "text" if a > 0.6 else "speech" if a < 0.4 else "both about equally",
        "text_speech_agree": float(np.mean(pred["text"] == pred["speech"])),
        "either_modality_correct": float(np.mean(t_ok | s_ok)),   # ceiling for what fusion could reach
        "fusion_fixed_text": int((~t_ok & f_ok).sum()), "fusion_fixed_speech": int((~s_ok & f_ok).sum()),
        "fusion_broke_text": int((t_ok & ~f_ok).sum()), "fusion_broke_speech": int((s_ok & ~f_ok).sum()),
        "fusion_off_by": {str(d): int((np.abs(pred["fusion"] - y) == d).sum()) for d in range(3)},
        "fusion_recall": {CLASS_NAMES[c]: float(f_ok[y == c].mean()) if (y == c).any() else None for c in range(3)},
        "mean_words_correct_vs_wrong": [float(words[f_ok].mean()) if f_ok.any() else None,
                                        float(words[~f_ok].mean()) if (~f_ok).any() else None],
        "mean_seconds_correct_vs_wrong": [float(np.nanmean(dur[f_ok])) if f_ok.any() else None,
                                          float(np.nanmean(dur[~f_ok])) if (~f_ok).any() else None],
        "misclassified": wrong,
    }


# ---------- optional continuous DASS score ----------
def regression(Xt, Xs, inc, folds_by_sub) -> dict:
    out = {}
    for sub in config.SUBSCALES:
        score = inc[f"{sub}_score"].to_numpy(float)
        preds, base = {}, np.zeros(len(score))
        for name, X in (("text", Xt), ("speech", Xs)):
            p = np.zeros(len(score))
            for tr, te in folds_by_sub[sub]:
                m = make_pipeline(StandardScaler(), RidgeCV(alphas=np.logspace(0, 4, 9))).fit(X[tr], score[tr])
                p[te], base[te] = m.predict(X[te]), score[tr].mean()
            preds[name] = p
        preds["fusion"] = (preds["text"] + preds["speech"]) / 2
        out[sub] = {"mae_predict_the_mean": float(np.abs(score - base).mean())}
        for name, p in preds.items():
            rho = spearmanr(p, score)[0] if np.ptp(p) else float("nan")
            out[sub][name] = {"spearman": None if np.isnan(rho) else float(rho), "mae": float(np.abs(score - p).mean())}
    return out


# ---------- online vs in-person sessions ----------
def mode_check(inc, Xt, Xs, y_by_sub, pred_by_sub, seed=config.SEED) -> dict:
    """Do scores differ by session type, does accuracy hold in each group, and can the embeddings tell the groups apart?
    If speech embeddings identify the session type much better than text, they encode the mic and room, not just the person."""
    m = inc["mode"].to_numpy()
    out = {"n": {g: int((m == g).sum()) for g in sorted(set(m))}}
    if min((m == "in_person").sum(), (m == "online").sum()) < 2:
        out["note"] = "Fewer than 2 participants in one of the session types, nothing to compare."
        return out
    a, b = m == "in_person", m == "online"
    out["scores"] = {}
    for sub in config.SUBSCALES:
        s = inc[f"{sub}_score"].to_numpy(float)
        out["scores"][sub] = {"in_person_mean": float(s[a].mean()), "online_mean": float(s[b].mean()),
                              "p_mannwhitney": float(mannwhitneyu(s[a], s[b]).pvalue)}
    out["f1_by_mode"] = {sub: {g: {c: macro_f1(y[mask], p[mask]) for c, p in pred_by_sub[sub].items()}
                               for g, mask in (("in_person", a), ("online", b))} for sub, y in y_by_sub.items()}
    yy = b[a | b].astype(int)
    cv = StratifiedKFold(int(min(5, a.sum(), b.sum())), shuffle=True, random_state=seed)
    clf = make_pipeline(StandardScaler(), LogisticRegression(C=0.1, max_iter=2000))
    out["tells_mode_apart"] = {name: float(balanced_accuracy_score(yy, cross_val_predict(clf, X[a | b], yy, cv=cv)))
                               for name, X in (("text", Xt), ("speech", Xs))}
    return out


def _clean(o):
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.floating, float)):
        return None if np.isnan(o) else float(o)
    return int(o) if isinstance(o, np.integer) else o


def _fmt(v, d=2):
    return "n/a" if v is None else f"{v:.{d}f}"


def _markdown(res) -> str:
    L = [f"# MESA insights (n={res['n']}, exploratory)", "",
         "Descriptive only. With a small sample these are leads to discuss, not findings, and nothing here is a diagnosis.", "",
         "## 1. Which modality carries the signal", "",
         "| Subscale | Text F1 | Speech F1 | Fusion F1 | Fusion weight leans on | Text and speech agree | Either one correct |", "|---|---|---|---|---|---|---|"]
    for s, e in res["errors"].items():
        f = e["macro_f1"]
        L.append(f"| {s} | {_fmt(f['text'])} | {_fmt(f['speech'])} | {_fmt(f['fusion'])} | {e['leans_on']} | "
                 f"{e['text_speech_agree']:.0%} | {e['either_modality_correct']:.0%} |")
    L += ["", "## 2. Where fusion helps or hurts", ""]
    for s, e in res["errors"].items():
        L.append(f"- {s}: fusion fixed {e['fusion_fixed_text']} text errors and {e['fusion_fixed_speech']} speech errors, "
                 f"but broke {e['fusion_broke_text']} text-correct and {e['fusion_broke_speech']} speech-correct cases. "
                 f"Fusion errors by distance from the true band: {e['fusion_off_by']}. Recall by class: "
                 + ", ".join(f"{k} {_fmt(v)}" for k, v in e["fusion_recall"].items()) + ".")
    L += ["", "## 3. Words linked to elevated scores (used by at least 2 participants)", ""]
    for s, w in res["words"].items():
        if "note" in w:
            L.append(f"- {s}: {w['note']}")
            continue
        L.append(f"- {s}, elevated: " + ", ".join(f"{x['word']} ({x['participants']})" for x in w["elevated"]))
        L.append(f"- {s}, not elevated: " + ", ".join(f"{x['word']} ({x['participants']})" for x in w["not_elevated"]))
    L += ["", "## 4. Voice features and DASS scores (Spearman, bootstrap 95% CI, BH-adjusted q)", "",
          "| Subscale | Feature | rho [95% CI] | q |", "|---|---|---|---|"]
    ranked = sorted((r for r in res["voice"] if r["rho"] is not None), key=lambda r: -abs(r["rho"]))
    for r in ranked[:12]:
        L.append(f"| {r['subscale']} | {r['feature']} | {r['rho']:+.2f} [{_fmt(r['ci95'][0])}, {_fmt(r['ci95'][1])}] | {_fmt(r['q_bh'], 3)} |")
    L += ["", f"{len(res['voice'])} tests were run, so expect some false positives; q corrects for this. "
          "Loudness is relative to the loudest moment because absolute volume depends on microphone distance.", "",
          "## 5. Predicting the DASS score itself (out-of-fold)", "", "| Subscale | Model | Spearman | MAE | MAE if predicting the mean |", "|---|---|---|---|---|"]
    for s, r in res["regression"].items():
        for m in ("text", "speech", "fusion"):
            L.append(f"| {s} | {m} | {_fmt(r[m]['spearman'])} | {_fmt(r[m]['mae'], 1)} | {_fmt(r['mae_predict_the_mean'], 1)} |")
    L += ["", "A model is only useful here if its MAE is clearly below the 'predict the mean' column."]
    m = res["modes"]
    L += ["", "## 6. Online vs in-person sessions", "",
          "Session counts: " + ", ".join(f"{k} {v}" for k, v in m["n"].items()) + "."]
    if "note" in m:
        return "\n".join(L + ["", m["note"]])
    L += ["", "| Subscale | In-person mean score | Online mean score | p (Mann-Whitney) | Fusion F1 in-person | Fusion F1 online |",
          "|---|---|---|---|---|---|"]
    for s, r in m["scores"].items():
        f = m["f1_by_mode"][s]
        L.append(f"| {s} | {r['in_person_mean']:.1f} | {r['online_mean']:.1f} | {_fmt(r['p_mannwhitney'], 3)} | "
                 f"{_fmt(f['in_person']['fusion'])} | {_fmt(f['online']['fusion'])} |")
    t, sp = m["tells_mode_apart"]["text"], m["tells_mode_apart"]["speech"]
    L += ["", f"Can the embeddings tell which session type a participant had? Text {t:.0%}, speech {sp:.0%} "
          "(balanced accuracy, 50% = chance).",
          "Speech well above text (and above about 70%) means the voice embeddings also encode the microphone and room. "
          "If scores also differ between the groups, the speech model may be partly predicting the session type, "
          "so read speech results with that in mind."]
    if "emotions" in res:
        e = res["emotions"]
        L += ["", "## 7. Emotion profiles (public emotion models, descriptive)", "",
              "Average predicted share of each emotion across participants: "
              + ", ".join(f"{c} {v:.0%}" for c, v in sorted(e["mean"].items(), key=lambda kv: -kv[1])), "",
              "| Subscale | Emotion | rho [95% CI] | q |", "|---|---|---|---|"]
        ranked = sorted((r for r in e["correlations"] if r["rho"] is not None), key=lambda r: -abs(r["rho"]))
        for r in ranked[:12]:
            L.append(f"| {r['subscale']} | {r['feature']} | {r['rho']:+.2f} [{_fmt(r['ci95'][0])}, {_fmt(r['ci95'][1])}] | {_fmt(r['q_bh'], 3)} |")
        L += ["", f"{len(e['correlations'])} tests. Speech emotions come from a model tuned on acted American English (IEMOCAP: neutral, "
              "happy, angry, sad); text emotions from a 7-emotion text model. No emotion ground truth was collected, so these are "
              "model estimates, not validated emotion labels."]
    if "empath" in res:
        L += ["", "## 8. Word categories and DASS scores (Empath, LIWC-style; Spearman, BH-adjusted q)", "",
              "| Subscale | Category | rho [95% CI] | q |", "|---|---|---|---|"]
        ranked = sorted((r for r in res["empath"] if r["rho"] is not None), key=lambda r: -abs(r["rho"]))
        for r in ranked[:15]:
            L.append(f"| {r['subscale']} | {r['feature']} | {r['rho']:+.2f} [{_fmt(r['ci95'][0])}, {_fmt(r['ci95'][1])}] | {_fmt(r['q_bh'], 3)} |")
        L += ["", f"{len(res['empath'])} tests (categories used by at least 3 participants). Empath is a free, open lexicon "
              "that its authors report correlates r = 0.91 with LIWC; it stands in for LIWC-22, which needs a licence."]
    return "\n".join(L)


def run(data_dir, text_embed, speech_embed, results_dir=config.RESULTS, cache_dir=config.EMB_DIR,
        collapse3=True, C=0.1, boot=500, emotion_text=None, emotion_speech=None, empath=None):
    df = build_table(str(data_dir))
    everyone = df[df.included].reset_index(drop=True)
    audio = everyone.has_audio.to_numpy(bool)
    if audio.sum() < 10:
        raise SystemExit(f"Only {int(audio.sum())} usable participants with audio. Need at least 10.")
    Xt_all, Xs_all = _features(everyone, text_embed, speech_embed, cache_dir)
    # Same model as ml.train (text heads also learn from text-only participants); the analysis below is on
    # participants with both modalities.
    inc, Xt, Xs = everyone[audio].reset_index(drop=True), Xt_all[audio], Xs_all[audio]
    feats = pd.DataFrame([acoustic_features(p) for p in inc.audio_path])
    k = 3
    res = {"n": int(len(inc)), "errors": {}, "words": {}, "regression": {}}
    folds, ys, preds = {}, {}, {}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for sub in config.SUBSCALES:
            y_all = everyone[f"{sub}_band"].map(dass.COLLAPSE_3).to_numpy()
            probs, alphas = cross_validate(Xt_all, Xs_all, y_all, k, C, audio)
            probs, y = {c: p[audio] for c, p in probs.items()}, y_all[audio]
            res["errors"][sub] = error_analysis(y, probs, alphas, inc, feats)
            res["words"][sub] = top_words(inc, sub)
            folds[sub] = make_folds(y)
            ys[sub], preds[sub] = y, {c: p.argmax(axis=1) for c, p in probs.items()}
        res["voice"] = voice_correlations(feats, inc, boot)
        res["regression"] = regression(Xt, Xs, inc, folds)
        res["modes"] = mode_check(inc, Xt, Xs, ys, preds)
        if emotion_text or emotion_speech:
            from .compare import features
            _, prof = features(inc, {"t": emotion_text} if emotion_text else {}, {"s": emotion_speech} if emotion_speech else {}, None, cache_dir)
            res["emotions"] = {"mean": {c: float(prof[c].mean()) for c in prof},
                               "correlations": voice_correlations(prof, inc, boot, cols=list(prof))}
        if empath is not None:                        # CP1's LIWC interpretability role
            from .embed import cached
            E = pd.DataFrame(np.stack([cached(cache_dir, "text", r.participant, empath.name + r.text, lambda r=r: empath(r.text))
                                       for r in inc.itertuples()]), columns=empath.categories)
            E = E.loc[:, (E > 0).sum() >= 3]          # categories used by at least 3 participants
            res["empath"] = voice_correlations(E, inc, boot, cols=list(E))
    res = _clean(res)
    out = Path(results_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "insights.json").write_text(json.dumps(res, indent=2))
    (out / "insights.md").write_text(_markdown(res))
    print(_markdown(res))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(config.DATA_RAW))
    ap.add_argument("--boot", type=int, default=500)
    a = ap.parse_args()
    from .embed import EmotionSpeech, EmotionText, EmpathFeatures, SpeechEmbedder, TextEmbedder
    run(a.data, TextEmbedder(), SpeechEmbedder(), boot=a.boot, emotion_text=EmotionText(), emotion_speech=EmotionSpeech(),
        empath=EmpathFeatures())


if __name__ == "__main__":
    main()
