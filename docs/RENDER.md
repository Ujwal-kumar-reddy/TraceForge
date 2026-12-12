# Publish and deploy TraceForge

The ZIP builds and runs with the included frontend. Keep `frontend/dist` in Git. Use the extracted existing **TraceForge** folder as your repository root. The first level in GitHub should contain `render.yaml`, `requirements.txt`, `backend`, `frontend` and `sample.log`.

## Update an existing deployment

In the existing Git checkout, start with a clean working tree. Extract the ZIP outside the checkout, replace only the generated frontend/dist folder and overlay the remaining project contents at the repository root. Keep .git, .env and data intact. Avoid copying a second enclosing folder. Preserve your repository metadata. If you make further frontend edits, run `npm ci` and `npm run build` inside `frontend` before staging the build. From the repository root, run:

```powershell
git status
git add -A -- backend frontend tests evaluation samples README.md docs
git diff --cached --check
git diff --cached --stat
git commit -m "Upgrade investigation workflow to TraceForge 3.0"
git push
```

In your existing Render web service, open **Environment**, add `GROQ_API_KEY` and a separate random `TRACEFORGE_GROQ_DEMO_TOKEN` of at least 24 characters, and set `GROQ_MODEL=openai/gpt-oss-20b`. The model can be overridden with another compatible Groq model. Keep `TRACEFORGE_PUBLIC_DEMO=1`. Wait for the latest commit to deploy, or use **Manual Deploy → Deploy latest commit** if auto-deploy is disabled. Use the existing Render URL.

Use a synthetic sample to verify both paths. Analyze once with consent unchecked and confirm the local result. Analyze again with consent checked and enter your AI access code. The AI investigation panel should identify Groq and the configured model if inference succeeds. The access code is separate from your Groq API key. Only share the demo access code with people authorized to use your provider quota.

## Existing service settings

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

## Verify the actual submission links

After Render shows **Live**, copy its actual HTTPS URL. Open it in a private browser, verify that `/healthz` shows `{"status":"ok"}`, then use **New Analysis → Samples → Multi-service incident → Analyze capture**. The sample should show 219 events, 69 errors and three anomalous minutes. Download a report. Submit the public GitHub repository URL and the actual Render HTTPS URL. The first request to a sleeping free service can take longer than subsequent requests.

[Render FastAPI deployment guide](https://render.com/docs/deploy-fastapi) · [Render Blueprint reference](https://render.com/docs/blueprint-spec)
