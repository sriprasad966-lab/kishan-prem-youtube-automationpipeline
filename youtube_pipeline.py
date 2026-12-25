import math
import os
import re
import subprocess
import tempfile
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


def ensure_background_music(music_path="assets/music/bg_music.mp3", duration=30.0):
    """Return user background music if present, else synthesize soft ambient audio."""
    if os.path.exists(music_path):
        print(f"Using background music: {music_path}")
        return music_path

    music_dir = os.path.dirname(music_path)
    if music_dir:
        os.makedirs(music_dir, exist_ok=True)

    # Gentle warm chord pad (A2 + E3 + C#4 equivalent frequencies)
    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", f"sine=frequency=110:duration={duration + 2}",
        "-f", "lavfi", "-i", f
