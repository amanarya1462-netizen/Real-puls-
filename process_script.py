import os
import re
import sys
import urllib.request

import yt_dlp
from b2sdk.v2 import B2Api, InMemoryAccountInfo
from moviepy.editor import CompositeVideoClip, ImageClip, VideoFileClip

LOGO_PATH = "logo.png"
INPUT_TEMPLATE = "local_input.%(ext)s"
PROCESSED_DIR = "processed"
CAPTION_LANGS = ["en", "en-orig", "hi"]


def get_b2_bucket():
    key_id = os.environ.get("BACKBLAZE_KEY_ID")
    app_key = os.environ.get("BACKBLAZE_APP_KEY")
    # "or" (not a default argument) so an empty secret still falls back to "videos"
    bucket_name = os.environ.get("BACKBLAZE_BUCKET_NAME") or "videos"

    if not key_id or not app_key:
        raise RuntimeError(
            "BACKBLAZE_KEY_ID / BACKBLAZE_APP_KEY are not set. Add them as "
            "repository secrets and pass them in the workflow's env section."
        )

    b2 = B2Api(InMemoryAccountInfo())
    b2.authorize_account("production", key_id, app_key)
    return b2.get_bucket_by_name(bucket_name)


def download_media(media_url):
    """Download the video as MP4. Returns (file_path, info_dict)."""
    ydl_opts = {
        "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "merge_output_format": "mp4",
        "outtmpl": INPUT_TEMPLATE,
        "overwrites": True,
        "noplaylist": True,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(media_url, download=True)
        downloads = info.get("requested_downloads") or []
        if downloads and downloads[0].get("filepath"):
            path = downloads[0]["filepath"]
        else:
            base, _ = os.path.splitext(ydl.prepare_filename(info))
            path = base + ".mp4"

    if not os.path.exists(path):
        raise FileNotFoundError(f"Download finished but {path} was not found.")
    return path, info


def _pick_caption_url(info):
    """Prefer manual subtitles, then auto captions, in CAPTION_LANGS order (VTT only)."""
    for source in ("subtitles", "automatic_captions"):
        tracks = info.get(source) or {}
        for lang in CAPTION_LANGS:
            for fmt in tracks.get(lang, []):
                if fmt.get("ext") == "vtt" and fmt.get("url"):
                    return fmt["url"]
    return None


def vtt_to_text(vtt):
    """Strip timestamps and tags from WebVTT, drop consecutive duplicate lines."""
    lines = []
    for line in vtt.splitlines():
        line = line.strip()
        if not line or "-->" in line:
            continue
        if line.startswith(("WEBVTT", "Kind:", "Language:", "NOTE")):
            continue
        line = re.sub(r"<[^>]+>", "", line).strip()
        if line and (not lines or lines[-1] != line):
            lines.append(line)
    return "\n".join(lines)


def extract_and_save_caption(info, output_txt="caption.txt"):
    text = "No captions available."
    try:
        url = _pick_caption_url(info)
        if url:
            with urllib.request.urlopen(url, timeout=30) as response:
                cleaned = vtt_to_text(response.read().decode("utf-8"))
            if cleaned:
                text = cleaned
    except Exception as exc:  # captions are optional, never fail the job for them
        print(f"Could not fetch captions: {exc}")

    with open(output_txt, "w", encoding="utf-8") as f:
        f.write(text)
    return output_txt


def process_video(input_path, output_path, logo_path=LOGO_PATH):
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)

    video = VideoFileClip(input_path)
    layers = [video]
    logo = None

    if os.path.exists(logo_path):
        logo = (
            ImageClip(logo_path)
            .set_duration(video.duration)
            .resize(width=100)
            .set_position(("right", "top"))
        )
        layers.append(logo)
    else:
        print(f"Warning: {logo_path} not found, exporting without logo.")

    final_video = CompositeVideoClip(layers).set_audio(video.audio)
    try:
        final_video.write_videofile(
            output_path,
            codec="libx264",
            audio_codec="aac",
            fps=video.fps or 30,
            logger=None,
        )
    finally:
        video.close()
        if logo is not None:
            logo.close()
        final_video.close()


def upload_to_b2(bucket, file_path, destination_path):
    bucket.upload_local_file(local_file=file_path, file_name=destination_path)
    print(f"Uploaded {file_path} -> {destination_path}")


def main():
    media_url = (sys.argv[1] if len(sys.argv) > 1 else os.environ.get("MEDIA_URL", "")).strip()
    if not media_url:
        raise SystemExit("No video URL given. Set MEDIA_URL or pass it as an argument.")

    downloaded_file, info = download_media(media_url)
    video_id = info.get("id") or "output_video"

    caption_file = extract_and_save_caption(info, "caption.txt")

    processed_video = os.path.join(PROCESSED_DIR, f"{video_id}.mp4")
    process_video(downloaded_file, processed_video, LOGO_PATH)

    bucket = get_b2_bucket()
    upload_to_b2(bucket, processed_video, f"processed/{video_id}.mp4")
    upload_to_b2(bucket, caption_file, f"captions/{video_id}.txt")


if __name__ == "__main__":
    main()
