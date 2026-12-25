import math
import os
import re
import shutil
import subprocess
import urllib.request
from gtts import gTTS
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from googleapiclient.errors import HttpError
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request

try:
    from PIL import Image, ImageDraw, ImageFont
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

API_SERVICE_NAME = 'youtube'
API_VERSION = 'v3'
CLIENT_SECRETS_FILE = 'client_secret.json'
TOKEN_FILE = 'token.json'
SCOPES = ['https://www.googleapis.com/auth/youtube.upload']

TELUGU_FONT_URL = (
    "https://github.com/google/fonts/raw/main/ofl/notosanstelugu/"
    "NotoSansTelugu%5Bwdth%2Cwght%5D.ttf"
)


def get_authenticated_service():
    """Authenticate and return YouTube API client."""
    creds = None
    if os.path.exists(TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(CLIENT_SECRETS_FILE):
                print(f"Warning: {CLIENT_SECRETS_FILE} not found. Skipping YouTube upload.")
                return None
            flow = InstalledAppFlow.from_client_secrets_file(CLIENT_SECRETS_FILE, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(TOKEN_FILE, 'w') as token:
            token.write(creds.to_json())

    print("Initializing YouTube API client...")
    return build(API_SERVICE_NAME, API_VERSION, credentials=creds)


def text_to_speech(text, output_audio="output/voiceover.mp3", lang="en"):
    """Convert text to speech using gTTS."""
    audio_dir = os.path.dirname(output_audio)
    if audio_dir:
        os.makedirs(audio_dir, exist_ok=True)
    tts = gTTS(text=text, lang=lang, slow=False)
    tts.save(output_audio)
    print(f"Saved voiceover to {output_audio}")
    return output_audio


def get_audio_duration(audio_path):
    """Return audio duration in seconds using ffprobe."""
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        audio_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return max(float(result.stdout.strip()), 3.0)


def build_scenes(video_script, telugu_map=None):
    """Split script into bilingual scenes (English + Telugu)."""
    telugu_map = telugu_map or {
        "Welcome to our automated channel!": "మా ఆటోమేటెడ్ ఛానల్‌కు స్వాగతం!",
        "Today we explore amazing tech tutorials.": "ఈరోజు మనం అద్భుతమైన టెక్ ట్యుటోరియల్స్ చూద్దాం.",
    }

    sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', video_script.strip()) if s.strip()]
    if not sentences:
        sentences = [video_script.strip() or "Automated Tech Tutorial"]

    scenes = []
    for idx, sent in enumerate(sentences, start=1):
        words = sent.split()
        title_en = " ".join(words[:4]).rstrip(",.!?") if words else f"Topic {idx}"
        te_text = telugu_map.get(sent, "")
        title_te = " ".join(te_text.split()[:4]) if te_text else ""
        scenes.append({
            "index": idx,
            "title_en": title_en,
            "body_en": sent,
            "title_te": title_te,
            "body_te": te_text,
        })
    return scenes


def _ensure_telugu_font_local(target_path="assets/fonts/NotoSansTelugu.ttf"):
    """Download a Telugu font if missing and network is available."""
    if os.path.exists(target_path) and os.path.getsize(target_path) > 10000:
        return target_path
    try:
        os.makedirs(os.path.dirname(target_path), exist_ok=True)
        req = urllib.request.Request(TELUGU_FONT_URL, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = resp.read()
        if len(data) > 10000:
            with open(target_path, "wb") as f:
                f.write(data)
            return target_path
    except Exception as exc:
        print(f"Warning: Telugu font download skipped ({exc})")
    return None


def _load_font(size, bold=False, script_type="latin"):
    if script_type == "telugu":
        local_te = _ensure_telugu_font_local()
        candidates = [
            local_te,
            "/usr/share/fonts/truetype/noto/NotoSansTelugu-Bold.ttf" if bold else "/usr/share/fonts/truetype/noto/NotoSansTelugu-Regular.ttf",
            "/usr/share/fonts/truetype/lohit-telugu/Lohit-Telugu.ttf",
            "C:/Windows/Fonts/Nirmala.ttc",
            "C:/Windows/Fonts/NirmalaB.ttf",
        ]
    else:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
            "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        ]

    for path in candidates:
        if path and os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _wrap_text(draw, text, font, max_width):
    if not text:
        return []
    words = text.split()
    lines = []
    current = []
    for w in words:
        test = " ".join(current + [w])
        bbox = draw.textbbox((0, 0), test, font=font)
        if (bbox[2] - bbox[0]) <= max_width or not current:
            current.append(w)
        else:
            lines.append(" ".join(current))
            current = [w]
    if current:
        lines.append(" ".join(current))
    return lines


def _ffmpeg_fallback_slide(out_path, scene, slide_num, total_slides, width=1280, height=720):
    """Fallback slide with borders and text when Pillow is unavailable."""
    bg_colors = ["0x0f172a", "0x132a4a", "0x1e1b4b"]
    bg = bg_colors[(slide_num - 1) % len(bg_colors)]
    safe_title = re.sub(r"[:']", " ", scene["title_en"].upper())
    safe_body = re.sub(r"[:']", " ", scene["body_en"])

    vf = (
        f"drawbox=x=56:y=56:w={width - 112}:h={height - 112}:color=0x38bdf8@0.9:t=3,"
        f"drawtext=text='SCENE {slide_num}/{total_slides}':x=110:y=110:fontsize=28:fontcolor=0x38bdf8,"
        f"drawtext=text='{safe_title}':x=110:y=190:fontsize=54:fontcolor=white,"
        f"drawtext=text='{safe_body}':x=110:y=295:fontsize=32:fontcolor=0xe2e8f0"
    )
    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", f"color=c={bg}:s={width}x{height}:d=1",
        "-vf", vf,
        "-frames:v", "1", "-update", "1", out_path
    ]
    subprocess.run(cmd, check=True)
    return out_path


def generate_slide_image(out_path, scene, slide_num, total_slides, width=1280, height=720, bilingual=True):
    """Generate a styled bilingual card slide using Pillow, with ffmpeg fallback."""
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    if not HAS_PIL:
        return _ffmpeg_fallback_slide(out_path, scene, slide_num, total_slides, width, height)

    themes = [
        ((10, 18, 36), (29, 78, 216), (56, 189, 248)),
        ((15, 23, 42), (13, 148, 136), (45, 212, 191)),
        ((24, 16, 56), (124, 58, 237), (244, 114, 182)),
    ]
    bg_dark, accent_bg, accent_glow = themes[(slide_num - 1) % len(themes)]

    img = Image.new("RGB", (width, height), bg_dark)
    draw = ImageDraw.Draw(img)

    for y in range(height):
        t = y / max(height - 1, 1)
        r = int(bg_dark[0] * (1 - t) + accent_bg[0] * 0.35 * t)
        g = int(bg_dark[1] * (1 - t) + accent_bg[1] * 0.35 * t)
        b = int(bg_dark[2] * (1 - t) + accent_bg[2] * 0.45 * t)
        draw.line([(0, y), (width, y)], fill=(r, g, b))

    draw.rounded_rectangle([56, 56, width - 56, height - 56], radius=28, outline=accent_glow, width=3)
    draw.rectangle([56, 56, 74, height - 56], fill=accent_glow)

    badge_font = _load_font(22, bold=True, script_type="latin")
    title_en_font = _load_font(54, bold=True, script_type="latin")
    body_en_font = _load_font(30, bold=False, script_type="latin")
    title_te_font = _load_font(40, bold=True, script_type="telugu")
    body_te_font = _load_font(30, bold=False, script_type="telugu")

    draw.text((112, 92), f"SCENE {slide_num} / {total_slides}  •  EN + TE", fill=accent_glow, font=badge_font)

    title_lines = _wrap_text(draw, scene["title_en"].upper(), title_en_font, width - 224)
    y = 145
    for line in title_lines[:2]:
        draw.text((112, y), line, fill=(255, 255, 255), font=title_en_font)
        y += 64

    body_en_lines = _wrap_text(draw, scene["body_en"], body_en_font, width - 224)
    for line in body_en_lines[:2]:
        draw.text((112, y), line, fill=(226, 232, 240), font=body_en_font)
        y += 40

    if bilingual and (scene.get("title_te") or scene.get("body_te")):
        y += 14
        draw.line([(112, y), (width - 112, y)], fill=accent_glow, width=3)
        y += 26

        te_title_lines = _wrap_text(draw, scene.get("title_te", ""), title_te_font, width - 224)
        for line in te_title_lines[:1]:
            draw.text((112, y), line, fill=accent_glow, font=title_te_font)
            y += 52

        te_body_lines = _wrap_text(draw, scene.get("body_te", ""), body_te_font, width - 224)
        for line in te_body_lines[:2]:
            draw.text((112, y), line, fill=(241, 245, 249), font=body_te_font)
            y += 42

    img.save(out_path, quality=95)
    return out_path


def ensure_visual_images(
    scenes,
    images_dir="assets/images",
    width=1280,
    height=720,
    bilingual=True,
    force_regenerate=True,
):
    """Generate fresh bilingual slides (or use custom non-generated images if present)."""
    os.makedirs(images_dir, exist_ok=True)
    valid_exts = (".jpg", ".jpeg", ".png", ".webp")

    if force_regenerate:
        for f in os.listdir(images_dir):
            if f.lower().endswith(valid_exts):
                try:
                    os.remove(os.path.join(images_dir, f))
                except OSError:
                    pass
    else:
        existing = sorted([
            os.path.join(images_dir, f)
            for f in os.listdir(images_dir)
            if f.lower().endswith(valid_exts)
        ])
        if existing:
            print(f"Using {len(existing)} image(s) from {images_dir}")
            return existing

    generated = []
    total = len(scenes)
    for scene in scenes:
        out_img = os.path.join(images_dir, f"slide_{scene['index']}.jpg")
        generate_slide_image(
            out_path=out_img,
            scene=scene,
            slide_num=scene["index"],
            total_slides=total,
            width=width,
            height=height,
            bilingual=bilingual,
        )
        generated.append(out_img)

    print(f"Created {len(generated)} bilingual slide(s) in {images_dir} (HAS_PIL={HAS_PIL})")
    return generated


def export_images_to_output(image_paths, dest_dir="output/images"):
    """Copy visual assets into output/images."""
    os.makedirs(dest_dir, exist_ok=True)
    exported = []
    for src in image_paths:
        if os.path.exists(src):
            dst = os.path.join(dest_dir, os.path.basename(src))
            shutil.copy2(src, dst)
            exported.append(dst)
    print(f"Exported {len(exported)} image(s) to {dest_dir}")
    return exported


def format_srt_time(seconds):
    """Convert seconds to SRT timestamp HH:MM:SS,mmm."""
    seconds = max(0.0, seconds)
    ms = int(round((seconds - int(seconds)) * 1000))
    if ms >= 1000:
        seconds += 1
        ms = 0
    total_sec = int(seconds)
    hrs = total_sec // 3600
    mins = (total_sec % 3600) // 60
    secs = total_sec % 60
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def generate_srt_subtitles(scenes, total_duration, srt_path="output/subtitles.srt", bilingual_subs=True):
    """Split scenes into timed SRT chunks clamped to total_duration."""
    srt_dir = os.path.dirname(srt_path)
    if srt_dir:
        os.makedirs(srt_dir, exist_ok=True)

    chunks = []
    for sc in scenes:
        en_words = sc["body_en"].split()
        en_parts = [" ".join(en_words[i:i + 7]) for i in range(0, len(en_words), 7)] or [sc["body_en"]]
        te_line = sc.get("body_te", "").strip()
        for part in en_parts:
            text = f"{part}\n{te_line}" if (bilingual_subs and te_line) else part
            chunks.append(text)

    total_words = sum(max(len(c.split()), 1) for c in chunks)
    current_t = 0.0
    lines = []

    for idx, chunk in enumerate(chunks, start=1):
        start_t = min(current_t, total_duration)
        if idx == len(chunks):
            end_t = total_duration
        else:
            share = total_duration * (max(len(chunk.split()), 1) / total_words)
            end_t = min(total_duration, start_t + max(share, 0.8))

        if end_t <= start_t:
            end_t = total_duration

        lines.append(str(idx))
        lines.append(f"{format_srt_time(start_t)} --> {format_srt_time(end_t)}")
        lines.append(chunk)
        lines.append("")
        current_t = end_t

    with open(srt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(f"Generated subtitles: {srt_path}")
    return srt_path


def ensure_background_music(music_path="assets/music/bg_music.mp3", duration=30.0):
    """Return user background music if present, else synthesize soft ambient audio."""
    if os.path.exists(music_path):
        print(f"Using background music: {music_path}")
        return music_path

    music_dir = os.path.dirname(music_path)
    if music_dir:
        os.makedirs(music_dir, exist_ok=True)

    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", f"sine=frequency=110:duration={duration + 2}",
        "-f", "lavfi", "-i", f"sine=frequency=164.81:duration={duration + 2}",
        "-f", "lavfi", "-i", f"sine=frequency=220:duration={duration + 2}",
        "-filter_complex",
        "[0:a][1:a][2:a]amix=inputs=3:duration=shortest:normalize=0,lowpass=f=500,volume=0.05",
        "-c:a", "libmp3lame", "-b:a", "128k",
        music_path
    ]
    subprocess.run(cmd, check=True)
    print(f"Created fallback ambient music: {music_path}")
    return music_path


def escape_srt_path_for_ffmpeg(srt_path):
    """Escape file path for FFmpeg subtitles filter."""
    abs_path = os.path.abspath(srt_path).replace("\\", "/")
    return abs_path.replace(":", "\\:").replace("'", "\\'")


def render_video(image_paths, voiceover_path, music_path, srt_path, output_video_path, width=1280, height=720):
    """Render MP4 combining smooth zoomed slides, burned-in subtitles, voiceover, and bg music."""
    output_dir = os.path.dirname(output_video_path)
    if output_dir:
        os.makedirs(output_dir, exist_ok=True)

    duration = get_audio_duration(voiceover_path)
    n_imgs = max(len(image_paths), 1)
    seg_dur = duration / n_imgs
    fps = 25

    cmd = ["ffmpeg", "-y"]
    filter_parts = []
    concat_inputs = []

    for i, img in enumerate(image_paths):
        total_frames = max(int(math.ceil(seg_dur * fps)), 1)
        cmd.extend(["-loop", "1", "-t", f"{seg_dur:.3f}", "-i", img])
        filter_parts.append(
            f"[{i}:v]scale={width * 2}:{height * 2},zoompan="
            f"z='1+0.08*(on/{max(total_frames - 1, 1)})':"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"d={total_frames}:s={width}x{height}:fps={fps},setsar=1[v{i}]"
        )
        concat_inputs.append(f"[v{i}]")

    voice_idx = len(image_paths)
    music_idx = len(image_paths) + 1
    cmd.extend(["-i", voiceover_path, "-i", music_path])

    filter_parts.append(
        f"{''.join(concat_inputs)}concat=n={n_imgs}:v=1:a=0,"
        f"trim=duration={duration:.3f},setpts=PTS-STARTPTS[vbase]"
    )

    if srt_path and os.path.exists(srt_path):
        escaped_srt = escape_srt_path_for_ffmpeg(srt_path)
        filter_parts.append(
            f"[vbase]subtitles='{escaped_srt}':force_style='FontName=DejaVu Sans,FontSize=20,"
            f"PrimaryColour=&H00FFFFFF,OutlineColour=&H80000000,BorderStyle=3,Outline=2,Shadow=1,MarginV=32'[vout]"
        )
        video_map = "[vout]"
    else:
        video_map = "[vbase]"

    filter_parts.append(
        f"[{voice_idx}:a]volume=1.0[voice];"
        f"[{music_idx}:a]aloop=loop=-1:size=2e+09,volume=0.14[bgm];"
        f"[voice][bgm]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
    )

    cmd.extend([
        "-filter_complex", ";".join(filter_parts),
        "-map", video_map,
        "-map", "[aout]",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "23",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        output_video_path
    ])

    subprocess.run(cmd, check=True)
    print(f"Video rendering complete: {output_video_path}")


def upload_video(youtube, file_path, title, description, tags, category_id="28", privacy_status="private"):
    """Upload video via YouTube Data API v3."""
    if youtube is None:
        print("YouTube client not authenticated. Skipping upload.")
        return None

    body = {
        'snippet': {
            'title': title,
            'description': description,
            'tags': tags,
            'categoryId': category_id
        },
        'status': {
            'privacyStatus': privacy_status,
            'selfDeclaredMadeForKids': False
        }
    }

    media = MediaFileUpload(file_path, chunksize=5 * 1024 * 1024, resumable=True)

    try:
        request = youtube.videos().insert(
            part="snippet,status",
            body=body,
            media_body=media
        )
        response = None
        while response is None:
            _, response = request.next_chunk()
        print(f"Video uploaded successfully. Video ID: {response['id']}")
        return response['id']
    except HttpError as e:
        print(f"An HTTP error occurred: {e}")
        return None


def main():
    """Main pipeline execution."""
    output_dir = "output"
    os.makedirs(output_dir, exist_ok=True)

    script = "Welcome to our automated channel! Today we explore amazing tech tutorials."
    scenes = build_scenes(script)

    audio_path = text_to_speech(script, os.path.join(output_dir, "voiceover.mp3"), lang="en")
    duration = get_audio_duration(audio_path)

    srt_path = generate_srt_subtitles(
        scenes,
        duration,
        os.path.join(output_dir, "subtitles.srt"),
        bilingual_subs=True,
    )
    image_paths = ensure_visual_images(
        scenes,
        images_dir="assets/images",
        bilingual=True,
        force_regenerate=True,
    )
    export_images_to_output(image_paths, os.path.join(output_dir, "images"))
    music_path = ensure_background_music("assets/music/bg_music.mp3", duration=duration)
    output_video_path = os.path.join(output_dir, "output_video.mp4")

    render_video(
        image_paths=image_paths,
        voiceover_path=audio_path,
        music_path=music_path,
        srt_path=srt_path,
        output_video_path=output_video_path
    )

    if os.environ.get("UPLOAD_TO_YOUTUBE", "false").lower() == "true":
        if not os.path.exists(output_video_path):
            print(f"Warning: {output_video_path} not found. Skipping upload.")
            return
        youtube = get_authenticated_service()
        upload_video(
            youtube=youtube,
            file_path=output_video_path,
            title="Automated Tech Tutorial",
            description=script,
            tags=["automation", "tech", "tutorial"],
            category_id="28",
            privacy_status="private"
        )


if __name__ == "__main__":
    main()
