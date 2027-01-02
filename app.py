import json
import os
import shutil
import uuid
from pathlib import Path
from datetime import datetime

import gradio as gr

DATA_DIR = Path(os.getenv("STUDIO_DATA_DIR", "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DATA_FILE = DATA_DIR / "studio_data.json"

DEFAULT_DATA = {"projects": [], "characters": [], "scenes": []}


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
    studio_data = gr.State(load_data())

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
