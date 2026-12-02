# MESA usability test (SUS): counsellor sessions

**Before running any session: confirm with Dr. Teoh that ethics covers this (or submit a small amendment). Counsellors are university staff, not students, so they sit outside the approved participant group.**


**Web version:** the counsellor survey is its own site, /survey/counsellor. Online it runs on the Cloud Run service "mesa-survey" (`./deploy.sh survey`): people type the survey access code, answers go to the "usability" folder of the private bucket, and `./pull_data.sh` copies them to the "usability_online" folder in OneDrive. On your laptop: `MESA_SURVEY_DIR=<folder> uvicorn survey.server:app --port 8030`, then http://localhost:8030/survey/counsellor (no code). /survey is the researcher page with both links, prep notes and live results. This file is the paper version of the same survey.

- **Who:** 3 to 5 counsellors (or trainee counsellors / psychology staff).
- **Where:** the counsellor view of the live app, https://mesa-231562568592.us-central1.run.app/counsellor
- **Model:** the demonstration model, as for the student sessions (`PUB_MODELS=models_demo PUB_RESULTS=results_demo ./deploy.sh` before, `./deploy.sh` after). The results are not meant to be accurate; the session tests whether the output is understandable and useful.
- **Time:** about 20 minutes per person.
- **What is recorded:** only the questionnaire answers below, under a code (C01, C02, ...). No names. The voice clip in T3 is analysed and deleted by the app; nothing typed or recorded is stored.

## Facilitator checklist

1. About 2 minutes before the session, open the counsellor view and run one analysis yourself so the models are loaded.
2. Read the information line and get verbal agreement.
3. Give them the two case cards. **The cases are made up; they should not enter anything about a real student.**
4. Read each task aloud. Do not help unless they are stuck for more than 2 minutes (note it if you do).
5. After the tasks, hand over the questionnaire. Ask the open questions out loud as well and note what they say.

## Information line (read aloud)

"This is a test of the app's design, not of you. MESA is a research proof of concept that estimates DASS-21 severity bands from what a student writes and how they sound. You will use a demonstration version with two made-up cases, so please don't enter anything about a real student. It takes about 20 minutes, you can stop at any time, and only your questionnaire answers are kept, under a code, without your name."

## Case cards (give to the participant)

> **Case A** (reference "Case A"), written answer:
> "Busy with assignments and a bit tired, but managing. My final-year project is due next month, so I've been sleeping later than usual, but I still see my friends on weekends."

> **Case B** (reference "Case B"), to be read aloud into the microphone:
> "Honestly it's been a rough few weeks. I can't really focus in class, I keep worrying about failing, and most nights I lie awake thinking about everything I haven't done. I've stopped going out because I just feel tired all the time."

## Tasks (read one at a time)

| # | Task | Done without help? | Notes |
|---|---|---|---|
| T1 | "From the home page, open the counsellor screening tool." | Yes / No | |
| T2 | "Analyse Case A's written answer, using 'Case A' as the reference." | Yes / No | |
| T3 | "Start a new assessment. Read Case B aloud as a voice recording (no typing), using 'Case B' as the reference, and analyse it." | Yes / No | |
| T4 | "For Case B, find the estimated band for stress and how strongly the model leans towards it." | Yes / No | |
| T5 | "Find how much the words and the voice tone each counted." | Yes / No | |
| T6 | "Find what the app heard in the recording." | Yes / No | |
| T7 | "Find the referral options you could give the student." | Yes / No | |
| T8 | "Go back to Case A's result without analysing it again, then clear the history." | Yes / No | |

## Questionnaire

**Code:** C____ &nbsp;&nbsp; **Role:** ____ &nbsp;&nbsp; **Years in counselling:** ____ &nbsp;&nbsp; **Used a screening tool or app before?** Yes / No

Rate each statement: 1 = Strongly disagree, 5 = Strongly agree.

| # | Statement | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|---|
| 1 | I think that I would like to use this system frequently. | | | | | |
| 2 | I found the system unnecessarily complex. | | | | | |
| 3 | I thought the system was easy to use. | | | | | |
| 4 | I think that I would need the support of a technical person to be able to use this system. | | | | | |
| 5 | I found the various functions in this system were well integrated. | | | | | |
| 6 | I thought there was too much inconsistency in this system. | | | | | |
| 7 | I would imagine that most people would learn to use this system very quickly. | | | | | |
| 8 | I found the system very cumbersome to use. | | | | | |
| 9 | I felt very confident using the system. | | | | | |
| 10 | I needed to learn a lot of things before I could get going with this system. | | | | | |

Items 1 to 10 are the System Usability Scale (Brooke, 1996), used unchanged.

**Counsellor questions** (same 1 to 5 scale; reported separately, not part of the SUS score)

| # | Statement | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|---|
| E1 | I understood what the estimated bands meant. | | | | | |
| E2 | I could tell how certain the model was about each result. | | | | | |
| E3 | Seeing how much the words and the voice each counted helped me judge the result. | | | | | |
| E4 | A result like this would be a useful starting point for a conversation with a student. | | | | | |

**A.** What did you like most?

**B.** What was confusing or should change?

**C.** What would you need to see before you trusted a result like this?

**D.** Where, if anywhere, would a tool like this fit in your work (for example intake, follow-up, outreach)?

## After the sessions (both groups)

Type every person's answers, students and counsellors, into one CSV (keep it with the study data in OneDrive, not in git). The code prefix sets the group: S = student, C = counsellor. Counsellor questions E1 to E4 go in extra columns, left blank for students:

```
code,q1,q2,q3,q4,q5,q6,q7,q8,q9,q10,e1,e2,e3,e4
S01,4,2,5,1,4,2,5,1,4,2,,,,
C01,4,2,4,2,4,2,4,2,4,2,4,3,4,4
```

Then run:

```
python usability/score_sus.py "<path to>/sus_responses.csv"
```

It prints each person's SUS score (0 to 100), then the mean with a 95% bootstrap interval and the adjective rating (Bangor et al., 2009) for students and counsellors separately, plus the mean of each counsellor question. A score above 68 is above the average across published studies (Sauro, 2011). With 3 to 5 people per group, report the groups separately and treat the intervals as wide.
