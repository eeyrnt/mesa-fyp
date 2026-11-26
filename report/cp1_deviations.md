# Deviations from the CP1 proposal

Draft text for the methodology and limitations chapters. Numbers come from `results/` after the final run; fill in the bracketed values then.

## Summary table

| CP1 plan | What was done | Why |
|---|---|---|
| 30 to 50 participants | [n] participants ([n in person], [n online]) | Recruitment within the FYP timeframe; see 1 |
| Fine-tune DistilBERT, BERT, MentalBERT and Wav2Vec2 (AdamW, lr 2e-5, back-translation, SpecAugment) | Frozen encoders, small logistic heads | Too few participants to fine-tune; see 2 |
| Pre-train on IEMOCAP, DAIC-WOZ, RAVDESS | Public models already tuned for emotion (IEMOCAP for speech, six emotion corpora for text) used as frozen feature extractors | Same transfer idea without retraining; DAIC-WOZ needs a licence; see 3 |
| RQ1: detect emotions as well as stress, anxiety and depression | DASS-21 bands are the evaluated target; emotion profiles reported descriptively | No emotion labels were collected; see 4 |
| CNN-GloVe, LIWC-22, BiLSTM, 2D CNN baselines | GloVe average, Empath (open LIWC alternative); BiLSTM and 2D CNN left as future work | Licence and sample size; see 5 |
| Intermediate fusion with cross-attention | Early fusion (concatenation) as the feature-level comparison | Cross-attention adds parameters the data cannot support; see 6 |
| Wilcoxon signed-rank on per-fold scores | Paired participant bootstrap, exact McNemar test, Bonferroni correction | Wilcoxon cannot reach significance with 5 folds; see 7 |
| Experiment tracking in Weights and Biases | Results JSON and Markdown per run, code in git | Equivalent traceability for a small, CPU-only study; see 8 |
| Speech scored only through acoustic embeddings | Spoken answers also transcribed (Whisper, run locally) and read by the text model | Lets the system use what people say, not only how they sound; see 9 |

## 1. Sample size

The proposal targeted 30 to 50 participants. The final sample was [n] university students. Small samples widen confidence intervals and make per-band estimates unstable, especially for the moderate-or-above band. To reduce this, severity was collapsed from five DASS-21 bands to three (normal, mild, moderate or above), a binary normal vs elevated analysis was added, every metric is reported with a 95% participant-level bootstrap interval, and cross-validation is done at participant level so no person appears in both training and test folds.

## 2. Frozen encoders instead of fine-tuning

DistilBERT alone has about 66 million parameters and Wav2Vec2-base about 95 million. Fine-tuning them on [n] labelled participants would overfit, and validation folds of two or three people cannot detect it reliably. The study therefore keeps the pretrained encoders frozen, mean-pools their representations, and trains only a regularised logistic regression head (C = 0.1, class-balanced weights). This is standard practice for small datasets, and it makes every model comparison a comparison of representations, because the classifier is the same. AdamW, the learning-rate schedule and the planned augmentation (back-translation, SpecAugment) apply only to fine-tuning and were not needed.

## 3. Pre-training data

The proposal planned to pre-train on IEMOCAP, DAIC-WOZ and RAVDESS before adapting to MESA data. The same two-stage transfer was achieved with publicly released checkpoints already trained on emotion data: `superb/wav2vec2-base-superb-er` (Wav2Vec2-base tuned on IEMOCAP; Yang et al., 2021) and `j-hartmann/emotion-english-distilroberta-base` (Hartmann, 2022). Stage 1 is their emotion training; stage 2 is the MESA head. DAIC-WOZ (Gratch et al., 2014) requires a signed licence agreement for academic use and was not obtained within the timeframe. The participant data collected in this study remains the only data used to train and evaluate the DASS-21 classifiers.

## 4. Emotions (RQ1)

Participants completed the DASS-21 but gave no emotion labels, so emotion detection cannot be evaluated as a classification task. RQ1 is therefore answered for stress, anxiety and depression. The emotion models above are used descriptively: their predicted emotion probabilities are correlated with DASS-21 subscale scores (insights report, section 7), and an "emotion profile" model that uses only those probabilities is included in the comparison.

## 5. Baselines

RoBERTa-large, BERT-base, MentalBERT (Ji et al., 2022), HuBERT-base and ComParE 2016 features with an SVM were all run. LIWC-22 requires a paid licence, so Empath (Fast et al., 2016), an open lexicon with comparable categories, stands in for it. CNN-GloVe was replaced by averaged GloVe vectors (Pennington et al., 2014) with the shared logistic head. A CNN, a BiLSTM and a 2D CNN on spectrograms would have to be trained from scratch, which is not feasible with this sample, and are left as future work.

## 6. Fusion

Late fusion (a weighted average of the text and speech probabilities, with the weight tuned on an inner cross-validation) is the primary method, as planned. The cross-attention intermediate fusion (Tsai et al., 2019) adds attention layers that would have to be trained on [n] people. Early fusion, which concatenates the two embeddings before one head, is reported instead as the feature-level comparison.

## 7. Statistical testing

With five folds, the smallest two-sided p-value a Wilcoxon signed-rank test can return is 2 / 2^5 = 0.0625, so it can never reach alpha = 0.05 whatever the result. Fusion was instead compared with each single modality using (a) a paired bootstrap over participants of the macro-F1 difference and (b) an exact McNemar test (McNemar, 1947; Dietterich, 1998) on the participants that one model classifies correctly and the other does not. Bonferroni correction is applied across the comparisons, as planned.

## 8. Experiment tracking

Weights and Biases was planned for logging. Because each model trains in seconds on a CPU and has no training curves (the encoders are frozen), every run instead writes its configuration, sample size, per-participant predictions and metrics to `results/*.json` and `results/*.md`, and the code is versioned in git. Any reported number can be traced to a results file and a commit.

## 9. Spoken words (addition)

In the CP1 design, the interview audio reached the model only through acoustic embeddings. The final system also transcribes speech with Whisper small.en (Radford et al., 2023), run locally so no audio leaves the device, and passes the transcript to the text model. Two rows in the model comparison test this: the primary text model on the interview transcript alone, and late fusion of the transcript with the voice embedding, which represents a person who only speaks to the system. In the prototype app, a voice message is scored the same way, and the rule-based crisis check also runs on the transcript.

## Limitation to state alongside the app

The model was trained on three written answers and an interview of several minutes per person, labelled with DASS-21 scores for the past week. A short chat answer gives it far less to work with, so the app's estimate demonstrates that the pipeline runs end to end; it is not evidence of accuracy on short input. For this reason the app offers the DASS-21 next to the estimate and tells students to trust the questionnaire where the two differ.

## References to add

- Dietterich, T. G. (1998). Approximate statistical tests for comparing supervised classification learning algorithms. Neural Computation, 10(7), 1895-1923.
- Fast, E., Chen, B. and Bernstein, M. S. (2016). Empath: Understanding topic signals in large-scale text. CHI 2016.
- Gratch, J. et al. (2014). The Distress Analysis Interview Corpus of human and computer interviews. LREC 2014.
- Hartmann, J. (2022). Emotion English DistilRoBERTa-base. Hugging Face model card.
- Ji, S. et al. (2022). MentalBERT: Publicly available pretrained language models for mental healthcare. LREC 2022.
- McNemar, Q. (1947). Note on the sampling error of the difference between correlated proportions or percentages. Psychometrika, 12(2), 153-157.
- Pennington, J., Socher, R. and Manning, C. D. (2014). GloVe: Global vectors for word representation. EMNLP 2014.
- Radford, A. et al. (2023). Robust speech recognition via large-scale weak supervision. ICML 2023.
- Tsai, Y.-H. H. et al. (2019). Multimodal transformer for unaligned multimodal language sequences. ACL 2019.
- Yang, S.-w. et al. (2021). SUPERB: Speech processing Universal PERformance Benchmark. Interspeech 2021.
