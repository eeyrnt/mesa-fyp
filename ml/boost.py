"""Experiment: three techniques that suit very small samples, alone and combined (not the primary model).

Usage:  python -m ml.boost --data data/raw   (writes results/boost.md and .json; SetFit takes about an hour)
  1. Proportional-odds head: one weight vector and two cut-offs (cumulative logit), instead of two separate
     logistic models. Half the weights, and the bands stay consistent.
  2. Encoder average: text = mean of the DistilBERT and emotion-tuned DistilRoBERTa probabilities; speech = mean of
     Wav2Vec2 and the IEMOCAP-tuned Wav2Vec2. Lowers variance without tuning anything.
  3. SetFit-style contrastive fine-tuning (Tunstall et al., 2022): inside each training fold, DistilBERT is fine-tuned
     on pairs of training participants ("same band or not?"), then embeds everyone and the usual head is fitted.
  4. All combined: proportional-odds head on every encoder, text = mean of DistilBERT, emotion and SetFit,
     speech = mean of Wav2Vec2 and IEMOCAP.
Every row is leave-one-participant-out. Fusion uses equal weights (0.5) in every row, the baseline included, because a
nested weight search would need SetFit inside SetFit; so the baseline fusion here differs from the primary run.
"""
import argparse
import json
from pathlib import Path

import numpy as np

from . import config, dass
from .compare import features
from .embed import _device
from .evaluate import make_folds, report
from .heads import fit_clf, proba_full
from .ingest import build_table
from .train import bootstrap

K = 3


class PropOdds:
    """L2-regularised cumulative-logit model, P(y >= c) = sigmoid(x.w - theta_c), class-balanced weights.
    Same penalty scaling as sklearn's LogisticRegression (0.5 |w|^2 + C * weighted loss)."""

    def __init__(self, C=0.1):
        self.C = C

    def fit(self, X, y):
        import torch
        self.mu, self.sd = X.mean(0), X.std(0) + 1e-8
        Xt = torch.tensor((X - self.mu) / self.sd, dtype=torch.float64)
        yt = torch.tensor(y)
        cw = torch.tensor(len(y) / (K * np.maximum(np.bincount(y, minlength=K), 1)), dtype=torch.float64)[yt]
        w = torch.zeros(X.shape[1], dtype=torch.float64, requires_grad=True)
        a = torch.zeros(2, dtype=torch.float64, requires_grad=True)       # theta_1 and log(theta_2 - theta_1)
        opt = torch.optim.LBFGS([w, a], max_iter=500, line_search_fn="strong_wolfe")

        def closure():
            opt.zero_grad()
            P = self._proba(Xt, w, a)
            loss = 0.5 * (w @ w) - self.C * (cw * torch.log(P[torch.arange(len(yt)), yt].clamp_min(1e-12))).sum()
            loss.backward()
            return loss
        opt.step(closure)
        self.w, self.a = w.detach(), a.detach()
        self.classes_ = np.arange(K)
        return self

    @staticmethod
    def _proba(X, w, a):
        import torch
        s = X @ w
        p1, p2 = torch.sigmoid(s - a[0]), torch.sigmoid(s - a[0] - torch.exp(a[1]))
        return torch.stack([1 - p1, p1 - p2, p2], 1)

    def predict_proba(self, X):
        import torch
        return self._proba(torch.tensor((X - self.mu) / self.sd, dtype=torch.float64), self.w, self.a).numpy()


def head(X, y, po):
    return PropOdds().fit(X, y) if po and len(np.unique(y)) == K else fit_clf(X, y)


def oof(X, y, po, rows=None):
    """Leave-one-out probabilities over `rows` (default everyone); other rows stay zero."""
    rows = np.arange(len(y)) if rows is None else np.flatnonzero(rows)
    P = np.zeros((len(y), K))
    for j in rows:
        rest = rows[rows != j]
        P[j] = proba_full(head(X[rest], y[rest], po), X[[j]], K)[0]
    return P


class SetFitText:
    """Contrastive fine-tuning of DistilBERT on pairs of training texts (cosine similarity, MSE to same-band 1/0),
    then mean-pooled embeddings chunked like TextEmbedder. A fresh copy of the encoder is tuned for every fold."""

    def __init__(self, pairs_per_person=10, epochs=1, max_len=256, lr=2e-5, batch=16, seed=config.SEED):
        self.pp, self.epochs, self.max_len, self.lr, self.batch, self.seed = pairs_per_person, epochs, max_len, lr, batch, seed
        from transformers import AutoTokenizer
        self.tok = AutoTokenizer.from_pretrained(config.TEXT_MODEL)
        self.dev = _device()

    def _pool(self, m, enc):
        h = m(**enc).last_hidden_state
        mask = enc["attention_mask"].unsqueeze(-1).float()
        return (h * mask).sum(1) / mask.sum(1)

    def fit_embed(self, texts_tr, y_tr, texts_all):
        import torch
        from transformers import AutoModel
        rng = np.random.default_rng(self.seed)
        torch.manual_seed(self.seed)
        m = AutoModel.from_pretrained(config.TEXT_MODEL).to(self.dev).train()
        pairs = []
        for i, yi in enumerate(y_tr):
            same, diff = np.flatnonzero((y_tr == yi) & (np.arange(len(y_tr)) != i)), np.flatnonzero(y_tr != yi)
            for _ in range(self.pp // 2):
                if len(same):
                    pairs.append((i, int(rng.choice(same)), 1.0))
                if len(diff):
                    pairs.append((i, int(rng.choice(diff)), 0.0))
        enc = lambda idx: self.tok([texts_tr[i] for i in idx], truncation=True, max_length=self.max_len,
                                   padding=True, return_tensors="pt").to(self.dev)
        opt = torch.optim.AdamW(m.parameters(), lr=self.lr)
        for _ in range(self.epochs):
            rng.shuffle(pairs)
            for b in range(0, len(pairs), self.batch):
                chunk = pairs[b:b + self.batch]
                u, v = self._pool(m, enc([p[0] for p in chunk])), self._pool(m, enc([p[1] for p in chunk]))
                target = torch.tensor([p[2] for p in chunk], device=self.dev, dtype=u.dtype)
                loss = torch.nn.functional.mse_loss(torch.nn.functional.cosine_similarity(u, v), target)
                opt.zero_grad()
                loss.backward()
                opt.step()
        m.eval()
        out = []
        for t in texts_all:
            ids = self.tok(t, add_special_tokens=False)["input_ids"] or [self.tok.unk_token_id]
            vecs, wts = [], []
            for i in range(0, len(ids), 510):
                c = [self.tok.cls_token_id] + ids[i:i + 510] + [self.tok.sep_token_id]
                with torch.no_grad():
                    vecs.append(m(input_ids=torch.tensor([c], device=self.dev)).last_hidden_state[0].mean(0).cpu().numpy())
                wts.append(len(c))
            out.append(np.average(vecs, axis=0, weights=wts))
        del m, opt
        if self.dev == "mps":
            torch.mps.empty_cache()
        return np.stack(out)


def setfit_oof(texts, y, sf, log=print, cache_dir=config.EMB_DIR):
    """Outer leave-one-out: the encoder is fine-tuned on the training fold only, then both heads are fitted on it.
    Returns (probabilities with the ordinal head, probabilities with the proportional-odds head).
    Each fold's embeddings are cached, so an interrupted run resumes where it stopped."""
    import gc
    import hashlib
    Po, Pp = np.zeros((len(y), K)), np.zeros((len(y), K))
    tag = hashlib.sha1(("|".join(texts) + str(y.tolist()) + str((sf.pp, sf.epochs, sf.max_len, sf.lr, sf.seed))).encode()).hexdigest()[:12]
    d = Path(cache_dir) / "setfit"
    d.mkdir(parents=True, exist_ok=True)
    for n, (tr, te) in enumerate(make_folds(y)):
        f = d / f"{tag}_{n}.npy"
        if f.exists():
            E = np.load(f)
        else:
            E = sf.fit_embed(list(texts[tr]), y[tr], list(texts))
            np.save(f, E)
            gc.collect()
        Po[te] = proba_full(head(E[tr], y[tr], False), E[te], K)
        Pp[te] = proba_full(head(E[tr], y[tr], True), E[te], K)
        log(f"  SetFit fold {n + 1}/{len(y)}")
    return Po, Pp


def run(data_dir, text_embs, speech_embs, results_dir=config.RESULTS, cache_dir=config.EMB_DIR, sf=None, boot=1000,
        subscales=config.SUBSCALES, log=print):
    inc = build_table(str(data_dir))
    inc = inc[inc.included].reset_index(drop=True)
    audio = inc.has_audio.to_numpy(bool)
    F, _ = features(inc, text_embs, speech_embs, None, cache_dir)
    assert len(F) == len(text_embs) + len(speech_embs), "text and speech embedders need distinct names"
    (Tb, Te), (Sb, Se) = [F[k][1] for k in text_embs], [F[k][1] for k in speech_embs]
    texts = inc.text.to_numpy()
    out = {"n": int(audio.sum()), "n_text": int(len(inc)), "subscales": {}}
    for sub in subscales:
        log(sub)
        y = np.array([dass.COLLAPSE_3[v] for v in inc[f"{sub}_band"]])
        base_t, base_s = oof(Tb, y, False), oof(Sb, y, False, audio)
        po_t, po_s = oof(Tb, y, True), oof(Sb, y, True, audio)
        emo_t, emo_s = oof(Te, y, False), oof(Se, y, False, audio)
        poe_t, poe_s = oof(Te, y, True), oof(Se, y, True, audio)
        variants = {"Baseline (ordinal head, primary encoders)": (base_t, base_s),
                    "1. Proportional-odds head": (po_t, po_s),
                    "2. Encoder average": ((base_t + emo_t) / 2, (base_s + emo_s) / 2)}
        if sf is not None:
            sf_t, sfpo_t = setfit_oof(texts, y, sf, log)
            variants["3. SetFit fine-tuning (text)"] = (sf_t, base_s)
            variants["4. All combined"] = ((po_t + poe_t + sfpo_t) / 3, (po_s + poe_s) / 2)
        else:
            variants["4. Combined without SetFit (1 + 2)"] = ((po_t + poe_t) / 2, (po_s + poe_s) / 2)
        ya, res = y[audio], {}
        for name, (Pt, Ps) in variants.items():
            Pf = (Pt + Ps) / 2
            preds = {"text": Pt[audio].argmax(1), "speech": Ps[audio].argmax(1), "fusion": Pf[audio].argmax(1)}
            res[name] = {"text_all": report(y, Pt.argmax(1), Pt), **{c: report(ya, preds[c]) for c in preds},
                         "ci95": bootstrap(ya, preds, boot)[0]}
        out["subscales"][sub] = res
    results_dir = Path(results_dir)
    results_dir.mkdir(parents=True, exist_ok=True)
    (results_dir / "boost.json").write_text(json.dumps(out, indent=2))
    (results_dir / "boost.md").write_text(_markdown(out))
    return out


def _markdown(r):
    L = ["# Experiment: small-sample techniques, alone and combined (3-class macro F1, leave-one-participant-out)", "",
         f"{r['n_text']} participants with text, {r['n']} with audio. Fusion uses equal weights in every row. "
         "Brackets: 95% bootstrap CI on the participants with audio.", "",
         "| Subscale | Variant | Text (all) | Text | Speech | Fusion [95% CI] | Fusion kappa |", "|---|---|---|---|---|---|---|"]
    for sub, s in r["subscales"].items():
        for name, v in s.items():
            ci = v["ci95"]["fusion"]
            L.append(f"| {sub} | {name} | {v['text_all']['macro_f1']:.2f} | {v['text']['macro_f1']:.2f} | "
                     f"{v['speech']['macro_f1']:.2f} | {v['fusion']['macro_f1']:.2f} [{ci[0]:.2f}, {ci[1]:.2f}] | {v['fusion']['kappa']:+.2f} |")
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(config.DATA_RAW))
    ap.add_argument("--boot", type=int, default=1000)
    ap.add_argument("--no-setfit", action="store_true", help="skip the slow SetFit rows")
    ap.add_argument("--pairs", type=int, default=10, help="SetFit pairs per training participant")
    ap.add_argument("--out", default=str(config.RESULTS))
    ap.add_argument("--subscales", nargs="+", default=list(config.SUBSCALES), help="e.g. run one per process to warm the SetFit cache")
    a = ap.parse_args()
    from .embed import EmotionSpeech, EmotionText, SpeechEmbedder, TextEmbedder
    sf = None if a.no_setfit else SetFitText(pairs_per_person=a.pairs)
    r = run(a.data, {"text primary": TextEmbedder(), "text emotion": EmotionText()},
            {"speech primary": SpeechEmbedder(), "speech emotion": EmotionSpeech()},
            results_dir=Path(a.out), sf=sf, boot=a.boot, subscales=a.subscales, log=lambda s: print(s, flush=True))
    print(_markdown(r))


if __name__ == "__main__":
    main()
