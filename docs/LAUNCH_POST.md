# Launch post draft (for you to review and publish manually)

I built **Deprecation Doctor**, a small open-source web app and CI reviewer that checks Python snippets (`pydantic`, `pandas`, `numpy`, `sqlalchemy`) against a target library version and shows deprecated/removed APIs, replacements, and official documentation quotes.

**What makes it different:**
- **Facts come from data, wording comes from the LLM.** Deprecation/removal status comes from a verified, read-only SQLite symbol graph built from official migration guides and static wheel analysis — not LLM guesses.
- On an 80-case golden set across all 4 libraries, the graph pipeline hits **98.3% precision, 100% recall, and 100% citation validity**. On a 16-case stratified comparison against `gemini-3.1-flash-lite` alone, the LLM alone hit 46.2% precision (37.5% false positives on clean snippets) vs 100% for the graph pipeline.
- **No external vector database:** hybrid search runs locally from a 1.8 MB read-only SQLite file (`FTS5` BM25 + L2-normalized Gemini embeddings + NumPy cosine similarity + RRF fusion), fitting comfortably in Render's 512 MB free tier.
- Includes an offline PR reviewer (`python -m app.cli check`) that uses no LLM and no secrets.

Code: https://github.com/sayan-1210/deprecation-doctor
Live demo: `<add LIVE_URL after Render Blueprint setup>`

Feedback and PRs for more libraries or verified overrides are welcome!
