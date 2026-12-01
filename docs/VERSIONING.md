# Versioning

- **Package version** lives in `agent_sessions/_version.py` only (`pip install` and `agent-sessions --version` read it).
- **0.3.x** — cleanup and CLI structure (no feature churn).
- **0.4.0** — stable “generation v4” archive layout (docs, tests, CI, no research tree).
- **4.0.0** — same supported CLI; semver major marks the v4 generation for releases.

Experimental commands are listed in [EXPERIMENTAL.md](EXPERIMENTAL.md). They may change in minor releases.