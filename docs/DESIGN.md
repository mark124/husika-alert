# Design — Husika Alert: the behavioral early-warning engine

**Core idea:** ICPAC produces excellent early-warning *science*. Husika Alert adds the missing layer — it turns a forecast into a message a real person will **act on**, using behavioral science + trusted (faith/community) messengers, and it makes the recommended action **effortless**. A human officer approves before anything is sent.

> One line for judges: *"We don't just translate the warning — we engineer it to change behavior, using the levers that actually move East African communities: memory of past disasters, what your neighbors are doing, the voice of your faith leader, and a single easy action."*

---

## Why this wins (evidence, not vibes)

- **Trusted messenger is the #1 lever.** In sub-Saharan Africa, **76% trust religious institutions** vs 51% health systems, 44% government. During the 2014–16 Ebola response, scripture-based messages *delivered by faith leaders* measurably increased safe behavior where official channels failed. → Every Husika alert can be authored for / attributed to a local faith or community leader.
  - Sources: Sierra Leone Ebola & faith leaders (medRxiv 2023 / PMC12451959); DRR in faith institutions (PMC11151351); religious leaders vs hypertension, rural Tanzania (PMC9214778).
- **Behavioral nudges beat plain facts.** The **EAST** framework (UK Behavioural Insights Team) — **E**asy, **A**ttractive, **S**ocial, **T**imely — is the design backbone. Husika operationalizes all four.
- **The gap is the last mile, not the science.** ICPAC forecasts are strong; deaths/losses come from warnings that don't reach, aren't understood, or don't convert to action.

---

## The four nudge levers (what the AI composes into every alert)

| Lever | Behavioral principle | Where the content comes from |
|---|---|---|
| **1. "Remember last time"** | Availability heuristic + loss aversion — a vivid past disaster motivates more than a probability. | **Real feature:** match the current forecast signal to the most similar **past event** in a historical event catalogue (ICPAC has an event-catalogue effort, `e4drr`). Cite what happened last time. |
| **2. "Your neighbors already did this"** | Social proof / social norms — people follow the visible behavior of their group. | Uptake stats per ward/village (in a real deployment, tracked from responses; in the demo, from a community-adoption table). Only ever stated when true. |
| **3. "From Pastor/Imam ___"** | Messenger effect + the 76% trust in faith institutions. | Alert is authored in the voice of, and attributed to, a registered local faith/community leader. Optional Friday-prayer / Sunday-service version. |
| **4. "Do one thing: ___"** | EAST-Easy — remove friction; one concrete default action; one-tap help. | The action is a single, specific, locally-feasible step, plus a reply/callback path ("Reply YES", a number, the nearest market/clinic/water point). |

**Guardrail (critical):** every alert is **grounded** in the real ICPAC data and the event catalogue. The AI may *frame* and *motivate*, but it may **never invent a hazard, a statistic, or a past event.** Social-proof numbers are only used when present in the data. This "grounded persuasion" is both an ethical line and a technical differentiator — we'll show a faithfulness check in the demo.

---

## Who each alert is tailored for (audiences)
The same detected risk produces different messages for different people — this is a lot of the "AI creativity" score:
- **Smallholder farmer** — planting/harvest timing, seed choice, de-stocking.
- **Pastoralist / herder** — water points, pasture, herd movement, market timing.
- **Community health worker** — disease risk that follows the hazard (e.g. flood → cholera).
- **Local disaster/early-warning officer** — the technical briefing + approve/edit/broadcast controls.

Each also gets: the right **language** (English + Swahili + a local language), the right **reading level** (plain, short), and the right **channel** (SMS / WhatsApp / a spoken-radio script).

---

## "Make it easy" — applied twice
1. **Easy for the community (end user):** one action, one reply, friction removed. This is EAST-Easy and it's non-negotiable in every message.
2. **Easy for the operator (the officer) and for us (the build):** one screen — a detected risk on the left, the ready-to-send alerts on the right, an **Approve** button. No configuration marathon. We keep the build small and real: fake the outer edges (live SMS billing, nationwide scale), make the **core** genuinely work end to end.

---

## What actually runs (the pipeline)
```
Real ICPAC data (CHIRPS rainfall / Hazards-Watch / Drought-Watch)
        │   1–2 pilot districts (e.g. Turkana KE, a flood-prone Ethiopian woreda)
        ▼
[1] Risk detector ─ simple, defensible thresholds (rainfall anomaly / SPI / flood signal)
        ▼
[2] Historical analog ─ "this looks like <past event>; last time: <impact>"   ← real event lookup
        ▼
[3] Nudge composer (LLM) ─ per audience, per language, grounded, with the 4 levers + 1 easy action
        ▼
[4] Officer review UI ─ approve / edit / reject   ← human-in-the-loop (reuses RowSet Actions pattern)
        ▼
[5] Delivery preview ─ SMS / WhatsApp / radio-script mockups (simulated send)
```

## Honest scope for 14 days
- **Real:** the data ingest for 1–2 districts, the risk rule, the historical-analog lookup, the grounded multi-audience/multilingual nudge generation, the review UI, the faithfulness check.
- **Simulated (clearly labeled):** the actual SMS/WhatsApp gateway send, neighbor-uptake percentages, nationwide scale.
- We will **say plainly** in the docs what is real vs simulated. Judges reward honesty; a faked live-SMS claim that breaks on stage loses.
