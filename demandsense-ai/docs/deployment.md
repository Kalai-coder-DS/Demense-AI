# Deploying DemandSense AI

The app is deployed for free on **Streamlit Community Cloud**, straight from the GitHub repository. Every `git push` to `main` updates the live app automatically.

## What the repository already provides

| File | Purpose on the cloud |
|---|---|
| `app.py` | Entry point (main file path) |
| `requirements.txt` | Python packages; Streamlit pinned to `>=1.46,<2` |
| `.streamlit/config.toml` | Teal theme, dark sidebar, 50 MB upload cap |
| `data/sample/online_retail_ii_sample.csv.gz` | Bundled sample (≈ 0.8 MB), so visitors can click **Try it with sample data** without uploading anything |

No secrets, API keys or databases are needed.

## Steps (about 5 minutes)

1. Sign in at [share.streamlit.io](https://share.streamlit.io) with your GitHub account and allow Streamlit to read your repositories.
2. Click **Create app**, then **"Yup, I have an app"**.
3. Fill in:
   - **Repository:** `Kalai-coder-DS/Demense-AI`
   - **Branch:** `main`
   - **Main file path:** `app.py`
   - **App URL** (optional): choose a short subdomain, for example `demandsense-ai`.
4. Open **Advanced settings** and choose **Python 3.12**, the version tested in CI. Leave Secrets empty.
5. Click **Save**/**Deploy**. The first build installs the packages and takes a few minutes.
6. Open the app and click **Try it with sample data** on the Overview page.

## Resource limits

Community Cloud apps share small machines (roughly 0.7–2.7 GB of memory). The bundled sample (≈ 100K rows) runs comfortably. Very large uploads, such as the full 44 MB Online Retail II Excel file (≈ 1M rows), can exceed the memory limit on the cloud. Run those locally, where the 1M-row benchmark takes about 6.5 s.

If the app shows "This app has gone over its resource limits", open **Manage app → Reboot** to reset it.

## Updating the live app

Push to `main` as usual; the cloud app rebuilds itself. If `requirements.txt` changes, the packages are reinstalled automatically.

## Inactive apps

Free apps go to sleep after a period without visitors. The first visitor afterwards sees a "wake up" button, and the app starts again after a short wait.
