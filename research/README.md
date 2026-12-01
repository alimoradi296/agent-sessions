# Research archive

This directory is **not** end-user documentation. It holds product hypothesis screens, synthetic evaluation write-ups, and the long October 2026 decision log moved off `main` docs so the public tree stays readable.

| Path | Contents |
|------|-----------|
| [product-direction.md](product-direction.md) | Full product comparison and close/reopen notes |
| [roadmap-archive.md](roadmap-archive.md) | Previous megatable roadmap |
| [evaluation-index.md](evaluation-index.md) | Index of evaluation docs |
| [screens/](screens/) | `*-screen.md` — one file per screened product lead |
| [evaluations/](evaluations/) | Probes, benchmarks, and comparison write-ups |

Related **code** probes remain under `examples/evaluate_*.py` and `examples/probe_*.py` because the unittest suite imports them. Treat those scripts as research harnesses, not shipped CLI features.

Do not move private export paths or real session IDs into these files. Synthetic IDs only.