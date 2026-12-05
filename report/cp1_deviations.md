# Deviations from the CP1 proposal

Each change is marked as adopted (kept and justified), fixed (brought back in line with the proposal or corrected) or left (kept and reported as a limitation).

## Summary table

| # | CP1 plan | What was done | Status |
|---|---|---|---|
| 1 | 30 to 50 participants | 40 participants: 31 with text and speech, 9 with text only | Left |
| 2 | Five DASS-21 severity bands, multinomial classifier | Three ordered classes (normal, mild, moderate or above) predicted by an ordinal head whose first threshold is the binary normal vs elevated screen | Adopted |
| 3 | Fine-tune DistilBERT and Wav2Vec2 (dropout, MLP head, AdamW, early stopping) | Frozen encoders, regularised logistic regression heads | Adopted |
| 4 | Shared encoder trained jointly on the three subscales (multi-task) | Shared frozen encoder, one independent head per subscale | Adopted |
| 5 | [CLS] token representation for text | Mean pooling over all tokens | Adopted |
| 6 | Final Wav2Vec2 layer | Layer 6 of 12, fixed before training | Adopted |
| 7 | Two-stage speech pre-training on DAIC-WOZ and IEMOCAP | DAIC-WOZ transfer tested for depression and kept as a comparison only; IEMOCAP through a public emotion-tuned checkpoint; RAVDESS not used | Adopted |
| 8 | BERT, RoBERTa-large, MentalBERT, HuBERT fine-tuned | Run as frozen encoders with the shared head | Adopted |
| 9 | CNN-GloVe, LIWC-22, BiLSTM (ComParE), 2D CNN (spectrogram) | GloVe average, Empath; BiLSTM and 2D CNN left as future work | Adopted / Left |
| 10 | Intermediate fusion with cross-attention | Early fusion (concatenation) | Adopted |
| 11 | Stratified five-fold cross-validation | Leave-one-participant-out cross-validation | Fixed |
| 12 | Separate held-out test partition | None; the cross-validated estimate is the test estimate | Left |
| 13 | Grid search of C for the logistic and SVM baselines | C fixed at 0.1 for every head | Left |
| 14 | Augmentation (back-translation, SpecAugment) | Not used | Adopted |
| 15 | Metrics reported per fold and as means | Metrics pooled over all out-of-fold predictions | Adopted |
| 16 | Bootstrap CIs across folds | Bootstrap CIs across participants | Adopted |
| 17 | Wilcoxon signed-rank test on per-fold scores | Wilcoxon signed-rank test on per-participant scores, plus paired bootstrap and exact McNemar; Bonferroni as planned | Fixed |
| 18 | RQ1 covers emotions as well as stress, anxiety and depression | DASS-21 subscales evaluated; emotions reported descriptively | Adopted |
| 19 | Weights and Biases tracking; Python 3.11 on GPU | Results JSON and Markdown plus git; Python 3.12 on CPU and Apple MPS | Adopted |
| 20 | Speech used only through acoustic embeddings | Spoken answers also transcribed (Whisper, local) and read by the text model | Adopted (addition) |
| 21 | English or Bahasa Malaysia responses | Models are English-only | Left |
| 22 | Audio deleted once feature extraction is verified | Audio kept until the final run is verified, at the latest until the end of the project | Adopted |
| 23 | Support contacts: Befrienders, MMHA | Sunway counselling services and the 999 emergency line added | Adopted |
| 24 | Dashboard for counselling staff (CP2) | Three views (student, counsellor, research) and a tone-adapting chat | Adopted (addition) |

## 1. Sample size

The proposal targeted 30 to 50 participants. The final sample was 40 university students (7 in person, 33 online); four further sessions were left out (one duplicate, one incomplete questionnaire, two unreadable). Thirty-one completed both the written answers and a usable interview recording. Nine completed the questionnaire and written answers but have no usable audio (no recording, or one that failed the quality check), so they are included in the text model and excluded from the speech and fusion analyses, in line with the CP1 criterion for unusable recordings. Small samples widen confidence intervals and make per-band estimates unstable. To reduce this, severity was collapsed to three classes (section 2), a binary analysis was added, every metric is reported with a participant-level bootstrap interval, and no participant appears in both training and test data. During collection, adding a single participant (the fourteenth) changed which modality scored highest on two subscales, which shows how sensitive estimates are at this sample size.

## 2. Three classes instead of five bands

Several DASS-21 bands held very few people (in the final sample, stress: 19 normal, 10 mild, 5 moderate, 5 severe, 1 extremely severe; among participants with audio, anxiety severe held 2), so a five-class model could not be trained or evaluated reliably on them. The bands were collapsed to normal, mild, and moderate or above, which keeps the clinically important split between no concern, early concern and clear concern. A binary normal vs elevated analysis is reported as well, because it is the decision a screening aid supports.

The proposal treated the bands as unordered classes. They are ordered, and the middle band (mild) was the smallest class on every subscale when the model was designed (it remains the smallest or joint smallest for anxiety and stress in the final sample: 8 of 40 and 10 of 40), so a multinomial head had very few examples from which to learn it. Each head is therefore ordinal (Frank and Hall, 2001): one logistic model answers "mild or above?" and a second answers "moderate or above?", and the three class probabilities are the differences between them. Both models learn from every participant, the first model is exactly the binary normal vs elevated screen, so one system gives both the screening decision and the three-band estimate. The two heads give the same result when there are only two classes. The multinomial head of the proposal is kept as a comparison row. On the sample available when the change was made, the ordinal head improved agreement on depression and anxiety and left stress unchanged.

## 3. Frozen encoders instead of fine-tuning

DistilBERT has about 66 million parameters and Wav2Vec2-base about 95 million. Fine-tuning them on 31 to 40 labelled participants would overfit, and validation folds of a few people cannot detect it reliably. The encoders are therefore kept frozen, their representations are pooled, and only a regularised logistic regression head (L2, C = 0.1, class-balanced weights) is trained, about 14,000 parameters in total. This is standard practice for small datasets, and because every model shares the same head, the model comparison is a comparison of representations. Dropout, the MLP head, AdamW, the learning-rate schedule and early stopping apply only to fine-tuning and were not needed; class-balanced weights take the place of the planned class-weighted loss.

## 4. Independent heads instead of multi-task training

CP1 planned one shared encoder trained jointly on the three subscales. With frozen encoders, the encoder is already shared: all three subscales use the same text and speech representations. Only the heads differ, and a logistic head has nothing to share between tasks, so the three are fitted independently.

## 5. Mean pooling instead of [CLS]

DistilBERT was trained without BERT's next-sentence objective, so its [CLS] token is not trained to summarise a passage; it only becomes a summary after fine-tuning. With a frozen encoder, averaging all token vectors is the more informative choice (Reimers and Gurevych, 2019). Texts over 512 tokens are split into chunks and averaged, as planned.

## 6. Wav2Vec2 layer 6

The final layers of Wav2Vec2 specialise in recognising speech sounds, while the middle layers carry more information about how something is said (Pasad et al., 2021). Since the speech model is meant to capture vocal cues of distress rather than words, layer 6 of 12 was fixed before training and not tuned on the data.

## 7. Pre-training data

The proposal planned to fine-tune Wav2Vec2 first on DAIC-WOZ (depression, PHQ-8) and IEMOCAP (emotion), then on MESA data, to limit overfitting during fine-tuning. Because the encoders are frozen, that overfitting risk no longer applies, but the transfer from a larger labelled corpus is still tested. DAIC-WOZ (Gratch et al., 2014; 188 interviews) was tested as additional training data for the depression speech head: PHQ-8 scores are mapped to the same three classes (0 to 4 normal, 5 to 9 mild, 10 or above moderate or above), the DAIC-WOZ participants were always in the training data, and evaluation was on MESA participants only. DAIC-WOZ has no anxiety or stress labels, so it was tested for depression only. This transfer was evaluated four times as collection progressed, always on MESA participants only:

| MESA participants with audio | Depression speech macro F1, with DAIC-WOZ | MESA data only |
|---|---|---|
| 14 | 0.32 | 0.18 |
| 18 | 0.22 | 0.35 |
| 26 | 0.27 | 0.26 |
| 31 (final) | 0.34 | 0.34 |

The added interviews helped at the first check, hurt at the second and made no difference at the last two, so they give no consistent gain. The most likely reason is a mismatch between the two corpora: DAIC-WOZ contains American adults recruited for a clinical study, interviewed by a virtual agent and labelled with the PHQ-8, while MESA contains Malaysian university students answering written prompts and labelled with the DASS-21. Mapping PHQ-8 scores onto DASS-21 bands adds further label noise. The DAIC-WOZ licence also restricts how a model trained on it may be shared, which would have prevented publishing the final application model. DAIC-WOZ was therefore removed from the primary model, which is trained on MESA data only, and the transfer is reported as a comparison row ("+ DAIC-WOZ transfer"). The negative result is itself informative: a larger out-of-domain corpus did not compensate for the small in-domain sample.

IEMOCAP is represented by a publicly released Wav2Vec2-base checkpoint already tuned on it (`superb/wav2vec2-base-superb-er`; Yang et al., 2021), used in the comparison. RAVDESS, listed in the CP1 scope but not in the methodology, was not used: it contains acted emotion only, with no stress, anxiety or depression labels.

## 8. Comparison models

BERT-base, RoBERTa-large, MentalBERT (Ji et al., 2022) and HuBERT-base were all run, as frozen encoders with the shared head, for the reasons in section 3. Keeping one head makes their differences attributable to pre-training alone.

## 9. Baselines

LIWC-22 requires a paid licence, so Empath (Fast et al., 2016), an open lexicon whose categories correlate strongly with LIWC, stands in for it. CNN-GloVe was replaced by averaged GloVe vectors (Pennington et al., 2014) with the shared head, since a CNN would have to be trained from scratch. The BiLSTM on ComParE features and the 2D CNN on spectrograms would also have to be trained from scratch on 31 people, which is not feasible, and are left as future work. ComParE 2016 features with an RBF SVM were run as planned.

## 10. Fusion

Weighted late fusion is the primary method, as planned. The cross-attention intermediate fusion (Tsai et al., 2019) adds attention layers that would have to be trained on 31 people. Early fusion, which concatenates the two embeddings before one head, is reported instead as the feature-level comparison.

## 11. Cross-validation

CP1 planned stratified five-fold cross-validation. Stratification needs at least as many people in every class as there are folds, and early in collection the mild class held only two participants for depression and anxiety, so five stratified folds were impossible (the first run fell back to two or three folds). The final analysis uses leave-one-participant-out cross-validation: each participant is predicted by a model trained on all the others. This keeps the CP1 requirement that no participant appears in training and test at once, uses the most training data possible, and is the usual choice for very small samples. Speech and fusion are evaluated on the participants who have audio; the text model is evaluated on everyone. The fusion weight is still tuned inside each training set only, by an inner cross-validation, with a 0.1 grid over [0, 1] as planned; its mean and range are reported.

## 12. No separate held-out test set

CP1 planned a held-out test partition in addition to cross-validation. With 31 participants who have audio, holding out 20% would leave about 6 people for testing, and a single estimate from 6 people says very little; it would also take those people out of training. Instead, every reported score is out-of-fold: each prediction comes from a model that never saw that participant, and no modelling choice was made using test predictions. The cross-validated estimate is therefore the test estimate.

## 13. Fixed regularisation strength

CP1 planned a nested grid search of C for the logistic and SVM baselines. C was instead fixed at 0.1 for every head before any results were seen. With so few training participants per fold, an inner search over C would choose values from a handful of predictions and add selection noise; a single pre-set value applied to every model also keeps the comparison fair.

## 14. No augmentation

Back-translation and SpecAugment were planned to help fine-tuning on rare classes. With frozen encoders they do not apply in the same way, and augmented copies of a participant share that participant's single DASS-21 label, so they would add near-duplicates rather than new information. Class-balanced weights handle the imbalance instead.

## 15. Pooled metrics

With leave-one-out folds, each fold holds one participant, so per-fold metrics are not meaningful. Macro F1, accuracy, weighted precision and recall, Cohen's kappa and AUC are computed once over all out-of-fold predictions, and confusion matrices are reported with the distance of each error from the true band, as planned.

## 16. Bootstrap over participants

The confidence intervals resample participants (1,000 resamples) rather than folds. Resampling a few folds gives an unreliable interval; resampling participants uses the actual unit of the study.

## 17. Statistical testing

CP1 planned a Wilcoxon signed-rank test on paired per-fold scores. With few folds this test cannot reach significance: with five folds its smallest two-sided p-value is 2 / 2^5 = 0.0625, above alpha = 0.05. The Wilcoxon test is kept but applied to participants instead of folds: for each participant, the probability each model gives to the true class is paired, and the paired differences across participants are tested (with 31 participants, the smallest possible p is 2 / 2^31). Two further tests support it: a paired bootstrap of the macro-F1 difference, and an exact McNemar test (McNemar, 1947; Dietterich, 1998) on participants classified correctly by one model and not the other. Bonferroni correction is applied across comparisons, as planned.

## 18. Emotions (RQ1)

Participants completed the DASS-21 but gave no emotion labels, so emotion detection cannot be evaluated as a classification task. RQ1 is answered for stress, anxiety and depression. Public emotion models are used descriptively: their predicted emotion probabilities are correlated with DASS-21 scores (insights, section 7), and an emotion-profile model that uses only those probabilities is included in the comparison.

## 19. Tracking and environment

Each model trains in seconds and the encoders are frozen, so there are no training curves to log in Weights and Biases. Every run instead writes its configuration, sample size, per-participant predictions and metrics to `results/*.json` and `results/*.md`, with the code versioned in git, so every reported number traces to a results file and a commit. Python 3.12 was used instead of 3.11 (the version the pinned library versions were tested on), and no GPU was needed: everything runs on a laptop CPU, with Apple MPS for the encoders.

## 20. Spoken words (addition)

In the CP1 design, the interview audio reached the model only through acoustic embeddings. The final system also transcribes speech with Whisper small.en (Radford et al., 2023), run locally so no audio leaves the device. Two rows in the model comparison test this: the primary text model on the transcript alone, and late fusion of the transcript with the voice embedding, which represents a person who only speaks to the system. In the prototype app, the rule-based crisis check also runs on the transcript.

## 21. Language

CP1 allowed answers in English or Bahasa Malaysia. All encoders and Whisper small.en are English models. Subword tokenisation still represents Malay and code-switched words, but not with their meaning, so answers mixing in Malay may be understood less well. This is reported as a limitation; multilingual encoders are future work.

## 22. Audio retention

CP1 planned to delete raw audio once feature extraction was verified. Because the final analysis re-extracts features from audio (Whisper transcription, DAIC-WOZ comparison, final retraining), audio is kept in encrypted storage until the final run is verified, and at the latest until the end of the project, as allowed by the CP1 plan where audio is "required for further analysis". It is then deleted, and only de-identified features, text and DASS-21 scores are kept.

## 23. Support contacts

In addition to Befrienders Malaysia and the Malaysian Mental Health Association, participants were given Sunway University's counselling services and the 999 emergency line, so that support was also available on campus and in an emergency.

## 24. Prototype app (addition)

CP1 planned a dashboard for counselling staff in CP2. The prototype has three views on the same model: a student view (a chat, with no bands or percentages and support links always shown), a counsellor view (bands, confidence, and text and voice weights), and a research view (the results in this report). An optional AI chat mode adapts its tone to the model's latest estimate, to demonstrate how detection could be used by an assistant; it is a demonstration, not an evaluated claim. A rule-based crisis check runs first and never reaches the language model.

## Limitation of the prototype app

The model was trained on three written answers and an interview of several minutes per person, labelled with DASS-21 scores for the past week. A short chat answer gives it far less to work with, so the app's estimate demonstrates that the pipeline runs end to end; it is not evidence of accuracy on short input. For this reason the app offers the DASS-21 next to the estimate and tells students to trust the questionnaire where the two differ.

## References

- Dietterich, T. G. (1998). Approximate statistical tests for comparing supervised classification learning algorithms. Neural Computation, 10(7), 1895-1923.
- Fast, E., Chen, B. and Bernstein, M. S. (2016). Empath: Understanding topic signals in large-scale text. CHI 2016.
- Gratch, J. et al. (2014). The Distress Analysis Interview Corpus of human and computer interviews. LREC 2014.
- Hartmann, J. (2022). Emotion English DistilRoBERTa-base. Hugging Face model card.
- Ji, S. et al. (2022). MentalBERT: Publicly available pretrained language models for mental healthcare. LREC 2022.
- McNemar, Q. (1947). Note on the sampling error of the difference between correlated proportions or percentages. Psychometrika, 12(2), 153-157.
- Pasad, A., Chou, J.-C. and Livescu, K. (2021). Layer-wise analysis of a self-supervised speech representation model. IEEE ASRU 2021.
- Pennington, J., Socher, R. and Manning, C. D. (2014). GloVe: Global vectors for word representation. EMNLP 2014.
- Radford, A. et al. (2023). Robust speech recognition via large-scale weak supervision. ICML 2023.
- Reimers, N. and Gurevych, I. (2019). Sentence-BERT: Sentence embeddings using Siamese BERT-networks. EMNLP 2019.
- Tsai, Y.-H. H. et al. (2019). Multimodal transformer for unaligned multimodal language sequences. ACL 2019.
- Yang, S.-w. et al. (2021). SUPERB: Speech processing Universal PERformance Benchmark. Interspeech 2021.
