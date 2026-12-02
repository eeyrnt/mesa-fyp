# Accessibility: why it matters and how MESA is designed for it

Draft for Chapter 1 (background, significance), Chapter 2 (a short literature subsection) and Chapter 3 (design decisions). Follows Dr. Teoh's advice: link the design to evidence that students with disabilities carry a higher mental health burden.

## The story for the poster and the report

Students with disabilities report more depression and anxiety than their peers, yet digital mental health tools are often hard for them to use. MESA is designed so that the people most likely to need a screening aid are not shut out of it: it can be used by typing or by speaking, everything can be read aloud, text can be made larger, and colours meet contrast standards for low vision.

Accessibility is a design motivation in this project, not a tested claim: no participants with disabilities were specifically recruited or evaluated. State this in the limitations.

## Literature (check each against the full text before citing)

| Source | Type | What it shows | Use it for |
|---|---|---|---|
| Solís García, P., Real Castelao, S. and Barreiro-Collazo, A. (2024). Trends and challenges in the mental health of university students with disabilities: A systematic review. *Behavioral Sciences*, 14(2), 111. doi:10.3390/bs14020111 | Peer-reviewed systematic review (PRISMA, 16 studies) | Students with disabilities show a significantly higher prevalence of depression, anxiety, self-injury and suicidal risk than peers; the evidence base is small. | Main citation for the higher burden |
| University of the Western Cape (2026). UWC study reveals high levels of depression and PTSD among students with disabilities (news release, link from Dr. Teoh). Study by A.-J. Viljoen, supervised by Prof. A. Padmanabhanunni. | University news; study ongoing, not yet peer reviewed | 229 undergraduates with disabilities at three South African universities: over 80% screened positive for depression, 74% for probable PTSD, 69% reported loneliness. | A vivid recent example; cite as news, alongside the review |
| Saban, S. (2021). *Trauma and fortitude amongst undergraduate students with disabilities*. Master's thesis, University of the Western Cape. | Thesis | Trauma exposure and PTSD among students with disabilities. | Optional supporting source |
| Aguilar, O. and Lipson, S. K. (2020 or 2021). A public health approach to understanding the mental health needs of college students with disabilities: Results from a national survey. *Journal of Postsecondary Education and Disability* (year and journal to confirm). | Peer-reviewed survey, about 93,000 US students | Students with disabilities had significantly higher rates of mental health problems. | Large-sample evidence; confirm details first |
| Khan and Seo (2025, arXiv:2503.07415). Digital mental health tracking services with and for the blind community. | Preprint (HCI) | Blind users are excluded by inaccessible mental health apps, including their community features. | Gap: mental health apps are often inaccessible |
| Mora et al. (2026). Systematic review of mHealth apps for blind and low-vision users. *JMIR mHealth and uHealth*, e85809 (full author list to confirm). | Peer-reviewed systematic review | No identified app specifically targeted mental health for blind or low-vision users; accessibility is uneven. | Gap statement |
| W3C (2023). *Web Content Accessibility Guidelines (WCAG) 2.2*. | Standard | 4.5:1 text contrast (1.4.3) and 3:1 for controls and graphics (1.4.11). | The standard the design is measured against |

## How the design answers it (Chapter 3)

| Need | MESA feature | Where |
|---|---|---|
| Low vision | Large-text preset; high-contrast preset; body text 16 to 18 px by default, no text below about 13.6 px | Accessibility panel; collect/static/style.css, api/static/app.html |
| Low vision, colour | Text contrast 4.5:1 or higher everywhere (measured); control outlines raised from 1.4:1 to 4.0:1 to meet WCAG 1.4.11 | `--edge` in collect/static/style.css |
| Blind or reading difficulty | Read-aloud button on every message and a read-aloud preset; in data collection, "Read everything aloud" mode reads each screen and the DASS-21 can be answered with keys 0 to 3 | api/static/app.js, collect/static/survey.js |
| Cannot type easily (motor) | Answer by voice; spoken answers are transcribed, so both the words and the voice are used | Student chat, ml/transcribe.py |
| Deaf or hard of hearing, or cannot speak | Every step can be done by typing; hearing preset adds visual alerts | Student chat, accessibility panel |
| Motion sensitivity, anxiety | Reduce-motion preset stops animations; the breathing guide stays still | Accessibility panel |
| Discoverability | The chat's first message points to the Accessibility settings | api/static/app.js |

Link to the research (Part 1): because the text-only and speech-only models are each evaluated, the results show what accuracy a user gets if they can only type or only speak. This is the research reason accessibility belongs in a detection study and not only in the interface.

## Measured contrast (local app, dark theme, 30 Nov 2026)

- All visible text on the home, student and research pages: 4.5:1 or higher.
- Chat text over the bright background ribbon (worst case): 11.8:1; secondary text 7.4:1.
- Control outlines: 1.4:1 before, 4.0:1 after.
- Read-aloud icon: 8.6:1.
