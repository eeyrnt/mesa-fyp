# Heuristic evaluation of the MESA prototype

**Method.** Expert walkthrough of the deployed prototype (demo model, https://mesa-231562568592.us-central1.run.app) against Nielsen's (1994) ten usability heuristics, carried out on 26 November 2026 in Chrome on macOS. Tasks covered: home page; a full guided check-in in the student view; one text analysis in the counsellor view; the research view; the accessibility panel. Each problem is rated on Nielsen's severity scale:

| Rating | Meaning |
|---|---|
| 0 | Not a usability problem |
| 1 | Cosmetic: fix if time allows |
| 2 | Minor: low priority |
| 3 | Major: important to fix |
| 4 | Catastrophe: must fix before release |

**Limitation.** One evaluator (the developer). Nielsen recommends 3 to 5 independent evaluators, because a single evaluator typically finds about a third of the problems. Two coursemates repeating this checklist would strengthen it.

## Problems found

| # | Heuristic | View | Problem | Evidence | Severity | Suggested fix |
|---|---|---|---|---|---|---|
| 1 | H1 Visibility of system status | Student | The summary took **57 seconds** on the first check-in, with only a "..." typing indicator. Users are likely to think it froze. | Cloud Run log: `POST /predict` 200 in 57.2 s (cold start: the model loads on the first request). Later requests took about 1 s. | 3 | Load the model when the server starts, or show "This can take up to a minute the first time", or keep one instance warm during test sessions. |
| 2 | H2 Match between system and real world | Student | A scripted acknowledgement misread the answer: "I talk to friends and go for walks when it gets too much" got "Feeling disconnected from people is hard." In a wellbeing tool, a wrong empathic reply can feel invalidating. | Guided check-in, question 3. | 3 | Tighten the keyword rule (the word "friends" alone should not trigger loneliness), and fall back to a neutral thank-you when no rule clearly matches. |
| 3 | H2 / H4 Consistency | Student | The same acknowledgement ("Uni workload can pile up fast...") was given twice in a row, so the chat feels robotic. | Questions 1 and 2. | 2 | Do not reuse an acknowledgement already shown in the session. |
| 4 | H2 Match / trust | Counsellor | Results show "confidence 100%" from a small, uncalibrated model. Counsellors may over-trust it (automation bias). | Text-only analysis: Depression "Normal, confidence 100%". | 2 | Label it "model probability", or show high / medium / low with a note that probabilities are not calibrated. |
| 5 | H1 Visibility of system status | Student | No explicit progress count in the guided check-in. Text cues exist ("Next one", "Last one"). | Guided check-in. | 1 | Add "Question 2 of 3". |
| 6 | H4 Consistency | Counsellor | Band percentages can add up to 101% because of rounding. | Anxiety: 4% + 31% + 66%. | 1 | Round so they sum to 100, or show one decimal place. |
| 7 | H2 Match | Research | "Leans on voice / text" is ambiguous: it describes the fusion weight, not which input scored better. | Research view, insights cards. | 1 | Rename to "Fusion weight leans on" (already done in the insights report). |
| 8 | H3 User control and freedom | Student | A sent answer cannot be edited. Users can skip a question but not correct one. | Guided check-in. | 1 | Allow editing the last answer before the summary. |

## What works well

| Heuristic | Observation |
|---|---|
| H1 Visibility | Clear "Demo model" banner on every view, so nobody mistakes demo output for a real result. |
| H3 User control | "Skip this one" on every question, "Check in again" at the end, and Escape closes the accessibility panel. |
| H5 Error prevention | The counsellor reference field says "no names or ID numbers"; Analyse appears only once there is input. |
| H6 Recognition over recall | Mood answers are one-tap choices, and each question stays visible while answering. |
| H7 Flexibility | Type or speak; guided or AI chat; vision and hearing presets; keyboard shortcuts (Enter to send). |
| H8 Minimalist design | The student summary uses plain words ("Within the usual range", "Signs worth talking about") with no scores or percentages, as designed. |
| H10 Help | Support lines (Befrienders, MMHA, Sunway counselling, 999) are always shown, and every result states it is not a diagnosis. |

## Fixes made after the evaluation

| # | Fix | Status |
|---|---|---|
| 1 | The model loads in the background when the student or counsellor page opens (`POST /api/warm`), and after 8 s the chat says "Still working on it. The first check after a quiet spell can take up to a minute." | Fixed |
| 2 | Acknowledgement rules use whole words, check loneliness words before workload, have a coping rule, and fall back to a neutral thank-you. | Fixed |
| 3 | An acknowledgement is never repeated within a session. | Fixed |
| 4 | Counsellor view shows "model leaning: high / medium / low" and "Model probabilities, not calibrated." | Fixed |
| 5 | Each guided question shows "Question N of 3". | Fixed |
| 6 | Percentages are rounded with the largest-remainder method, so they sum to 100. | Fixed |
| 7 | Research view says "Fusion weight leans on". | Fixed |
| 8 | Before the summary, the student can choose "Change my last answer". | Fixed |

New since the evaluation (not yet evaluated): the DASS-21 inside the app with the model estimate next to it, stepped suggestions, three guided activities, spoken answers transcribed locally with Whisper so the text model reads them, and the crisis check applied to spoken words. The SUS sessions (T6 to T8) cover these.

## Not evaluated

Error states (microphone permission denied, network loss), mobile layouts and screen-reader use were not tested in this walkthrough. They should be covered in the SUS sessions or listed as future work.

## Summary

8 problems: 2 major (cold-start delay, mismatched acknowledgement), 2 minor and 4 cosmetic. No catastrophic problems. The two major issues should be fixed before the SUS sessions, because both affect first impressions, which SUS scores are sensitive to.
