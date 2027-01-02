---
title: MY AI STUDIO
emoji: 🎬
colorFrom: blue
colorTo: purple
sdk: gradio
sdk_version: 5.50.0
app_file: app.py
pinned: false
---

# MY AI STUDIO

An AI-powered creative studio for planning and organizing visual projects, characters, scenes, and production workflows.

## Current features

- Project creation and organization
- Character library with appearance, clothing, personality and optional reference-image links
- Scene planner with location, lighting, action and production notes
- Prompt studio for preparing image and video prompts
- JSON backup view for saved studio data
- Production checkpoints with pause/resume, blockers, next actions, credit notes and output links
- Shared cloud production manifest (`production_sync.json`) used by the app and daily strategist
- Merge-by-job-ID checkpoint sync on tracker refresh, with app-to-GitHub writes when `STUDIO_GITHUB_TOKEN` is configured
- In-app recovery queue that refreshes every 15 minutes while the app is open
- Scheduled GitHub Actions health checks every 30 minutes, plus checks on code changes

## Run locally

```bash
pip install -r requirements.txt
python app.py
```

The app listens on port 7860 by default. Set the `PORT` environment variable if your host requires another port.

## Data and limitations

The app stores its full workspace locally in `data/studio_data.json` and synchronizes production checkpoints through `production_sync.json` in this repository. Set `STUDIO_GITHUB_TOKEN` as a secret on the app host with repository Contents read/write permission for two-way sync; without it, the app can read the shared manifest (if the repository is public) but cannot write app changes back to GitHub. The daily strategist should update the same manifest after each run. Configure `STUDIO_DATA_DIR` on persistent host storage to retain the rest of the workspace across restarts. AI image/video generation and third-party account connections are not implemented in this app yet; the shared tracker coordinates checkpoints but does not itself generate media or read provider credit balances.
