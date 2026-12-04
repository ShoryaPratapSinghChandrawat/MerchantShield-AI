#!/usr/bin/env python3
"""Build the README walkthrough video from committed screenshots + narration.

Reuses the proven machinery of ``build_video.py`` (captioned app frames,
slow zoom, cuts timed to the audio) but defines its OWN scenes and writes its
OWN manifest (``walkthrough-manifest.json``), so the historical explainer
video and ``video-manifest.json`` are never touched.

Honesty properties (same contract as the explainer):

* every app image is a committed screenshot of the real build
  (``docs/screenshots/``, MOCK/SIMULATED demo data; provenance in that
  folder's README). Two shots are explicit crops of the full-page dispute
  screenshot, recorded as crops in the manifest - same pixels, no invention;
* the narration is exactly the text in ``SCENES`` below, synthesised with a
  male voice and timed against the images: the video is cut to the audio,
  never the other way round;
* the title and closing cards are drawn text on a plain background, labelled
  as such in the manifest.

Usage (from the repository root):

    .venv/bin/python scripts/build_walkthrough_video.py \
        --frames docs/screenshots \
        --audio artifacts/video/audio-walkthrough \
        --out artifacts/video/merchantshield-ai-walkthrough.mp4 \
        --ffmpeg /path/to/ffmpeg
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw

from build_video import (
    ACCENT,
    BG,
    FG,
    FONT_BOLD,
    FONT_MONO,
    FONT_REG,
    FPS,
    HEIGHT,
    MUTED,
    WIDTH,
    build_segment,
    ffprobe_duration,
    font,
    run,
    title_card,
)

# The shared zoompan zooms to 1.06x and centre-crops, hiding ~54 px per edge at
# peak. Keep all composed text at >= 80 px so captions never clip.
TEXT_MARGIN = 80


def compose_frame(src: Path, caption: str, kicker: str, out: Path) -> None:
    """Like build_video.app_frame, but with zoom-safe text margins."""
    shot = Image.open(src).convert("RGB")
    caption_h = 86
    avail_w = WIDTH - 96
    avail_h = HEIGHT - caption_h - 120
    scale = min(avail_w / shot.width, avail_h / shot.height)
    shot = shot.resize((round(shot.width * scale), round(shot.height * scale)), Image.LANCZOS)

    img = Image.new("RGB", (WIDTH, HEIGHT), (226, 232, 240))
    top = 96
    img.paste(shot, ((WIDTH - shot.width) // 2, top))
    draw = ImageDraw.Draw(img)
    draw.text((TEXT_MARGIN, 34), kicker.upper(), font=font(FONT_MONO, 30), fill=(51, 65, 85))
    band_top = top + shot.height
    img.paste(Image.new("RGB", (WIDTH, HEIGHT - band_top), BG), (0, band_top))
    draw.text((TEXT_MARGIN, band_top + 22), caption, font=font(FONT_REG, 30), fill=FG)
    img.save(out)


def outro_card(out: Path) -> None:
    """Closing card: product name big, repository URL on its own smaller line.

    The shared title_card cannot wrap a single long URL word, which would run
    off-screen; this card sizes the URL to fit instead.
    """
    img = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(img)
    draw.text((180, 300), "TRY IT", font=font(FONT_MONO, 34), fill=MUTED)
    draw.text((180, 380), "MerchantShield AI", font=font(FONT_BOLD, 96), fill=FG)
    url = "github.com/ShoryaPratapSinghChandrawat/MerchantShield-AI"
    size = 44
    f_url = font(FONT_MONO, size)
    while f_url.getlength(url) > WIDTH - 360 and size > 20:
        size -= 2
        f_url = font(FONT_MONO, size)
    draw.text((180, 560), url, font=f_url, fill=ACCENT)
    draw.rectangle([180, 660, 340, 668], fill=ACCENT)
    draw.text(
        (180, 720),
        "Sandbox-first · provenance-labelled · nothing here moves real money",
        font=font(FONT_REG, 34),
        fill=MUTED,
    )
    img.save(out)


@dataclass(frozen=True)
class Segment:
    """One still on screen for a share of a scene's narration.

    ``crop`` is an optional (left, top, right, bottom) fraction box applied to
    the source screenshot before composing - used to show the top and bottom
    of the tall full-page dispute capture at a readable size.
    """

    frame: str
    caption: str
    crop: tuple[float, float, float, float] | None = None


@dataclass(frozen=True)
class Scene:
    audio: str
    title: str
    narration: str
    segments: tuple[Segment, ...]


SCENES: tuple[Scene, ...] = (
    Scene(
        audio="s01.mp3",
        title="The idea",
        narration=(
            "Every PayPal dispute is decided on evidence: a tracking number, a delivery "
            "confirmation, a message thread. But evidence decays. By the time a case opens, "
            "the paperwork is gone. Our idea is simple: make the evidence ready before the "
            "dispute, not after. This is MerchantShield AI, and everything you will see is "
            "simulated demo data, labelled as such."
        ),
        segments=(
            Segment("__title__", "Evidence ready before the dispute."),
            Segment("01-overview.png", "Overview · demo on · PayPal mock · every record labelled"),
        ),
    ),
    Scene(
        audio="s02.mp3",
        title="What it does",
        narration=(
            "Here is how it works. A simulated storefront checkout creates an order. Every "
            "order is scored by twenty-five hand-written rules, and every point is attributed "
            "to a rule you can read: no tracking on file, a high-value order, a first-time "
            "buyer. You can argue with a rule. You cannot argue with a number from nowhere."
        ),
        segments=(
            Segment("03-store.png", "Storefront · a simulated checkout creates the order"),
            Segment("02-orders.png", "Order MS-2001 · every risk point attributed to a readable rule"),
        ),
    ),
    Scene(
        audio="s03.mp3",
        title="The guided story",
        narration=(
            "Press Run the story, and the app walks the whole lifecycle: checkout, capture, "
            "a risk scan, proposals, execution, a dispute, a draft, a submission. Every stage "
            "carries its real source label: mock, simulated, or a real Sandbox response. The "
            "planner only proposes. A human approves every write."
        ),
        segments=(
            Segment("06-walkthrough.png", "The whole lifecycle · every stage carries its real source label"),
            Segment("06-walkthrough.png", "Proposals wait · a human approves every write"),
        ),
    ),
    Scene(
        audio="s04.mp3",
        title="The dispute packet",
        narration=(
            "When the dispute opens, the evidence packet is already assembled, with a "
            "checklist score and a timeline. The draft is a deterministic template by "
            "default; with a Gemini key, it is a model draft that must pass a hallucination "
            "guard. Submission is labelled simulated: no case is filed with PayPal."
        ),
        segments=(
            Segment("10-dispute-packet.png", "Evidence packet · checklist 80/100 · timeline", crop=(0.0, 0.0, 1.0, 0.60)),
            Segment("10-dispute-packet.png", "Template draft v1 · submission recorded as SIMULATED", crop=(0.0, 0.60, 1.0, 1.0)),
        ),
    ),
    Scene(
        audio="s05.mp3",
        title="Audit and unknowns",
        narration=(
            "Every state change lands in an append-only audit log, with an actor and a "
            "source on every row. And a timeout is not a failure: it stays unknown until "
            "reconciled, because blind retries are how duplicates happen."
        ),
        segments=(
            Segment("05-audit.png", "Append-only audit log · actor and source on every row"),
        ),
    ),
    Scene(
        audio="s06.mp3",
        title="How we built it",
        narration=(
            "How we built it: FastAPI and SQLite on the backend, React and TypeScript on the "
            "frontend, a PayPal Orders v2 client locked to Sandbox hosts, and an optional "
            "Gemini adapter with template fallback. Two hundred forty-eight backend tests, "
            "thirty-two browser runs, and sixteen of sixteen mutation checks, all green in "
            "continuous integration."
        ),
        segments=(
            Segment("07-methodology.png", "Methodology · metrics, baselines and stated limits"),
        ),
    ),
    Scene(
        audio="s07.mp3",
        title="Fail-closed safety",
        narration=(
            "Safety is fail-closed. Choose Sandbox mode without credentials, and the app "
            "refuses checkout with a clear error and a red banner. It never silently "
            "downgrades to mock. Production PayPal hosts are structurally rejected."
        ),
        segments=(
            Segment("08-sandbox-misconfigured-banner.png", "Sandbox without credentials · refused, never silently mock"),
        ),
    ),
    Scene(
        audio="s08.mp3",
        title="Why it is different",
        narration=(
            "What makes it different is the connection: evidence readiness before the "
            "dispute, packet preparation after it, and human-approved actions in between. "
            "One workspace, every record labelled. One live Gemini draft call has been "
            "verified; PayPal Sandbox verification is owner-gated. Nothing here moves real "
            "money. That is MerchantShield AI."
        ),
        segments=(
            Segment("01-overview.png", "One workspace · readiness, packet, human-approved actions"),
            Segment("__outro__", "github.com/ShoryaPratapSinghChandrawat/MerchantShield-AI"),
        ),
    ),
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--frames", type=Path, required=True)
    parser.add_argument("--audio", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--keep-work", action="store_true")
    args = parser.parse_args()

    ffmpeg = shutil.which(args.ffmpeg) or args.ffmpeg
    work = Path(tempfile.mkdtemp(prefix="mswalk-"))

    needed = [s.frame for scene in SCENES for s in scene.segments if not s.frame.startswith("__")]
    needed += [scene.audio for scene in SCENES]
    absent = [
        name
        for name in needed
        if not (args.frames / name).exists() and not (args.audio / name).exists()
    ]
    if absent:
        raise SystemExit(f"missing inputs: {sorted(set(absent))}")

    timeline: list[dict[str, object]] = []
    lines: list[str] = []
    index = 0
    cursor = 0.0

    for scene_no, scene in enumerate(SCENES, start=1):
        total = ffprobe_duration(ffmpeg, args.audio / scene.audio)
        shares = [total / len(scene.segments)] * len(scene.segments)
        shares[-1] = total - sum(shares[:-1])

        for seg_no, (segment, share) in enumerate(zip(scene.segments, shares), start=1):
            if segment.frame == "__title__":
                frame_path = work / f"title-{index:03d}.png"
                title_card(segment.caption, frame_path, kicker=scene.title)
            elif segment.frame == "__outro__":
                frame_path = work / f"outro-{index:03d}.png"
                outro_card(frame_path)
            else:
                src = args.frames / segment.frame
                if segment.crop is not None:
                    shot = Image.open(src)
                    l, t, r, b = segment.crop
                    src = work / f"crop-{index:03d}.png"
                    shot.crop(
                        (round(l * shot.width), round(t * shot.height),
                         round(r * shot.width), round(b * shot.height))
                    ).save(src)
                frame_path = work / f"frame-{index:03d}.png"
                compose_frame(src, segment.caption, kicker=scene.title, out=frame_path)
            seg = build_segment(ffmpeg, frame_path, share, index, work, zoom_in=index % 2 == 0)
            lines.append(f"file '{seg.as_posix()}'")
            timeline.append(
                {
                    "scene": scene_no,
                    "scene_title": scene.title,
                    "shot": seg_no,
                    "source_frame": segment.frame,
                    "crop": list(segment.crop) if segment.crop else None,
                    "caption": segment.caption,
                    "start": round(cursor, 2),
                    "duration": round(share, 2),
                }
            )
            cursor += share
            index += 1

    concat_list = work / "concat.txt"
    concat_list.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # ---- audio: each clip padded/trimmed to its own length, then concatenated
    audio_inputs: list[str] = []
    for scene in SCENES:
        audio_inputs += ["-i", str(args.audio / scene.audio)]
    filter_parts = []
    for scene_no, scene in enumerate(SCENES):
        total = ffprobe_duration(ffmpeg, args.audio / scene.audio)
        filter_parts.append(
            f"[{scene_no}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"apad,atrim=0:{total:.3f},asetpts=N/SR/TB[a{scene_no}]"
        )
    concat_inputs = "".join(f"[a{i}]" for i in range(len(SCENES)))
    filter_parts.append(f"{concat_inputs}concat=n={len(SCENES)}:v=0:a=1[out]")
    narration = work / "narration.wav"
    run(
        [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", *audio_inputs,
         "-filter_complex", ";".join(filter_parts), "-map", "[out]", str(narration)]
    )

    video_only = work / "video-only.mp4"
    run(
        [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0",
         "-i", str(concat_list), "-c", "copy", str(video_only)]
    )

    args.out.parent.mkdir(parents=True, exist_ok=True)
    run(
        [ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
         "-i", str(video_only), "-i", str(narration),
         "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-ac", "2",
         "-shortest", "-movflags", "+faststart", str(args.out)]
    )

    duration = ffprobe_duration(ffmpeg, args.out)
    words = sum(len(scene.narration.split()) for scene in SCENES)
    manifest = {
        "output": str(args.out),
        "narration_words": words,
        "narration_voice": "synthesised male voice (owner-selected from two audition candidates)",
        "narration_transcript": [
            {"scene": i, "title": scene.title, "audio": scene.audio, "text": scene.narration}
            for i, scene in enumerate(SCENES, start=1)
        ],
        "duration_seconds": round(duration, 2),
        "duration_mmss": f"{int(duration // 60)}:{int(duration % 60):02d}",
        "width": WIDTH,
        "height": HEIGHT,
        "fps": FPS,
        "shots": timeline,
        "note": (
            "App frames are the committed screenshots in docs/screenshots/ (real captures of "
            "this build; MOCK/SIMULATED demo data, provenance in that folder's README). Two "
            "shots are explicit crops of the full-page dispute capture, recorded per shot. "
            "Narration is synthesised text; this transcript is exactly what was spoken. "
            "Title and closing cards are drawn text, not app footage. The historical "
            "explainer video (merchantshield-ai-explainer.mp4) is a separate deliverable "
            "and is not modified by this script."
        ),
    }
    (args.out.parent / "walkthrough-manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )

    if not args.keep_work:
        shutil.rmtree(work, ignore_errors=True)

    print(json.dumps({k: manifest[k] for k in ("output", "duration_seconds", "duration_mmss")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
