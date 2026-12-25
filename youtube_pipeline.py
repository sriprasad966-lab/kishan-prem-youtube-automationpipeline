import os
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
            # Note: In headless GitHub Actions, run_local_server() will not work without a pre-generated token.json
            flow = InstalledAppFlow.from_client_secrets_file(CLIENT_SECRETS_FILE, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(TOKEN_FILE, 'w') as token:
            token.write(creds.to_json())

    print("Initializing YouTube API client...")
    return build(API_SERVICE_NAME, API_VERSION, credentials=creds)


def text_to_speech(text, output_audio="voiceover.mp3"):
    """Convert text to speech using gTTS."""
    audio_dir = os.path.dirname(output_audio)
    if audio_dir:
        os.makedirs(audio_dir, exist_ok=True)
    tts = gTTS(text=text, lang='en', slow=False)
    tts.save(output_audio)
    print(f"Saved voiceover to {output_audio}")
    return output_audio


def generate_video_content(video_script):
    """Generate video script, voiceover, and visual assets."""
    print("Generating video script, voiceover, and visual assets...")
    return video_script


def ensure_background_image(image_path="background.jpg", width=1280, height=720):
    """Create a solid dark background image using ffmpeg if one does not exist."""
    if os.path.exists(image_path):
        return image_path

    img_dir = os.path.dirname(image_path)
    if img_dir:
        os.makedirs(img_dir, exist_ok=True)

    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi",
        "-i", f"color=c=0x10141d:s={width}x{height}:d=1",
        "-frames:v", "1",
        image_path
    ]
    subprocess.run(cmd, check=True)
    print(f"Created fallback background image: {image_path}")
    return image_path


def render_video(image_path, audio_path, output_video_path):
    """Render MP4 video combining background image and voiceover."""
    output_dir = os.path.dirname(output_video_path)
    if output_dir:
        os.makedirs(output_dir, exist_ok=True)

    cmd = [
        "ffmpeg", "-y",
        "-loop", "1", "-i", image_path,
        "-i", audio_path,
        "-shortest",
        "-c:v", "libx264", "-tune", "stillimage",
        "-vf", "format=yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-pix_fmt", "yuv420p",
        output_video_path
    ]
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
    image_path = ensure_background_image("background.jpg")
    output_video_path = os.path.join(output_dir, "output_video.mp4")

    if os.path.exists(image_path) and os.path.exists(audio_path):
        render_video(image_path, audio_path, output_video_path)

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
