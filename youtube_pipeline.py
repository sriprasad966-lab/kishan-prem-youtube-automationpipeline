import math
import os
import re
import shutil
import subprocess
from gtts import gTTS
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from googleapiclient.errors import HttpError
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request

API_SERVICE_NAME = 'youtube'
API_VERSION = 'v3'
CLIENT_SECRETS_FILE = 'client_secret.json'
TOKEN_FILE = 'token.json'
SCOPES = ['https://www.googleapis.com/auth/youtube.upload']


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


def text_to_speech(text, output_audio="output/voiceover.mp3"):
    """Convert text to speech using gTTS."""
    audio_dir = os.path.dirname(output_audio)
    if audio_dir:
        os.makedirs(audio_dir, exist_ok=True)
    tts = gTTS(text=text, lang='en', slow=False)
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


def generate_video_content(video_script):
    """Generate video script, voiceover, and visual assets."""
    print("Generating video script, voiceover, and visual assets...")
    return video_script


def format_srt_time(seconds):
    """Convert seconds to SRT timestamp HH:MM:SS,mmm."""
    ms = int(round((seconds - int(seconds)) * 1000))
    total_sec = int(seconds)
    hrs = total_sec // 3600
    mins = (total_sec % 3600) // 60
    secs = total_sec % 60
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def generate_srt_subtitles(script_text, total_duration, srt_path="output/subtitles.srt"):
    """Split script into timed subtitle chunks and write an SRT file."""
    srt_dir = os.path.dirname(srt_path)
    if srt_dir:
        os.makedirs(srt_dir, exist_ok=True)

    sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', script_text.strip()) if s.strip()]
    chunks = []
    for s in sentences:
        words = s.split()
        for i in range(0, len(words), 7):
            chunks.append(" ".join(words[i:i + 7]))

    if not chunks:
        chunks = [script_text.strip() or "Automated Tech Tutorial"]

    total_words = sum(max(len(c.split()), 1) for c in chunks)
    current_t = 0.0
    lines = []

    for idx, chunk in enumerate(chunks, start=1):
        weight = max(len(chunk.split()), 1) / total_words
        duration = max(total_duration * weight, 1.2)
        start_t = current_t
        end_t = min(total_duration, start_t + duration) if idx < len(chunks) else total_duration
        if end_t <= start_t:
            end_t = min(total_duration, start_t + 1.0)

        lines.append(str(idx))
        lines.append(f"{format_srt_time(start_t)} --> {format_srt_time(end_t)}")
        lines.append(chunk)
        lines.append("")
        current_t = end_t

    with open(srt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(f"Generated subtitles: {srt_path}")
    return srt_path


def ensure_visual_images(images_dir="assets/images", width=1280, height=720):
    """Collect user images from assets/images or generate styled fallback slides."""
    os.makedirs(images_dir, exist_ok=True)
    valid_exts = (".jpg", ".jpeg", ".png", ".webp")
    existing = sorted([
        os.path.join(images_dir, f)
        for f in os.listdir(images_dir)
        if f.lower().endswith(valid_exts)
    ])
    if existing:
        print(f"Using {len(existing)} image(s) from {images_dir}")
        return existing

    palettes = [
        ("0x1b263b", "0x415a77"),
        ("0x0f2027", "0x2c5364"),
        ("0x2b1055", "0x7597de"),
    ]
    generated = []
    for idx, (c1, c2) in enumerate(palettes, start=1):
        out_img = os.path.join(images_dir, f"slide_{idx}.jpg")
        cmd = [
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", f"color=c={c1}:s={width}x{height}:d=1",
            "-f", "lavfi", "-i", f"color=c={c2}:s={width}x{height // 2}:d=1",
            "-filter_complex",
            "[0:v][1:v]overlay=0:(H-h)/2,gblur=sigma=45",
            "-frames:v", "1",
            "-update", "1",
            out_img
        ]
        subprocess.run(cmd, check=True)
        generated.append(out_img)

    print(f"Created {len(generated)} fallback visual slide(s) in {images_dir}")
    return generated


def export_images_to_output(image_paths, dest_dir="output/images"):
    """Copy visual assets into output/images so they are included in the artifact ZIP."""
    os.makedirs(dest_dir, exist_ok=True)
    exported = []
    for src in image_paths:
        if os.path.exists(src):
            dst = os.path.join(dest_dir, os.path.basename(src))
            shutil.copy2(src, dst)
            exported.append(dst)
    print(f"Exported {len(exported)} image(s) to {dest_dir}")
    return exported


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
        "[0:a][1:a][2:a]amix=inputs=3:duration=shortest,lowpass=f=600,volume=0.08",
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
    """Render MP4 combining animated image slides, burned-in subtitles, voiceover, and bg music."""
    output_dir = os.path.dirname(output_video_path)
    if output_dir:
        os.makedirs(output_dir, exist_ok=True)

    duration = get_audio_duration(voiceover_path)
    seg_dur = max(duration / max(len(image_paths), 1), 2.0)
    fps = 25

    cmd = ["ffmpeg", "-y"]
    filter_parts = []
    concat_inputs = []

    for i, img in enumerate(image_paths):
        frames = int(math.ceil(seg_dur * fps))
        cmd.extend(["-loop", "1", "-t", str(seg_dur), "-i", img])
        filter_parts.append(
            f"[{i}:v]scale={width * 2}:{height * 2},zoompan=z='min(zoom+0.0008,1.15)':"
            f"d={frames}:s={width}x{height}:fps={fps},setsar=1[v{i}]"
        )
        concat_inputs.append(f"[v{i}]")

    voice_idx = len(image_paths)
    music_idx = len(image_paths) + 1
    cmd.extend(["-i", voiceover_path, "-i", music_path])

    filter_parts.append(
        f"{''.join(concat_inputs)}concat=n={len(image_paths)}:v=1:a=0,trim=duration={duration},setpts=PTS-STARTPTS[vbase]"
    )

    if srt_path and os.path.exists(srt_path):
        escaped_srt = escape_srt_path_for_ffmpeg(srt_path)
        filter_parts.append(
            f"[vbase]subtitles='{escaped_srt}':force_style='FontName=DejaVu Sans,FontSize=22,"
            f"PrimaryColour=&H00FFFFFF,OutlineColour=&H80000000,BorderStyle=3,Outline=2,Shadow=1,MarginV=36'[vout]"
        )
        video_map = "[vout]"
    else:
        video_map = "[vbase]"

    filter_parts.append(
        f"[{music_idx}:a]aloop=loop=-1:size=2e+09,volume=0.18[bgm];"
        f"[{voice_idx}:a][bgm]amix=inputs=2:duration=first:dropout_transition=2[aout]"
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

    media = MediaFileUpload(file_path, chunksize=-1, resumable=True)

    try:
        request = youtube.videos().insert(
            part="snippet,status",
            body=body,
            media_body=media
        )
        response = request.execute()
        print(f"Video uploaded successfully. Video ID: {response['id']}")
        return response['id']
    except HttpError as e:
        print(f"An HTTP error occurred: {e}")
        return None


def main():
    """Main pipeline execution."""
    output_dir = "output"
    os.makedirs(output_dir, exist_ok=True)

    script = generate_video_content(
        "Welcome to our automated channel! Today we explore amazing tech tutorials."
    )
    audio_path = text_to_speech(script, os.path.join(output_dir, "voiceover.mp3"))
    duration = get_audio_duration(audio_path)

    srt_path = generate_srt_subtitles(script, duration, os.path.join(output_dir, "subtitles.srt"))
    image_paths = ensure_visual_images("assets/images")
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
