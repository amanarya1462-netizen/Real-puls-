import json
import os
import urllib.error
import urllib.parse
import urllib.request
from b2sdk.v2 import B2Api, InMemoryAccountInfo
from moviepy.editor import CompositeVideoClip, ImageClip, VideoFileClip
import yt_dlp


def get_b2_bucket():
    key_id = os.environ.get("BACKBLAZE_KEY_ID")
    app_key = os.environ.get("BACKBLAZE_APP_KEY")
    info = InMemoryAccountInfo()
    b2 = B2Api(info)
    b2.authorize_account("production", key_id, app_key)
    return b2.get_bucket_by_name("videos")


def setup_cookies():
    cookies_data = os.environ.get("INSTAGRAM_COOKIES")
    if cookies_data:
        with open("cookies.txt", "w", encoding="utf-8") as f:
            f.write(cookies_data.strip())
        return "cookies.txt"
    return None


def fetch_pending_urls():
    api_url = os.environ.get("QUEUE_API_URL")
    api_key = os.environ.get("QUEUE_API_KEY")
    if not api_url:
        raise ValueError("QUEUE_API_URL environment variable is missing.")

    req = urllib.request.Request(
        f"{api_url.rstrip('/')}/pending",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Accept": "application/json",
        },
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        return data if isinstance(data, list) else data.get("items", [])


def mark_url_processed(item_id, status="completed", error_msg=None):
    api_url = os.environ.get("QUEUE_API_URL")
    api_key = os.environ.get("QUEUE_API_KEY")
    if not api_url or not item_id:
        return

    payload = json.dumps({"status": status, "error": error_msg}).encode("utf-8")
    req = urllib.request.Request(
        f"{api_url.rstrip('/')}/{urllib.parse.quote(str(item_id))}/status",
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30):
            pass
    except urllib.error.URLError as e:
        print(f"Failed to update status for item {item_id}: {e}")


def download_instagram_reels(media_url, cookie_file, output_template):
    ydl_opts = {
        "format": "best",
        "outtmpl": output_template,
    }
    if cookie_file and os.path.exists(cookie_file):
        ydl_opts["cookiefile"] = cookie_file

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(media_url, download=True)
        filename = ydl.prepare_filename(info)

    base, _ = os.path.splitext(filename)
    final_video = f"{base}.mp4" if os.path.exists(f"{base}.mp4") else filename
    description = info.get("description", "No caption available.")
    return final_video, description


def save_text_file(text, output_txt="caption.txt"):
    with open(output_txt, "w", encoding="utf-8") as f:
        f.write(text)


def process_video(input_path, output_path, logo_path):
    os.makedirs("processed", exist_ok=True)
    video = VideoFileClip(input_path)
    logo = (
        ImageClip(logo_path)
        .set_duration(video.duration)
        .resize(width=100)
        .set_position(("right", "top"))
    )
    final_video = CompositeVideoClip([video, logo])
    final_video.write_videofile(
        output_path,
        codec="libx264",
        audio_codec="aac",
        logger=None,
    )
    video.close()
    logo.close()
    final_video.close()


def upload_to_b2(bucket, file_path, destination_path):
    bucket.upload_local_file(
        local_file=file_path, file_name=destination_path
    )


def process_item(item, cookie_file, bucket):
    item_id = item.get("id")
    media_url = item.get("url")
    if not media_url:
        return

    print(f"\n--- Processing [{item_id}]: {media_url} ---")
    try:
        parts = [
            p for p in urllib.request.unquote(media_url).split("/") if p
        ]
        safe_name = parts[-1] if parts else f"reel_{item_id}"

        output_template = f"media_files/{safe_name}.%(ext)s"
        downloaded_file, caption_text = download_instagram_reels(
            media_url, cookie_file, output_template
        )
        caption_file = f"{safe_name}_caption.txt"
        save_text_file(caption_text, caption_file)

        processed_video = f"processed/{safe_name}.mp4"
        process_video(downloaded_file, processed_video, "logo.png")

        if os.path.exists(processed_video):
            upload_to_b2(bucket, processed_video, f"{safe_name}.mp4")
            upload_to_b2(bucket, caption_file, caption_file)
            mark_url_processed(item_id, status="completed")
            print(f"[{safe_name}] Upload and status update successful.")
        else:
            mark_url_processed(
                item_id, status="failed", error_msg="Processed file missing"
            )
    except Exception as e:
        print(f"Error processing {media_url}: {e}")
        mark_url_processed(item_id, status="failed", error_msg=str(e))


if __name__ == "__main__":
    pending_items = fetch_pending_urls()

    if not pending_items:
        print("Queue is empty. No pending URLs to process.")
        raise SystemExit(0)

    cookie_file = setup_cookies()
    bucket = get_b2_bucket()

    for item in pending_items:
        process_item(item, cookie_file, bucket)
        
