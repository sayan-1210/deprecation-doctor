---
name: release
description: Use when publishing the repository, deploying, or tagging a version.
---
# Release

1. quality-gate and security-audit pass on a clean clone.
2. CI is green on main (`gh run watch`).
3. Deploy follows docs/DEPLOYMENT.md.
4. Run the smoke test against LIVE_URL.
5. Fill README.md from docs/README_TEMPLATE.md with real values only. Remove any line you cannot back up.
6. Every link and command in the README works.
7. `gh release create v1.0.0` with notes that include known limitations.
