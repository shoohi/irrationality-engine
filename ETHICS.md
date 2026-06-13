# Ethics & Privacy

The Irrationality Engine collects responses from real people, so it is run as a
small piece of human-subjects research — held to the same basic standards even
though it is a student portfolio project.

## 1. No personally identifying information (PII)

- We never ask for, and never store, names, emails, IP addresses, or any other
  identifier that could point back to a real person.
- A participant is identified **only** by a random anonymous session UUID
  (`session_uuid`), generated in the browser session. It links a person's
  responses together within one sitting and nothing more.
- The database schema (`src/db.py`) has no column capable of holding PII.

## 2. Informed consent (before any experiment)

A consent screen is shown before the first stimulus. It states:

- **What the study is**: short behavioral-economics tasks (estimates and choices).
- **That it is anonymous**: no PII collected; only an anonymous session id.
- **That participation is voluntary**: they may stop at any time by simply
  closing the tab; partial data is not used in reported results.
- **Who is running it**: a student data-science portfolio project, with a
  contact for questions. (No deception about *who* is collecting the data.)

Participants must actively click to consent before continuing.

## 3. Use of framing / mild deception

The framing and decoy experiments rely on presenting information in a way
designed to bias the choice — this is the phenomenon under study. We do **not**
lie about facts, but we do withhold the *purpose* until the end, because telling
participants "we are testing whether wording changes your answer" would destroy
the effect. This is standard practice for bias research and is justified only
because (a) the risk to participants is negligible and (b) we fully debrief.

## 4. Debrief (after the experiments)

A debrief screen explains, for every experiment the participant saw:

- the effect being studied and what the "irrational" pattern is,
- that both conditions described identical underlying facts (where true),
- the original researchers, with citations,
- and reassurance that being influenced by these effects is normal.

Debriefing is the ethical counterpart to withholding purpose up front: the
participant leaves understanding exactly what happened and why.

## 5. Data handling

- Data is stored locally in SQLite (`data/engine.db`), which is gitignored and
  never committed.
- Synthetic/simulated participants (`src/simulate.py`) are tagged
  `status='simulated'` and can always be excluded from reported analyses, so
  they are never silently mixed with real responses.
- Because sampling is by self-selected web visitors (a convenience sample),
  results are reported with explicit caveats about sampling and self-selection
  bias rather than as population-level claims.

## 6. Scope / limitations of this ethics statement

This is a student project, not IRB-approved research. The protections above
(anonymity, consent, voluntary participation, debrief, negligible risk) follow
the spirit of human-subjects ethics and are appropriate to the minimal risk
involved, but no formal ethics-board review was performed.

_Contact for questions: (researcher contact email — fill in before publishing)._
