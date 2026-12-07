import os
import os
import yt_dlp
from supabase import create_client
from moviepy.editor import VideoFileClip, ImageClip, CompositeVideoClip

# Initialize Supabase client
url = os.getenv('SUPABASE_URL')
key = os.getenv('SUPABASE_KEY')
supabase = create_client(url, key)

def download_media(media_url, output_template="input.mp4"):
    print("Downloading media...")
    ydl_opts = {
        'format': 'bestvideo[ext=mp4]+bestaudio[ext=mp4]/best[ext=mp4]/best',
        'outtmpl': output_template,
        'writesubtitles': True,
        'subtitleslangs': ['en'],
        'writeautomaticsub': True,
        'skip_download': False,
        'overwrite': True,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(media_url, download=True)
        filename = ydl.prepare_filename(info)
        base, _ = os.path.splitext(filename)
        final_video = f"{base}.mp4" if os.path.exists(f"{base}.mp4") else filename
        
    return final_video

def extract_and_save_caption(media_url, output_txt="caption.txt"):
    print("Extracting captions...")
    ydl_opts = {
        'skip_download': True,
        'writesubtitles': True,
        'writeautomaticsub': True,
        'subtitleslangs': ['en', 'hi'],
        'outtmpl': 'temp_sub',
    }
    subtitle_text = ""
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(media_url, download=False)
            subtitles = info.get('requested_subtitles') or info.get('subtitles')
            if subtitles:
                lang = list(subtitles.keys())[0]
                sub_url = subtitles[lang].get('url') or subtitles[lang][0].get('url')
                import urllib.request
                response = urllib.request.urlopen(sub_url)
                subtitle_text = response.read().decode('utf-8')
    except Exception as e:
        print(f"Could not extract robust subtitles: {e}")
        subtitle_text = "No captions available."

    with open(output_txt, "w", encoding="utf-8") as f:
        f.write(subtitle_text)
    print("Caption saved.")

def process_video(input_path, output_path, logo_path):
    print("Loading media and logo...")
    video = VideoFileClip(input_path)
    logo = ImageClip(logo_path).set_duration(video.duration)
    
    logo = logo.resize(width=100)
    logo = logo.set_position(("right", "top"))
    
    print("Overlaying logo and rendering video...")
    final_video = CompositeVideoClip([video, logo])
    
    final_video.write_videofile(output_path, codec='libx264', audio_codec='aac')
    print("Video processing complete.")
    
    video.close()
    logo.close()
    final_video.close()

def upload_to_supabase(file_path, bucket_name, destination_path):
    print(f"Uploading {file_path} to Supabase Storage...")
    with open(file_path, 'rb') as f:
        data = supabase.storage.from_(bucket_name).upload(
            path=destination_path,
            file=f,
            file_options={"upsert": "true"}
        )
    print("Upload complete:", data)

if __name__ == "__main__":
    media_link = os.getenv('MEDIA_URL', 'YOUR_URL_HERE')
    local_input = "input_video.mp4"
    local_output = "output_video.mp4"
    caption_file = "caption.txt"
    logo_file = "logo.png"
    
    supabase_bucket = "videos"
    storage_video_dest = "processed/output_video.mp4"
    storage_caption_dest = "captions/caption.txt"

    if os.path.exists(logo_file):
        downloaded_file = download_media(media_link, local_input)
        extract_and_save_caption(media_link, caption_file)
        
        process_video(downloaded_file, local_output, logo_file)
        
        if os.path.exists(local_output):
            upload_to_supabase(local_output, supabase_bucket, storage_video_dest)
        else:
            print("Error: Processed video not found.")
            
        if os.path.exists(caption_file):
            upload_to_supabase(caption_file, supabase_bucket, storage_caption_dest)
    else:
        print(f"Error: Logo file '{logo_file}' not found.")

