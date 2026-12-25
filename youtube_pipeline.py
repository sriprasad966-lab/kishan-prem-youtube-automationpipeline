import os
import subprocess
from gtts import gTTS
import openai
import whisper

OUTPUT_DIR = "output"
VOICE_MODEL = "en-US-Neural2-F"
LANGUAGE = "en-US"
AUDIO_OUTPUT = os.path.join(OUTPUT_DIR, "voiceover.mp3")
SRT_OUTPUT = os.path.join(OUTPUT_DIR, "subtitles.srt")
INPUT_VIDEO = os.path.join(OUTPUT_DIR, "input.mp4")
FINAL_VIDEO = os.path.join(OUTPUT_DIR, "final_with_subtitles.mp4")

def setup_ai_voice_model():
     os.makedirs(OUTPUT_DIR, exist_ok=True)
     print(f"AI Voice Model configured: {VOICE_MODEL} ({LANGUAGE})")
     return VOICE_MODEL

def format_timestamp(seconds: float) -> str:
     milliseconds = int(round(seconds * 1000))
     hours, rem = divmod(milliseconds, 3600000)
     minutes, rem = divmod(rem, 60000)
     secs, ms = divmod(rem, 1000)
     return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"

def generate_subtitles_with_whisper(audio_path: str = AUDIO_OUTPUT, srt_path: str = SRT_OUTPUT, model_name: str = "base") -> str:
     if not os.path.exists(audio_path):
          raise FileNotFoundError(f"Audio file not found: {audio_path}")
     print(f"Loading Whisper model: {model_name}...")
     model = whisper.load_model(model_name)
     result = model.transcribe(audio_path)
     with open(srt_path, "w", encoding="utf-8") as f:
          for i, segment in enumerate(result.get("segments", []), start=1):
               start = format_timestamp(segment["start"])
               end = format_timestamp(segment["end"])
               text = segment["text"].strip()
               f.write(f"{i}\n{start} --> {end}\n{text}\n\n")
     print(f"SRT subtitles generated: {srt_path}") 
     return srt_path
