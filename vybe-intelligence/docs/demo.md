# Demo runbook

Start the backend using the [development commands](development.md). The routes below are relative to the versioned base URL, normally `http://127.0.0.1:8000/api/v1/intelligence`. Swagger is at [local Swagger](http://127.0.0.1:8000/docs).

Run the optional HTTP warm-up against the instance the demo will use:

```powershell
uv run --locked python -m scripts.warmup_demo --base-url http://127.0.0.1:8000/api/v1/intelligence
```

Replace `uv` with `.\.tools\uv.exe` where installed locally. Add `--extended` for ranking, Lifecycle summary and PCA routes. Warm-up shows latency and HTTP status per request and exits nonzero if any request fails. It uses the running server's caches.

## Verified sequences

| Sequence | Requests | Expected evidence at 2025-06-29 |
|---|---|---|
| Artist discovery | `/artists/vybe-076/intelligence` then `/artists/vybe-076/intelligence?include=recommendations&include=similarity` | Juno Flintlight's Breakout **58.46**, momentum **58.27**, persistence **100**, discovery and comparable research. Unified similarity covers the catalog; recommendation matching uses the same genre. |
| Viral risk | `/artists/vybe-012/intelligence?include=lifecycle&include=anomalies&include=recommendations` | Brindle Flintlight's isolated **9,001-stream** spike, **30.42%** drawdown and post-event monitoring action. |
| Conflicting evidence | `/artists/vybe-016/intelligence?include=full` | Brindle Starhollow's confirmed decline and experimental **+65.74%** 14-day growth projection, with an 80% interval of **+34.00% to +105.00%**. The forecast-monitoring action links the concurrent risks. |
| Relative market opportunity | `/catalog/overview?include=market&limit=3` then `/market/genres/Jazz` | Jazz is first by relative opportunity (**53.38**). Comparable aggregate growth is **−0.77%**, median artist growth is **+3.86%**, and **10 of 14** artists grew. |
| Historical and partial behavior | `/artists/vybe-001/intelligence?as_of=2025-04-01&include=forecast` then `/artists/vybe-076/intelligence?as_of=2025-06-30&include=activity&include=forecast` | The historical response withholds later evaluation evidence. The later response returns observed activity with an unavailable forecast. |

These are synthetic observations and experimental forecasts. Score and model intervals support a discussion of evidence and uncertainty. [Cross-service contract](../integration/CROSS_SERVICE_HANDOFF.md)
