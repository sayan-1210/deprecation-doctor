---
trigger: glob
globs: "frontend/**/*.tsx, frontend/**/*.ts, frontend/**/*.css, frontend/index.html"
description: "UI rules for the frontend"
---
# UI rules

- Follow docs/UI_SPEC.md exactly. Do not add pages, colours, fonts or animations.
- Every control has a visible label and a visible focus ring.
- Never use dangerouslySetInnerHTML.
- Every request has loading, empty, error and success states.
- Must work at 360px width without horizontal page scrolling.
