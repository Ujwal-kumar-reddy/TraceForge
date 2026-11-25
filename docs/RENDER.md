# Publish and deploy TraceForge

The ZIP builds and runs with the included frontend. Keep `frontend/dist` in Git. Use the extracted existing **TraceForge** folder as your repository root. The first level in GitHub should contain `render.yaml`, `requirements.txt`, `backend`, `frontend` and `sample.log`.

## Update an existing deployment

In the existing Git checkout, copy in the changed 2.2 source files and built frontend. Preserve your repository metadata. If you make further frontend edits, run `npm ci` and `npm run build` inside `frontend` before staging the build. From the repository root, run:

```powershell
git status
git add -A -- backend frontend tests .env.example render.yaml compose.yaml README.md docs/RENDER.md docs/pytest-results.txt docs/frontend-build.txt docs/browser-results.txt
git diff --cached --stat
git commit -m "Integrate Groq in TraceForge 2.2"
git push
```

In your existing Render web service, open **Environment**, add `GROQ_API_KEY` and a separate random `TRACEFORGE_GROQ_DEMO_TOKEN` of at least 24 characters, and set `GROQ_MODEL=openai/gpt-oss-20b`. The model can be overridden with another compatible Groq model. Keep `TRACEFORGE_PUBLIC_DEMO=1`. Wait for the latest commit to deploy, or use **Manual Deploy → Deploy latest commit** if auto-deploy is disabled. Use the existing Render URL.

Use a synthetic sample to verify both paths. Analyze once with consent unchecked and confirm the local result. Analyze again with consent checked and enter your AI access code. The AI investigation panel should identify Groq and the configured model if inference succeeds. The access code is separate from your Groq API key. Only share the demo access code with people authorized to use your provider quota.

## 1. Publish the public GitHub repository

Create an empty **public** repository named `traceforge` on GitHub. Leave GitHub's README initialization unchecked because the ZIP includes a README. Open a terminal inside the extracted folder and replace YOUR_USERNAME in the remote.

```powershell
git init
git add .
git commit -m "Release TraceForge 2.2"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/traceforge.git
git push -u origin main
```

If Git prompts for authentication, sign in to GitHub using the credential manager. Open the actual repository URL in a logged-out browser to confirm it is public. Keep `.env` and local SQLite files out of Git. The included `.gitignore` covers them.

## 2. Deploy on Render

Open the [Render dashboard](https://dashboard.render.com/). Choose **New → Blueprint** and connect the GitHub repository. Give Render access to the repository and apply the Blueprint. It reads `render.yaml`. Alternatively, choose **New → Web Service**, select the Python runtime, and use the exact values below.

| Setting | Value |
|---|---|
| Root directory | Leave blank |
| Build command | `python -m pip install -r requirements.txt` |
| Start command | `python -m uvicorn backend.main:app --host 0.0.0.0 --port $PORT --workers 1` |
| Health check | `/healthz` |
| Instance | Free for the demonstration |

| Environment variable | Value |
|---|---|
| `PYTHON_VERSION` | `3.12.10` |
| `TRACEFORGE_PUBLIC_DEMO` | `1` |
| `OPENBLAS_NUM_THREADS` | `1` |
| `OMP_NUM_THREADS` | `1` |

Render supplies `PORT`, `RENDER_EXTERNAL_HOSTNAME` and `RENDER_EXTERNAL_URL`. The public deployment analyzes logs on its server, offers built-in retrieval and allows exports. Reports are session-only. Shared settings and knowledge-base edits are disabled. Groq runs only when both server credentials are configured and the user consents and supplies the demo access code. Use synthetic inputs for the public demo. The Windows launcher includes the full local experience with history, editable documents, settings and optional provider integration.

## 3. Verify the actual submission links

After Render shows **Live**, copy its actual HTTPS URL. Open it in a private browser, verify that `/healthz` shows `{"status":"ok"}`, then use **New investigation → Load sample → Analyze capture**. The sample should show 219 events, 69 errors and three anomalous minutes. Download a report. Submit the public GitHub repository URL and the actual Render HTTPS URL. The first request to a sleeping free service can take longer than subsequent requests.

[Render FastAPI deployment guide](https://render.com/docs/deploy-fastapi) · [Render Blueprint reference](https://render.com/docs/blueprint-spec)
