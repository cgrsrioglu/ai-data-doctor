"""Builds the demo video from the captured screens: uv run --group dev python -m video.build

Needs Node.js 22+, FFmpeg and `npm install` in the video folder. Captions, transitions, cursor and music are made here;
HyperFrames renders them. Numbers are read from the published evaluation result, never typed by hand.
"""

import html
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from .music import compose

HERE = Path(__file__).parent
WORK, COMP = HERE / ".work", HERE / ".work" / "comp"
RESULT = HERE.parent / "evals" / "results" / "final_agent.json"
FADE = 0.6
LINK = "github.com/cgrsrioglu/ai-data-doctor"

# name of the screen, seconds, zoom, caption
SCENES = [
    ("title", 4.5, 1, ""),
    ("start", 5, 1.05, "Open a CSV or Excel file, or try a sample. All data in this video is synthetic."),
    ("score", 5.5, 1.08, "Rules check every cell on your computer and give the file a quality score."),
    ("finding", 6, 1.05, "Each finding explains the problem and shows the change before anything happens."),
    ("ask", 4, 1.08, "Some problems need understanding, not rules. Ask the AI agent for a second opinion."),
    ("privacy", 6.5, 1.05, "First you see exactly what will be sent. You can hold back any column."),
    ("working", 3.5, 1, "The agent investigates on its own, using a small set of safe tools."),
    ("steps", 6, 1.05, "Every step, reason and token is recorded. The agent cannot change your data."),
    ("merge", 6.5, 1.05, "It understands meaning: İST is short for İstanbul. You decide on each repair."),
    ("safe", 4.5, 1.08, "Repairs that only change how a value is written can be approved together."),
    ("improved", 5, 1.08, "The score improves, and you can see why."),
    ("verified", 6.5, 1.05, "The new file is read back and checked. The original stays unchanged, and you can undo."),
    ("excel", 5.5, 1.05, "If an Excel file contains something that saving could damage, repair is locked."),
    ("results", 8, 1, "Measured with a real AI model on files with known errors. All results are in the repository."),
    ("end", 5, 1, ""),
]
MUSIC_AND_VISUAL_NOTE = "Made by an AI agent: it drove the real app, wrote the captions and composed the music."


def worst(runs: list[dict], name: str) -> str:
    values = [run["metrics"][name] for run in runs]
    if any(v is None for v in values):
        return "N/A"
    return f"{max(values):g}" if name == "unapproved_changes" else f"{100 * min(values):.1f}%"


def card(name: str) -> str:
    if name == "title":
        return (
            '<div class="card"><img class="logo" src="assets/icon.svg"><h1>AI Data Doctor</h1>'
            "<p>Finds and repairs problems in your data.<br>You approve every change.</p></div>"
        )
    if name == "end":
        return (
            f'<div class="card"><h1>Try it yourself</h1><p class="code">uv run ai-data-doctor</p><p>{LINK}</p>'
            f'<p class="fine">{MUSIC_AND_VISUAL_NOTE}</p></div>'
        )
    body = json.loads(RESULT.read_text(encoding="utf-8"))
    runs = body["runs"]
    rows = [
        ("Problems found", "recall", "at least 85%"),
        ("Findings that are correct", "precision", "at least 90%"),
        ("Repairs that are correct", "repair_rate", "at least 95%"),
        ("Healthy cells preserved", "preservation", "at least 99.5%"),
        ("Changes without approval", "unapproved_changes", "0"),
    ]
    lines = "".join(
        f"<tr><td>{label}</td><td><b>{worst(runs, key)}</b></td><td>{target}</td></tr>" for label, key, target in rows
    )
    files, defects = len(runs[0]["files"]), sum(f["counts"]["defects"] for f in runs[0]["files"])
    return (
        f'<div class="card wide"><h2>Final evaluation: worst of {len(runs)} runs</h2>'
        f"<table><tr><th></th><th>Result</th><th>Target</th></tr>{lines}</table>"
        f'<p class="fine">{files} synthetic files, {defects} planted defects, {body["model"]}</p></div>'
    )


def scene(name: str, start: float, seconds: float, track: int, info: dict | None) -> str:
    inside = card(name)
    if info:
        inside = f'<div class="window"><div class="zoom" id="z-{name}"><img src="assets/{name}.png">'
        if info["target"]:
            inside += (
                f'<div class="ring" id="r-{name}"></div><img class="cursor" id="c-{name}" src="assets/cursor.svg">'
            )
        inside += "</div></div>"
    return (
        f'<section class="clip scene" id="s-{name}" data-start="{start:.2f}" data-duration="{seconds:.2f}" '
        f'data-track-index="{track}">{inside}</section>'
    )


def motion(name: str, start: float, seconds: float, zoom: float, info: dict | None, number: int) -> list[str]:
    lines = []
    if number:
        slide = "x:70,opacity:0" if number % 2 else "scale:.96,opacity:0"
        lines.append(
            f't.fromTo("#s-{name}",{{{slide}}},{{x:0,scale:1,opacity:1,duration:{FADE},ease:"power2.out"}},{start});'
        )
    if not info:
        return lines
    target = info["target"]
    k = 1600 / 1280
    if target:
        x = (target["x"] + min(target["width"] * 0.6, 260)) * k
        y = (target["y"] + min(target["height"] * 0.6, 120)) * k
        origin = f"{x:.0f}px {y:.0f}px"
        lines += [
            f't.fromTo("#c-{name}",{{x:{x + 260:.0f},y:{min(y + 240, 860):.0f}}},{{x:{x:.0f},y:{y:.0f},duration:1.3,'
            f'ease:"power2.inOut"}},{start + 0.9});',
            f'gsap.set("#r-{name}",{{x:{x - 30:.0f},y:{y - 30:.0f},opacity:0}});',
        ]
        if info["click"]:
            at = start + seconds - 1.2
            lines.append(
                f't.fromTo("#r-{name}",{{scale:.3,opacity:.9}},{{scale:1.5,opacity:0,duration:.6,immediateRender:false}},{at});'
                f't.to("#c-{name}",{{scale:.8,duration:.12,yoyo:true,repeat:1}},{at});'
            )
    else:
        origin = "50% 40%"
    if zoom != 1:
        lines.append(
            f't.fromTo("#z-{name}",{{scale:1}},{{scale:{zoom},transformOrigin:"{origin}",duration:{seconds - 1},'
            f'ease:"sine.inOut"}},{start + 0.6});'
        )
    return lines


STYLE = """
body{margin:0}#root{position:relative;width:1920px;height:1080px;overflow:hidden;background:#0a3b37;
font-family:"Segoe UI",sans-serif;color:#fff}.clip{position:absolute}.scene{inset:0;background:linear-gradient(135deg,#0c5c56,#07302d)}
.window{position:absolute;left:160px;top:36px;width:1600px;height:900px;overflow:hidden;border-radius:16px;
box-shadow:0 24px 60px #0008;background:#f3f6f6}.zoom{position:absolute;inset:0}.zoom>img:first-child{width:1600px;height:900px;display:block}
.cursor{position:absolute;left:0;top:0;width:38px;transform-origin:0 0}.ring{position:absolute;left:0;top:0;width:60px;height:60px;border-radius:50%;
box-sizing:border-box;border:6px solid #e0912f}
.cap{left:120px;right:120px;top:958px;height:100px;display:flex;align-items:center;justify-content:center;text-align:center;
font-size:38px;font-weight:600;line-height:1.25;z-index:9}
.card{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;gap:26px}
.card.wide{bottom:130px}.card h1{font-size:104px;margin:0;letter-spacing:-.02em}.card h2{font-size:56px;margin:0}.card p{font-size:44px;margin:0;line-height:1.4}
.logo{width:150px}.card .fine{font-size:30px;color:#b9d9d5}.code{font-family:Consolas,monospace;background:#0005;padding:18px 40px;border-radius:14px}
table{border-collapse:collapse;font-size:40px;min-width:1200px}td,th{padding:16px 28px;text-align:left;border-bottom:1px solid #fff3}th{color:#b9d9d5;font-weight:400;font-size:32px}
"""
CURSOR = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 32"><path d="M2 2v24l6-6 4 10 5-2-4-10h9z" '
    'fill="#17242d" stroke="#fff" stroke-width="2" stroke-linejoin="round"/></svg>'
)


def stamp(seconds: float) -> str:
    ms = round(seconds * 1000)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def build() -> float:
    shutil.rmtree(COMP, ignore_errors=True)
    assets = COMP / "assets"
    assets.mkdir(parents=True)
    shots = {s["name"]: s for s in json.loads((WORK / "scenes.json").read_text(encoding="utf-8"))}
    clips, moves, subtitles, at = [], [], [], 0.0
    for number, (name, seconds, zoom, caption) in enumerate(SCENES):
        info = shots.get(name)
        if info:
            shutil.copy(WORK / f"{name}.png", assets)
        last = number == len(SCENES) - 1
        clips.append(scene(name, at, seconds + (0 if last else FADE), number % 2, info))
        moves += motion(name, at, seconds, zoom, info, number)
        if caption:
            start, end = at + 0.4, at + seconds
            clips.append(
                f'<div class="clip cap" id="t-{name}" data-start="{start:.2f}" data-duration="{end - start:.2f}" '
                f'data-track-index="2">{html.escape(caption)}</div>'
            )
            moves.append(f't.fromTo("#t-{name}",{{opacity:0,y:14}},{{opacity:1,y:0,duration:.4}},{start});')
            subtitles.append(f"{len(subtitles) + 1}\n{stamp(start)} --> {stamp(end)}\n{caption}\n")
        at += seconds
    # Later scenes lie above earlier ones, so each one fades in over the last.
    order = "".join(f"#s-{name}{{z-index:{i}}}" for i, (name, *_) in enumerate(SCENES))
    compose(assets / "music.wav", at)
    shutil.copy(HERE / "node_modules" / "gsap" / "dist" / "gsap.min.js", assets)
    shutil.copy(HERE.parent / "src" / "ai_data_doctor" / "web" / "static" / "icon.svg", assets)
    (assets / "cursor.svg").write_text(CURSOR, encoding="utf-8")
    page = f"""<!doctype html><html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=1920, height=1080">
<title>AI Data Doctor demo</title><script src="assets/gsap.min.js"></script><style>{STYLE}{order}.cap{{z-index:99}}</style></head><body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{at}" data-width="1920" data-height="1080">
{chr(10).join(clips)}
<audio id="music" src="assets/music.wav" data-start="0" data-duration="{at}" data-track-index="3" data-volume="0.8"></audio>
</div><script>window.__timelines=window.__timelines||{{}};const t=gsap.timeline({{paused:true}});
{chr(10).join(moves)}
window.__timelines.main=t;</script></body></html>"""
    (COMP / "index.html").write_text(page, encoding="utf-8")
    (HERE / "ai-data-doctor-demo.srt").write_text("\n".join(subtitles), encoding="utf-8")
    return at


def main() -> int:
    if not (WORK / "scenes.json").exists() or not RESULT.exists():
        print("Run `python -m video.capture` and publish the final agent evaluation first.")
        return 2
    seconds = build()
    cli = HERE / "node_modules" / "hyperframes" / "package.json"
    entry = json.loads(cli.read_text(encoding="utf-8"))["bin"]
    entry = entry if isinstance(entry, str) else entry["hyperframes"]
    output = HERE / "ai-data-doctor-demo.mp4"
    print(f"Rendering {seconds:.0f} seconds", flush=True)
    command = ["node", str(cli.parent / entry), "render", "-o", str(output), "--fps", "30", "--quality", "standard"]
    return subprocess.run(command, cwd=COMP, env=os.environ | {"HYPERFRAMES_NO_TELEMETRY": "1"}, check=False).returncode


if __name__ == "__main__":
    sys.exit(main())
