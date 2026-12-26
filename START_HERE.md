# Start here (for you, not the agent)

Do these once. After that, paste PROMPT.md into Antigravity.

## 1. Install (your computer)
- Antigravity (desktop app), signed in
- Git, GitHub CLI (`gh`), Python 3.12, Node.js LTS

## 2. Accounts and keys (only you can create these)
| What | Where | What you copy |
|---|---|---|
| GitHub | github.com | run `gh auth login` in a terminal |
| Gemini API key | aistudio.google.com | the key (project with NO billing, so it cannot charge you) |
| Qdrant Cloud free cluster | cloud.qdrant.io | cluster URL and API key |
| Render (Hobby, free) | render.com, sign in with GitHub | nothing yet |

## 3. Prepare the folder
1. Unzip. Open the `deprecation-doctor` folder. `.agents`, `.env.example` and `.gitignore` are hidden files: turn on "show hidden files" to check they are there.
2. Copy `.env.example` to `.env` and fill in the three values. Never paste keys into the chat.
3. In Antigravity, open this folder as a project.

## 4. Permissions (so it rarely stops to ask)
In Project Settings:
- Security preset: **Custom**
- Terminal command auto execution: **Proceed in Sandbox**
- Sandbox mode: **On**
- Outside-folder file access: **Always Ask** (keep)
- Artifact review policy: **Always Proceed**
- Network access rules, allow: github.com, pypi.org, files.pythonhosted.org, registry.npmjs.org, generativelanguage.googleapis.com, your Qdrant host, onrender.com, and the documentation sites in docs/DATA_PIPELINE.md
- Terminal deny list: `rm -rf`, `sudo`, `git push --force`

Do not use Turbo mode. It lets the agent run anything, anywhere on your computer.

Commands that must leave the sandbox (git push, gh) can still ask. Choose "always allow for this project" for `git` and `gh` when asked.

## 5. Start
Paste everything inside PROMPT.md into a new conversation.

## 6. The one step in the middle: Render
When the agent writes "RENDER STEP" in docs/PROGRESS.md:
1. Render dashboard > New > Blueprint > pick your repo.
2. Enter GEMINI_API_KEY, QDRANT_URL, QDRANT_API_KEY when asked.
3. Put the live URL in `.env` as `LIVE_URL=`.
4. Send: `Render is set up. Continue.`

## If it stops (quota, crash, closed laptop)
Send: `/goal Read AGENTS.md and docs/PROGRESS.md, then continue from the first unchecked task until the Definition of Done in docs/ROADMAP.md is met.`

Keep the computer awake and Antigravity open. It cannot work while the machine sleeps.

## Before you put it on your resume
- Read docs/ARCHITECTURE.md and docs/DECISIONS.md. Interviewers will ask why.
- Run the app yourself and try to break it.
- Only quote numbers that appear in the eval report.
