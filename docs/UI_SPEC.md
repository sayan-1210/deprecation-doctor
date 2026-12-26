# UI: minimal and friendly

## Layout
One centred column, max width 760px. Header: "Deprecation Doctor", links to Evals and GitHub. Two tabs: **Check code** (default), **Ask the docs**.

### Check code
1. One line: "Paste Python code. See what's outdated in your library version."
2. Library select and Version select (default latest)
3. Large monospace textarea, label "Your code", character counter
4. Buttons: **Check code** (primary), **Try an example**
5. Small note: "Code is sent to Google's Gemini API, which may use free-tier input to improve its products. Don't paste secrets or private code."
6. Results: summary line ("2 removed, 1 deprecated"), one card per finding (badge with text, line, symbol, replacement, explanation, source link and quote), then suggested code as a diff with a Copy button

### Empty, loading, error
- No findings: "No known issue found for <library> <version>. This does not prove the code is correct."
- Loading: disable button, "Checking..."; after 4 s add "The free server is waking up. This can take about a minute."
- Errors in plain words with what to do next; keep the user's code.

## Style
System font stack; monospace for code. Light and dark via prefers-color-scheme.
Light: bg #ffffff, text #1a1a1a, muted #5f6368, border #e3e3e3, accent #2563eb. Dark: bg #111214, text #ececec, muted #a0a4aa, border #2c2e33, accent #7aa2ff.
Status colours always paired with text: removed red, deprecated amber, legacy gray, possible dashed border. 8px spacing grid, 8px radius, no gradients, no shadows, no animation beyond a spinner.

## Accessibility
Keyboard usable, Ctrl/Cmd+Enter submits, results announced with aria-live, contrast at least 4.5:1, works at 360px.

## Evals page
Small table of metric, score, target, date, commit. A list of failing cases.
