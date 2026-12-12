# VYBE Lab audit

This report records the original Lab audit. See the [final release audit](FINAL_AUDIT_REPORT.md) and [Frontend integration](FRONTEND_INTEGRATION.md#recruitment) for current Recruitment behavior.

## Initial findings

| Priority | Module | Initial state |
| --- | --- | --- |
| P0 | AI Studio | The Lab route only saved a draft in the browser. The supplied archive has a JavaScript strategy engine, provider adapters, validation and tests. |
| P0 | Arena | The page was a Label Simulator benchmark table. There was no A&R Draft, mission scoring, or game history. |
| P0 | Integration | Discover did not pass the selected artist into Lab. There was no reviewable AI Studio handoff to the simulator. The Intelligence and simulator catalogs use distinct IDs. |
| P1 | Simulator | The FastAPI engine already implements financial validation, weekly settlement, seasons and isolated saves. The UI needs imported-plan review, artist metrics, and clearer confirmation. |

The Next.js workspace uses Firebase-authenticated routes and a server-only gateway to the existing simulation engine. Provider credentials and virtual transactions need to stay on their respective server boundaries.

## Changes delivered

| Module | Repair and implementation |
| --- | --- |
| AI Studio | Integrated the supplied JavaScript strategy engine and provider adapters. The authenticated API loads artist and trend evidence, validates provider responses and labels template fallback. Studio supports concept selection, full strategies, content ideas, calendars, trend intelligence, campaign evaluation and section-by-section regeneration. |
| Label Simulator | Preserved the engine, financial checks, weekly settlement, seasons and per-account saves. Added signing from Discover, a reviewable Studio import, editable goals and channel amounts, explicit confirmation before spending, and objective and concept details in campaign history. The imported allocation stays with its original artist. |
| Arena | Added A&R Draft with three missions and three distinct fictional candidates per mission, score reveal after submission, ranks, achievements, a personal leaderboard and recovery after conflicting requests. The existing label benchmarks are still accessible in Arena. |
| Shared integration | Discover opens Studio or Simulator with the selected artist. Studio transfers the artist, objective, concept, budget and duration to a review in Simulator. Studio, Arena and the Simulator gateway use the existing Intelligence and simulator data sources. |

Studio computes percentages and euro amounts in JavaScript. The handoff groups channel percentages and apportions the whole-euro total by largest remainder. The simulator validates affordability and settles all transactions in Python. Its growth model uses the listener baseline, channel fit, diminishing returns, saturation risk, reputation and a seed. Weekly growth drives simulated streams and campaign finances. The selected objective and concept are recorded as campaign context. Arena calculates scores separately from the simulator and AI providers using the three mission formulas.

## Verification

| Check | Result |
| --- | --- |
| `npm run lint` and `npm run build` | Passed. Next.js generated all three Lab routes with the current App Router setup. |
| `npm test` | 30 passed, 0 failed. Coverage includes AI validation and fallback, exact budget allocation, transfer validation, Arena scoring and ties, concurrent submissions and account isolation. |
| Label Simulator startup | Passed. The updated FastAPI process answered locally on port 8001. |
| Protected navigation | Passed on the production build in Chrome using an isolated Firebase fixture. Unauthenticated users were redirected from Lab tools and denied by their APIs. Account registration opened Dashboard and Discover. |
| Discover → Studio | Passed. Maya Rivers loaded from Discover, concept selection and campaign generation completed, budget regeneration retained the campaign identity, and all four additional Studio outputs rendered. |
| Studio → Simulator | Passed. Fresh balance was €100,000. Signing and switching artists preserved the Studio allocation for the original artist. An overspend was rejected and confirmation deducted €6,000 once. Four weekly turns completed the campaign, and the saved objective and concept survived reload. |
| Arena | Passed. All three missions rendered three candidates each. Answers appeared after submitting. The result, achievement and leaderboard entry survived starting a new draft. Studio and Arena fit a 390 px mobile viewport, and Chrome reported no browser errors in the verified flow. |

## Deployment and verification limits

- The AI integration is ready for server-side `GEMINI_API_KEY` or `OPENAI_API_KEY`. Browser verification exercised template generation. A live provider call and production Firebase sign-in require the corresponding external configuration.
- Discover demo listener baselines are synthetic. Signing an artist from a live Intelligence backend requires a country, monthly listener baseline, breakout score and all six normalized metrics. The live Intelligence backend was outside the test fixture.
- Studio drafts are stored in the signed-in user's browser. A transfer stays in the same tab. Studio can generate longer campaigns, and Simulator accepts up to 84 days and whole euros. Section regeneration has a dedicated button, with no free-form revision field in the current UI.
- Arena persists per-account scores on a filesystem that supports hard links. Its leaderboard is personal to the current instance. Deployments need persistent writable directories for both Arena and Simulator saves. Studio's request limits are per application process.
