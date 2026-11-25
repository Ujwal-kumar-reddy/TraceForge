# Publish and deploy TraceForge

The ZIP builds and runs with the included frontend. Keep `frontend/dist` in Git. Use the extracted **TraceForge-v2.1** folder as your repository root. The first level in GitHub should contain `render.yaml`, `requirements.txt`, `backend`, `frontend` and `sample.log`.

## 1. Publish the public GitHub repository

Create an empty **public** repository named `traceforge` on GitHub. Leave GitHub's README initialization unchecked because the ZIP includes a README. Open a terminal inside the extracted folder and replace YOUR_USERNAME in the remote.

```powershell
git init
git add .
git commit -m "Release TraceForge 2.1"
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

Render supplies `PORT`, `RENDER_EXTERNAL_HOSTNAME` and `RENDER_EXTERNAL_URL`. No credentials, database URL, Gemini key or OpenAI key are needed for the Render demo. The public deployment analyzes data on its server, offers built-in retrieval and allows exports. It does not save investigations, accept shared settings or knowledge-base edits, or contact AI providers. Use synthetic inputs for the public demo. The Windows launcher includes the full local experience with history, editable documents, settings and optional provider integration.

## 3. Verify the actual submission links

After Render shows **Live**, copy its actual HTTPS URL. Open it in a private browser, verify that `/healthz` shows `{"status":"ok"}`, then use **New investigation → Load sample → Analyze capture**. The sample should show 219 events, 69 errors and three anomalous minutes. Download a report. Submit the public GitHub repository URL and the actual Render HTTPS URL. The first request to a sleeping free service can take longer than subsequent requests.

[Render FastAPI deployment guide](https://render.com/docs/deploy-fastapi) · [Render Blueprint reference](https://render.com/docs/blueprint-spec)
