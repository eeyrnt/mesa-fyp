# MESA usability test (SUS): session kit

**Before running any session: confirm with Dr. Teoh that ethics covers this (or submit a small amendment).**

- **Who:** 5 to 8 university students (they do not need to have taken part in the main study).
- **Where:** the live demo app, https://mesa-231562568592.us-central1.run.app. It runs the demonstration model trained on synthetic data. Never use the model trained on participant data.
- **Time:** about 20 minutes per person.
- **What is recorded:** only the questionnaire answers below, under a code (U01, U02, ...). No names, no audio, nothing typed into the app (the app does not store it).

## Facilitator checklist

1. About 2 minutes before the session, open the student view and run one guided check-in yourself. The first summary after the server has been idle takes up to a minute; doing it first means the participant does not wait.
2. Give the participant the information line and get verbal agreement.
3. Give them the persona card. **They type the persona's answers, not their own feelings.** This keeps the test about the interface and avoids a real person receiving an unvalidated screening result.
4. Read each task aloud. Do not help unless they are stuck for more than 2 minutes (note it if you do).
5. After the tasks, hand over the questionnaire.

## Information line (read aloud)

"This is a test of the app's design, not of you. You will use a demonstration version with made-up answers, so please don't type anything about yourself. It takes about 20 minutes, you can stop at any time, and only your questionnaire answers are kept, under a code, without your name."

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
| T2 | "Find where the app suggests places to get support." | Yes / No | |
| T3 | "Make the text larger and turn on read-aloud." | Yes / No | |
| T4 | "Go to the counsellor view and analyse Aina's first answer." | Yes / No | |
| T5 | "In the counsellor result, find how much the words and the voice tone each counted." | Yes / No | |
| T6 | "Go back to the student view, finish a check-in as Aina, then take the DASS-21 (answer as you think Aina would) and compare it with what MESA picked up." | Yes / No | |
| T7 | "Start the breathing exercise, then stop it partway." | Yes / No | |
| T8 | "Before the summary, change Aina's last answer." | Yes / No | |

## Questionnaire

**Code:** U____ &nbsp;&nbsp; **Year of study:** ____ &nbsp;&nbsp; **Used a mental health app before?** Yes / No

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

Type each person's answers into a CSV (keep it with the study data in OneDrive, not in git):

```
code,q1,q2,q3,q4,q5,q6,q7,q8,q9,q10
U01,4,2,5,1,4,2,5,1,4,2
```

Then run:

```
python usability/score_sus.py "<path to>/sus_responses.csv"
```

It prints each person's SUS score (0 to 100), the mean with a 95% bootstrap interval, and the adjective rating (Bangor et al., 2009). A score above 68 is above the average across published studies (Sauro, 2011).
