# CTF ML Router and Cordis Plugin Demo

Public source snapshot for two independent projects:

- `ctf-agent-router/` — scripts and documentation for a CTF category/tool-family ML router.
- `cordis-plugin-demo/` — Electron desktop plugin demo and presentation page using Cordis.

## Dataset availability

Training, reference and candidate datasets, fitted model artifacts, raw challenge text, and prediction tables are not included in this public repository. They contain CTF material from several upstream sources with different or unresolved redistribution terms. The full local handoff is separate; review each source's license and attribution before sharing any data.

The ML scripts expect data files described in the local project documentation. To reproduce model metrics, obtain/prepare properly licensed data first and put it into the documented local paths. Candidate datasets are not the active training set. Do not use held-out sets for tuning.

## CTF ML Router

Read `ctf-agent-router/เริ่มตรงนี้_คู่มือรันโมเดล.md`, `README.md`, and `HOW_TO_RUN.md`. Windows quick start from that directory:

```powershell
.\run.bat setup
.\run.bat train
.\run.bat evaluate
.\run.bat cv
```

Tool-family targets are weak proxies inferred from technique tags; they are not observed tool-use records. Treat reported metrics as exploratory until reproduced with a fresh event-held-out test set.

## Cordis desktop demo

The demo source is in `cordis-plugin-demo/desktop-demo/`. `node_modules` is omitted; run these commands there:

```powershell
npm ci
npm test
npm start
```

Presentation page: `cordis-plugin-demo/presentation-site/index.html`.

## License

No blanket license is applied to this combined snapshot. Check each project's and upstream component's terms before reuse. In particular, code, challenge descriptions, assets, and dependency licenses may have separate rights.
