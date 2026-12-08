import os
import sys
import urllib.request
import yt_dlp
from b2sdk.v2 import B2Api, InMemoryAccountInfo
from moviepy.editor import VideoFileClip, ImageClip, CompositeVideoClip

def get_b2_bucket():
    key_id = os.environ.get('BACKBLAZE_KEY_ID')
    app_key = os.environ.get('BACKBLAZE_APP_KEY')
    info = InMemoryAccountInfo()
    b2 = B2Api(info)
    b2.authorize_account('production', key_id, app_key)
    return b2.get_bucket_by_name('videos')

def setup_cookies():
    cookies_data = os.environ.get('INSTAGRAM_COOKIES')
    if cookies_data:
        with open('cookies.txt', 'w', encoding='utf-8') as f:
            f.write(cookies_data.strip())
        return 'cookies.txt'
    return None

def download_instagram_reels(media_url, cookie_file, output_template='input_video.%(ext)s'):
    ydl_opts = {
        'format': 'best',
        'outtmpl': output_template,
    }
    if cookie_file and os.path.exists(cookie_file):
        ydl_opts['cookiefile'] = cookie_file
        
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(media_url, download=True)
        filename = ydl.prepare_filename(info)
        
    base, _ = os.path.splitext(filename)
    # Completed the truncated line 37: fallback to filename if .mp4 doesn't exist
    final_video = f'{base}.mp4' if os.path.exists(f'{base}.mp4') else filename 
    description = info.get('description', 'No caption available.')
    return final_video, description

def save_text_file(text, output_txt='caption.txt'):
    with open(output_txt, 'w', encoding='utf-8') as f:
        f.write(text)

def process_video(input_path, output_path, logo_path):
    os.makedirs('processed', exist_ok=True)
    
    # Load video
    video = VideoFileClip(input_path)
    
    # Load and configure logo
    logo = ImageClip(logo_path).set_duration(video.duration)
    logo = logo.resize(width=100)
    logo = logo.set_position(("right", "top"))
    
    # Composite and export
    final_video = CompositeVideoClip([video, logo])
    
    # Completed the truncated line 52: added audio_codec and suppressed moviepy console spam
    final_video.write_videofile(
        output_path, 
        codec='libx264', 
        audio_codec='aac', 
        logger=None 
    )
    
    # Close clips to free memory
    video.close()
    logo.close()
    final_video.close()

def upload_to_b2(bucket, file_path, destination_path):
    bucket.upload_local_file(
        local_file=file_path,
        file_name=destination_path
    )

if __name__ == '__main__':
    media_url = os.environ.get('MEDIA_URL')
    if not media_url:
        print("Error: MEDIA_URL environment variable is not set.")
        sys.exit(1)
        
    cookie_file = setup_cookies()
    downloaded_file, caption_text = download_instagram_reels(media_url, cookie_file)
    save_text_file(caption_text, 'caption.txt')
    
    processed_video = 'processed/output_video.mp4'
    process_video(downloaded_file, processed_video, 'logo.png')
    
    if os.path.exists(processed_video):
        bucket = get_b2_bucket()
        upload_to_b2(bucket, processed_video, 'processed_video.mp4')
        upload_to_b2(bucket, 'caption.txt', 'caption.txt')
        print("Upload successful!")
