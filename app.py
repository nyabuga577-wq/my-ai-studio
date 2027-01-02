import json
import os
import shutil
import uuid
import base64
import urllib.request
import urllib.error
from pathlib import Path
from datetime import datetime

import gradio as gr

DATA_DIR = Path(os.getenv("STUDIO_DATA_DIR", "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DATA_FILE = DATA_DIR / "studio_data.json"

DEFAULT_DATA = {"projects": [], "characters": [], "scenes": [], "production_jobs": []}


def load_data():
    if DATA_FILE.exists():
        try:
            data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
            return {**DEFAULT_DATA, **data}
        except (json.JSONDecodeError, OSError):
            pass
    return json.loads(json.dumps(DEFAULT_DATA))


def save_data(data):
    DATA_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


# Shared production state: the app and the scheduled strategist use this same
# GitHub-hosted manifest. Configure STUDIO_GITHUB_TOKEN (repo contents write)
# on the app host for two-way sync. Without it, the app remains local + remote-read.
SHARED_REPO = os.getenv("STUDIO_GITHUB_REPO", "nyabuga577-wq/my-ai-studio")
SHARED_PATH = os.getenv("STUDIO_SHARED_STATE_PATH", "production_sync.json")
GITHUB_API = "https://api.github.com"


def _github_request(url, method="GET", payload=None):
    token = os.getenv("STUDIO_GITHUB_TOKEN") or os.getenv("GITHUB_TOKEN")
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "my-ai-studio"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(request, timeout=12) as response:
        return json.loads(response.read().decode("utf-8"))


def _merge_jobs(local, remote):
    merged = {item.get("id"): item for item in local if item.get("id")}
    for item in remote:
        key = item.get("id")
        if not key:
            continue
        current = merged.get(key)
        if current is None or str(item.get("updated", "")) >= str(current.get("updated", "")):
            merged[key] = item
    return sorted(merged.values(), key=lambda item: item.get("updated", ""))


def pull_shared_production(data):
    url = f"{GITHUB_API}/repos/{SHARED_REPO}/contents/{SHARED_PATH}"
    try:
        result = _github_request(url)
        remote = json.loads(base64.b64decode(result["content"]).decode("utf-8"))
        data["production_jobs"] = _merge_jobs(data.get("production_jobs", []), remote.get("production_jobs", []))
        return data, "Shared production state connected."
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return data, "Shared production manifest not created yet."
        return data, f"Shared-state read unavailable (HTTP {exc.code}); local checkpoints retained."
    except Exception as exc:
        return data, f"Shared-state read unavailable ({type(exc).__name__}); local checkpoints retained."


def push_shared_production(data):
    token = os.getenv("STUDIO_GITHUB_TOKEN") or os.getenv("GITHUB_TOKEN")
    if not token:
        return False, "Set STUDIO_GITHUB_TOKEN on the app host to enable app-to-cloud writes."
    url = f"{GITHUB_API}/repos/{SHARED_REPO}/contents/{SHARED_PATH}"
    manifest = {"schema_version": 1, "updated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                "production_jobs": data.get("production_jobs", [])}
    encoded = base64.b64encode((json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")).decode("ascii")
    try:
        try:
            existing = _github_request(url)
            sha = existing.get("sha")
        except urllib.error.HTTPError as exc:
            if exc.code != 404:
                raise
            sha = None
        payload = {"message": "Sync MY AI STUDIO production checkpoints", "content": encoded, "branch": "main"}
        if sha:
            payload["sha"] = sha
        _github_request(url, "PUT", payload)
        return True, "Shared production state synced to GitHub."
    except Exception as exc:
        return False, f"Cloud sync pending ({type(exc).__name__}); local checkpoint saved."


def sync_production(data):
    data, pull_note = pull_shared_production(data)
    save_data(data)
    pushed, push_note = push_shared_production(data)
    return data, f"{pull_note} {push_note}"


def dashboard(data):
    return (
        f"### Your studio at a glance\n"
        f"- **Projects:** {len(data['projects'])}\n"
        f"- **Scenes:** {len(data['scenes'])}\n"
        f"- **Characters:** {len(data['characters'])}\n\n"
        "Use the tabs above to organize your next production."
    )


def project_choices(data):
    return [p["name"] for p in data["projects"]] or []


def add_project(name, description, genre, data):
    name = (name or "").strip()
    if not name:
        return data, "Please enter a project name.", dashboard(data), gr.update(choices=project_choices(data))
    if any(p["name"].casefold() == name.casefold() for p in data["projects"]):
        return data, "A project with that name already exists.", dashboard(data), gr.update(choices=project_choices(data))
    data["projects"].append({
        "name": name, "description": (description or "").strip(),
        "genre": genre, "created": datetime.now().strftime("%Y-%m-%d")
    })
    save_data(data)
    return data, f"Project **{name}** created.", dashboard(data), gr.update(choices=project_choices(data), value=name)


def add_character(name, description, reference, reference_image, data):
    name = (name or "").strip()
    if not name:
        return data, "Please enter a character name.", character_list(data)
    if any(c["name"].casefold() == name.casefold() for c in data["characters"]):
        return data, "That character already exists.", character_list(data)

    image_path = ""
    if reference_image:
        source = Path(str(reference_image))
        allowed = {".png", ".jpg", ".jpeg", ".webp"}
        if source.suffix.lower() not in allowed:
            return data, "Use a PNG, JPG, JPEG or WEBP reference image.", character_list(data)
        reference_dir = DATA_DIR / "references"
        reference_dir.mkdir(parents=True, exist_ok=True)
        safe_name = "".join(ch.lower() if ch.isalnum() else "-" for ch in name).strip("-") or "character"
        destination = reference_dir / f"{safe_name}-{uuid.uuid4().hex[:8]}{source.suffix.lower()}"
        try:
            shutil.copy2(source, destination)
            image_path = str(destination.relative_to(DATA_DIR))
        except OSError as exc:
            return data, f"Could not store the image: {exc}", character_list(data)

    data["characters"].append({"name": name, "description": (description or "").strip(), "reference": (reference or "").strip(), "reference_image": image_path})
    save_data(data)
    return data, f"Character **{name}** saved with its reference details.", character_list(data)


def character_list(data):
    if not data["characters"]:
        return "No characters saved yet."
    lines = ["### Character library"]
    for c in data["characters"]:
        lines.append(f"**{c['name']}**  \n{c['description'] or 'No description added.'}")
        if c.get("reference"):
            lines.append(f"Reference URL: {c['reference']}")
        if c.get("reference_image"):
            lines.append(f"Uploaded reference image: `{c['reference_image']}`")
    return "\n\n".join(lines)


def add_scene(project, title, location, time_of_day, action, prompt, data):
    title = (title or "").strip()
    if not title:
        return data, "Please enter a scene title.", scene_list(data)
    data["scenes"].append({
        "project": project or "Unassigned", "title": title,
        "location": (location or "").strip(), "time": time_of_day,
        "action": (action or "").strip(), "prompt": (prompt or "").strip()
    })
    save_data(data)
    return data, f"Scene **{title}** saved.", scene_list(data)


def scene_list(data):
    if not data["scenes"]:
        return "No scenes saved yet."
    lines = ["### Scene board"]
    for i, s in enumerate(data["scenes"], 1):
        lines.append(f"**{i}. {s['title']}** · {s['project']} · {s['time']}\n{s['location']}\n{s['action']}")
        if s["prompt"]:
            lines.append(f"Prompt: {s['prompt']}")
    return "\n\n".join(lines)



PRODUCTION_STAGES = ["Research", "Creative brief", "Script", "Reference assets", "Scene planning", "Generation", "Editing", "Quality review", "Ready to publish", "Published"]
PRODUCTION_STATUSES = ["Planned", "In progress", "Paused", "Blocked", "Completed"]


def production_job_choices(data):
    return [
        (f"{job.get('title', 'Untitled')} · {job.get('status', 'Planned')} · {job.get('stage', 'Research')}", job["id"])
        for job in data.get("production_jobs", [])
    ]


def production_job_list(data):
    jobs = data.get("production_jobs", [])
    if not jobs:
        return "No production checkpoints saved yet. Create one below to track work across sessions."
    lines = ["### Production checkpoints", "The tracker checks this list whenever the app opens and refreshes it every 15 minutes while the app is open."]
    for job in sorted(jobs, key=lambda item: item.get("updated", ""), reverse=True):
        status = job.get("status", "Planned")
        blocker = (job.get("blocker") or "").strip()
        recovery = "READY TO RESUME" if status == "Paused" and not blocker else ("WAITING ON BLOCKER" if status in ("Paused", "Blocked") else "")
        lines.append(
            f"**{job.get('title', 'Untitled')}** · {status}" + (f" · **{recovery}**" if recovery else "") + "\n"
            f"Project: {job.get('project') or 'Unassigned'} · Current stage: {job.get('stage', 'Research')}\n"
            f"Last checkpoint: {job.get('updated', 'Unknown')}\n"
            f"Next action: {job.get('next_action') or 'Not specified'}"
        )
        if job.get("blocker"):
            lines.append(f"Blocker / waiting condition: {job['blocker']}")
        if job.get("credits"):
            lines.append(f"Credit note: {job['credits']}")
        if job.get("output_url"):
            lines.append(f"Output: {job['output_url']}")
    return "\n\n".join(lines)


def save_production_job(job_id, title, project, stage, status, blocker, next_action, credits, output_url, data):
    title = (title or "").strip()
    if not title:
        return data, "Enter a production name before saving.", production_job_list(data), gr.update(choices=production_job_choices(data))
    jobs = data.setdefault("production_jobs", [])
    job = next((item for item in jobs if item.get("id") == job_id), None)
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    if job is None:
        job = {"id": uuid.uuid4().hex[:12], "created": now}
        jobs.append(job)
    job.update({
        "title": title, "project": (project or "").strip(),
        "stage": stage or "Research", "status": status or "Planned",
        "blocker": (blocker or "").strip(), "next_action": (next_action or "").strip(),
        "credits": (credits or "").strip(), "output_url": (output_url or "").strip(),
        "updated": now
    })
    save_data(data)
    _, sync_note = sync_production(data)
    return data, f"Checkpoint saved for {title}. {sync_note}", production_job_list(data), gr.update(choices=production_job_choices(data), value=job["id"])


def change_job_status(job_id, new_status, data):
    if not job_id:
        return data, "Choose a production checkpoint first.", production_job_list(data), gr.update(choices=production_job_choices(data))
    job = next((item for item in data.get("production_jobs", []) if item.get("id") == job_id), None)
    if job is None:
        return data, "That checkpoint could not be found. Refresh the tracker.", production_job_list(data), gr.update(choices=production_job_choices(data), value=None)
    job["status"] = new_status
    job["updated"] = datetime.now().astimezone().isoformat(timespec="seconds")
    save_data(data)
    _, sync_note = sync_production(data)
    verb = "resumed" if new_status == "In progress" else "paused"
    return data, f"{job['title']} {verb}. Its current stage and next action are preserved. {sync_note}", production_job_list(data), gr.update(choices=production_job_choices(data), value=job_id)


def refresh_production(data):
    data, sync_note = pull_shared_production(data)
    save_data(data)
    return data, f"{sync_note}", production_job_list(data), gr.update(choices=production_job_choices(data))

def build_prompt(project, scene, characters, location, lighting, camera, style, extra):
    parts = [
        f"Project: {project or 'Untitled project'}",
        f"Scene: {scene or 'Untitled scene'}",
        f"Characters: {characters or 'Not specified'}",
        f"Location: {location or 'Not specified'}",
        f"Lighting and time: {lighting}",
        f"Camera direction: {camera}",
        f"Visual style: {style}",
        (extra or "").strip()
    ]
    return "\n".join(p for p in parts if p)


def export_data(data):
    return json.dumps(data, indent=2, ensure_ascii=False)


with gr.Blocks(title="MY AI STUDIO", theme=gr.themes.Soft(), css="""
    .studio-title {text-align:center}
    .muted {opacity:.75}
""") as demo:
    initial_data, initial_sync_note = pull_shared_production(load_data())
    save_data(initial_data)
    studio_data = gr.State(initial_data)

    gr.Markdown("# 🎬 MY AI STUDIO\nYour creative command centre for stories, characters and scenes.", elem_classes=["studio-title"])
    overview = gr.Markdown(dashboard(load_data()))

    with gr.Tabs():
        with gr.Tab("Dashboard"):
            gr.Markdown("### Welcome to your studio")
            gr.Markdown("Plan a production, keep character details consistent, and prepare prompts for your creative tools.")
            refresh = gr.Button("Refresh overview")
            refresh.click(lambda d: dashboard(d), inputs=studio_data, outputs=overview)

        with gr.Tab("Projects"):
            gr.Markdown("### Create a project")
            project_name = gr.Textbox(label="Project name", placeholder="e.g. THE LAST LIGHT")
            project_description = gr.Textbox(label="Description", lines=3)
            project_genre = gr.Dropdown(["Adventure", "Sci-fi", "Drama", "Action", "Documentary", "Other"], value="Adventure", label="Genre")
            create_project = gr.Button("Create project", variant="primary")
            project_status = gr.Markdown()

        with gr.Tab("Characters"):
            gr.Markdown("### Character library")
            character_name = gr.Textbox(label="Character name")
            character_description = gr.Textbox(label="Appearance, clothing and personality", lines=4)
            character_reference = gr.Textbox(label="Reference image URL (optional)")
            character_reference_upload = gr.File(label="Upload reference image (PNG, JPG or WEBP)", file_types=[".png", ".jpg", ".jpeg", ".webp"], type="filepath")
            save_character = gr.Button("Save character", variant="primary")
            character_status = gr.Markdown()
            character_output = gr.Markdown(character_list(load_data()))
            save_character.click(add_character, [character_name, character_description, character_reference, character_reference_upload, studio_data], [studio_data, character_status, character_output])

        with gr.Tab("Scene planner"):
            gr.Markdown("### Add a scene")
            scene_project = gr.Dropdown(choices=project_choices(load_data()), label="Project", allow_custom_value=True)
            scene_title = gr.Textbox(label="Scene title")
            scene_location = gr.Textbox(label="Location")
            scene_time = gr.Dropdown(["Sunny daylight", "Golden hour", "Overcast daylight", "Sunset", "Night", "Interior"], value="Sunny daylight", label="Time and lighting")
            scene_action = gr.Textbox(label="What happens in this scene?", lines=3)
            scene_prompt = gr.Textbox(label="Production prompt (optional)", lines=4)
            save_scene = gr.Button("Save scene", variant="primary")
            scene_status = gr.Markdown()
            scenes_output = gr.Markdown(scene_list(load_data()))
            save_scene.click(add_scene, [scene_project, scene_title, scene_location, scene_time, scene_action, scene_prompt, studio_data], [studio_data, scene_status, scenes_output])

        with gr.Tab("Prompt studio"):
            gr.Markdown("### Build a production prompt")
            prompt_project = gr.Textbox(label="Project")
            prompt_scene = gr.Textbox(label="Scene")
            prompt_characters = gr.Textbox(label="Characters and continuity notes")
            prompt_location = gr.Textbox(label="Location")
            prompt_lighting = gr.Dropdown(["Bright sunny daylight", "Soft natural daylight", "Golden hour", "Night suspense", "Interior cinematic lighting"], value="Bright sunny daylight", label="Lighting")
            prompt_camera = gr.Dropdown(["Wide establishing shot", "Medium tracking shot", "Close-up", "Over-the-shoulder", "Low-angle cinematic shot", "Slow aerial movement"], value="Medium tracking shot", label="Camera")
            prompt_style = gr.Dropdown(["Extremely realistic Hollywood movie", "Photorealistic cinematic", "Documentary realism", "Stylized animation"], value="Extremely realistic Hollywood movie", label="Visual style")
            prompt_extra = gr.Textbox(label="Extra details", lines=4)
            generate_prompt = gr.Button("Build prompt", variant="primary")
            prompt_result = gr.Textbox(label="Your prompt", lines=10)
            generate_prompt.click(build_prompt, [prompt_project, prompt_scene, prompt_characters, prompt_location, prompt_lighting, prompt_camera, prompt_style, prompt_extra], prompt_result)

        with gr.Tab("Production tracker"):
            gr.Markdown("### Save your place and recover work later")
            gr.Markdown("Track research, scripts, assets, generation, editing and review. Checkpoints sync through a shared GitHub manifest so the app and scheduled strategist can resume from the same state. Two-way app sync requires STUDIO_GITHUB_TOKEN on the app host.")
            job_picker = gr.Dropdown(choices=production_job_choices(load_data()), label="Saved production checkpoint", interactive=True)
            job_title = gr.Textbox(label="Production name", placeholder="e.g. Daily short video · Jan 2")
            job_project = gr.Textbox(label="Project / channel")
            job_stage = gr.Dropdown(PRODUCTION_STAGES, value="Research", label="Current stage")
            job_status = gr.Dropdown(PRODUCTION_STATUSES, value="Planned", label="Status")
            job_blocker = gr.Textbox(label="Blocker or waiting condition", placeholder="e.g. Waiting for free generation credits to renew")
            job_next_action = gr.Textbox(label="Exact next action", placeholder="e.g. Generate scene 4 using the approved reference image")
            job_credits = gr.Textbox(label="Credit note (record only; no purchases)", placeholder="e.g. 12 remaining, checked at 14:30")
            job_output_url = gr.Textbox(label="Output / draft / published URL (optional)")
            save_checkpoint = gr.Button("Save checkpoint", variant="primary")
            resume_checkpoint = gr.Button("Resume selected job")
            pause_checkpoint = gr.Button("Pause selected job")
            tracker_refresh = gr.Button("Refresh saved checkpoints")
            recovery_timer = gr.Timer(value=900, active=True)
            tracker_status = gr.Markdown(initial_sync_note)
            tracker_output = gr.Markdown(production_job_list(load_data()))
            save_checkpoint.click(save_production_job, [job_picker, job_title, job_project, job_stage, job_status, job_blocker, job_next_action, job_credits, job_output_url, studio_data], [studio_data, tracker_status, tracker_output, job_picker])
            resume_checkpoint.click(lambda job_id, d: change_job_status(job_id, "In progress", d), [job_picker, studio_data], [studio_data, tracker_status, tracker_output, job_picker])
            pause_checkpoint.click(lambda job_id, d: change_job_status(job_id, "Paused", d), [job_picker, studio_data], [studio_data, tracker_status, tracker_output, job_picker])
            tracker_refresh.click(refresh_production, [studio_data], [studio_data, tracker_status, tracker_output, job_picker])
            recovery_timer.tick(refresh_production, [studio_data], [studio_data, tracker_status, tracker_output, job_picker])

        with gr.Tab("Backup"):
            gr.Markdown("### Your studio data")
            gr.Markdown("Download a JSON backup of your projects, scenes and characters.")
            backup_button = gr.Button("Prepare backup")
            backup_output = gr.Code(label="Backup JSON", language="json")
            backup_button.click(export_data, studio_data, backup_output)

    create_project.click(add_project, [project_name, project_description, project_genre, studio_data], [studio_data, project_status, overview, scene_project])

    gr.Markdown("---\n<small>MY AI STUDIO · Version 1 foundation · Your data is stored in the app's data folder.</small>")


if __name__ == "__main__":
    demo.launch(server_name="0.0.0.0", server_port=int(os.getenv("PORT", "7860")))
