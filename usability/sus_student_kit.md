# MESA usability test (SUS): student sessions

**Before running any session: confirm with Dr. Teoh that ethics covers this (or submit a small amendment).**


**Web version:** the student survey is its own site, /survey/student. Online it runs on the Cloud Run service "mesa-survey" (`./deploy.sh survey`): people type the survey access code, answers go to the "usability" folder of the private bucket, and `./pull_data.sh` copies them to the "usability_online" folder in OneDrive. On your laptop: `MESA_SURVEY_DIR=<folder> uvicorn survey.server:app --port 8030`, then http://localhost:8030/survey/student (no code). /survey is the researcher page with both links, prep notes and live results. This file is the paper version of the same survey.

- **Who:** about 5 university students (they do not need to have taken part in the main study).
- **Where:** the student view of the live app, https://mesa-231562568592.us-central1.run.app/student
- **Model:** run the sessions on the demonstration model. Before the first session, deploy it with `PUB_MODELS=models_demo PUB_RESULTS=results_demo ./deploy.sh` (the page shows a "Demo model" banner); redeploy the real model with `./deploy.sh` after the last session.
- **Time:** about 15 minutes per person.
- **What is recorded:** only the questionnaire answers below, under a code (S01, S02, ...). No names, no audio, nothing typed into the app (the app does not store it).

## Facilitator checklist

1. About 2 minutes before the session, open the student view and run one guided check-in yourself. The first summary after the server has been idle takes up to a minute; doing it first means the participant does not wait.
2. Read the information line and get verbal agreement.
3. Give them the persona card. **They type the persona's answers, not their own feelings.** This keeps the test about the interface and avoids a real person receiving an unvalidated screening result.
4. Read each task aloud. Do not help unless they are stuck for more than 2 minutes (note it if you do).
5. After the tasks, hand over the questionnaire.

## Information line (read aloud)

"This is a test of the app's design, not of you. You will use a demonstration version with made-up answers, so please don't type anything about yourself. It takes about 15 minutes, you can stop at any time, and only your questionnaire answers are kept, under a code, without your name."

## Persona card (give to the participant)

> You are **Aina**, a second-year student. Use these answers when the app asks:
> - How is today going: **Okay**
> - Feelings over the past two weeks: "Busy with assignments and a bit tired, but managing."
> - Biggest source of stress: "My final-year project deadline next month."
> - A recent difficult situation: "I missed a group meeting and felt guilty, so I messaged them to apologise."
> - DASS-21: answer as you imagine Aina would (mostly 0 and 1, a few 2s on stress).

## Tasks (read one at a time)

| # | Task | Done without help? | Notes |
|---|---|---|---|
| T1 | "From the home page, start a guided check-in as a student and answer as Aina." | Yes / No | |
| T2 | "Before the summary, change Aina's last answer." | Yes / No | |
| T3 | "Find where the app suggests places to get support." | Yes / No | |
| T4 | "Make the text larger and turn on read-aloud." | Yes / No | |
| T5 | "Take the DASS-21 (answer as you think Aina would) and compare it with what MESA picked up." | Yes / No | |
| T6 | "Start the breathing exercise, then stop it partway." | Yes / No | |

## Questionnaire

**Code:** S____ &nbsp;&nbsp; **Year of study:** ____ &nbsp;&nbsp; **Used a mental health app before?** Yes / No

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

**A.** What did you like most?

**B.** What was confusing or should change?

## After the sessions

Add each person's answers to the shared CSV described in `sus_counsellor_kit.md` ("After the sessions"), with codes S01, S02, ... The scorer reports students and counsellors separately.
