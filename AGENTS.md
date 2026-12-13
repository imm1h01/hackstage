<!-- BEGIN:nextjs-agent-rules -->

## This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->

<!-- BEGIN:nextjs-agent-upgrade -->

## Next.js upgrade reminders

Upgrade reminders emitted by this project's installed Next.js CLI during `next dev` or `next build` are part of the `experimental.agentUpgrade` workflow. Follow these reminders' instructions while respecting user instructions declining upgrades.

<!-- END:nextjs-agent-upgrade -->

# VYBE contributor instructions

- Work in the existing Next.js and FastAPI stack. Check Git status and the affected code first. Preserve unrelated work and stage only the intended changes.
- Use the root README for setup, deployment and data documentation. Keep API examples, schemas and typed contracts synchronized with actual responses.
- Keep UI copy in English and use the existing accessibility, theme and Phosphor icon conventions. Verify changed flows at their normal entry points.
- Keep private credentials and service bindings on the server. Maintain Firebase ownership checks and the simulator's authenticated gateway. Keep .env files, .idea directories and local virtual environments out of Git.
- Keep Intelligence a standalone HTTP API with typed Pydantic response models and Swagger/OpenAPI. Use uv with the checked-in lockfile. Keep documentation assets and data included in the container build.
- Maintain chronological cutoff isolation. Use trailing point-in-time features and completed targets. Keep retrospective boundaries and private labels out of the runtime calculation path.
- Use rolling-origin development backtests for model selection, tuning, ensemble weights and interval calibration. Keep the final holdout frozen. Regenerate forecasting artifacts through scripts/train_forecasting.py and keep independent experiments outside canonical data and artifacts.
- Version formulas, thresholds and score interpretation. Keep provenance, units, coverage and unavailable reasons in public contracts. Keep observed, synthetic and predicted values visibly distinct. Use deterministic numerical code for analytics and keep LLMs out of numerical calculations.
- Keep operational telemetry opt-in with bounded labels based on route templates. When adding a source or dependency, document provenance and relevant license or attribution in the root README.
- Run relevant lint, tests and build checks. After public API changes, regenerate and verify the integration kit. For forecasting changes, verify that adding observations after the cutoff cannot change the prior result. Report which checks actually ran.
- Commit and push when requested. Check the staged path list so unrelated working changes stay outside the commit.
