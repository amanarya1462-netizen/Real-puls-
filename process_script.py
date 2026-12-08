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
    final_video = f'{base}.mp4' if os.path.exists(f'{base}.mp4') else filename 
    description = info.get('description', 'No caption available.')
    return final_video, description

def save_text_file(text, output_txt='caption.txt'):
    with open(output_txt, 'w', encoding='utf-8') as f:
        f.write(text)

def process_video(input_path, output_path, logo_path):
    os.makedirs('processed', exist_ok=True)
    video = VideoFileClip(input_path)
    logo = ImageClip(logo_path).set_duration(video.duration)
    logo = logo.resize(width=100)
    logo = logo.set_position(("right", "top"))
    final_video = CompositeVideoClip([video, logo])
    
    final_video.write_videofile(
        output_path, 
        codec='libx264', 
        audio_codec='aac', 
        logger=None 
    )
    
    video.close()
    logo.close()
    final_video.close()

def upload_to_b2(bucket, file_path, destination_path):
    bucket.upload_local_file(
        local_file=file_path,
        file_name=destination_path
    )

def process_url(media_url, cookie_file, bucket):
    print(f"\n--- Processing URL: {media_url} ---")
    try:
        downloaded_file, caption_text = download_instagram_reels(media_url, cookie_file)
        
        # Sanitize filename for uniqueness
        safe_name = media_url.split("/")[-2] if "/" in media_url else "reel"
        
        save_text_file(caption_text, f'caption_{safe_name}.txt')
        
        processed_video = f'processed/output_{safe_name}.mp4'
        process_video(downloaded_file, processed_video, 'logo.png')
        
        if os.path.exists(processed_video):
            upload_to_b2(bucket, processed_video, f'output_{safe_name}.mp4')
            upload_to_b2(bucket, f'caption_{safe_name}.txt', f'caption_{safe_name}.txt')
            print(f"Successfully processed and uploaded: {safe_name}")
    except Exception as e:
        print(f"Failed to process {media_url}: {str(e)}")

if __name__ == '__main__':
    # 1. Try to get URL from command line argument (Dynamic Trigger)
    # 2. Fallback to reading from a file named 'urls.txt'
    urls_to_process = []
    
    if len(sys.argv) > 1:
        # URL was passed via the workflow trigger
        urls_to_process.append(sys.argv[1])
    elif os.path.exists('urls.txt'):
        # Read URLs from text file
        with open('urls.txt', 'r') as f:
            urls_to_process = [line.strip() for line in f if line.strip()]
    else:
        print("Error: No URL provided. Pass as an argument or add URLs to urls.txt.")
        sys.exit(1)
        
    cookie_file = setup_cookies()
    b2_bucket = get_b2_bucket()
    
    for url in urls_to_process:
        process_url(url, cookie_file, b2_bucket)
