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
- In-app recovery queue that refreshes every 15 minutes while the app is open
- Scheduled GitHub Actions health checks every 30 minutes, plus checks on code changes

## Run locally

```bash
pip install -r requirements.txt
python app.py
```

The app listens on port 7860 by default. Set the `PORT` environment variable if your host requires another port.

## Data and limitations

The first version stores data in a local `data/studio_data.json` file. On hosting platforms with ephemeral storage, data may reset when the app restarts unless persistent storage is enabled. AI image/video generation and third-party account connections are not implemented yet. The in-app recovery queue can surface saved paused/blocked work, but it cannot read provider credit balances or restart external generations. The scheduled GitHub Actions workflow checks application code and recovery helper logic; it does not connect to the live app's private runtime data. To retain checkpoints across restarts, the host must have persistent storage enabled and `STUDIO_DATA_DIR` pointed at it.
