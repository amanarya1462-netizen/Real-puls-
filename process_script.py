import os
import yt_dlp
from moviepy.editor import VideoFileClip, ImageClip, CompositeVideoClip
from b2sdk.v2 import B2Api, InMemoryAccountInfo

def get_b2_bucket():
    key_id = os.environ.get('BACKBLAZE_KEY_ID')
    app_key = os.environ.get('BACKBLAZE_APP_KEY')
    info = InMemoryAccountInfo()
    b2 = B2Api(info)
    b2.authorize_account('production', key_id, app_key)
    return b2.get_bucket_by_name('videos')

def download_media(media_url, output_template='input.mp4'):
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
        final_video = f'{base}.mp4' if os.path.exists(f'{base}.mp4') else filename
    return final_video

def extract_and_save_caption(media_url, output_txt='caption.txt'):
    ydl_opts = {
        'skip_download': True,
        'writesubtitles': True,
        'subtitleslangs': ['en', 'hi'],
        'output_template': 'temp_sub',
    }
    subtitle_text = ""
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(media_url, download=False)
            if 'subtitles' in info:
                lang = list(info['subtitles'].keys())[0]
                sub_url = info['subtitles'][lang][0]['url']
                import urllib.request
                response = urllib.request.urlopen(sub_url)
                subtitle_text = response.read().decode('utf-8')
    except Exception as e:
        subtitle_text = "No captions available."
    with open(output_txt, 'w', encoding='utf-8') as f:
        f.write(subtitle_text)

def process_video(input_path, output_path, logo_path):
    os.makedirs('processed', exist_ok=True)
    video = VideoFileClip(input_path)
    logo = ImageClip(logo_path).set_duration(video.duration)
    logo = logo.resize(width=100)
    logo = logo.set_position(("right", "top"))
    final_video = CompositeVideoClip([video, logo])
    final_video.write_videofile(output_path, codec='libx264', audio_codec='aac')
    video.close()
    logo.close()
    final_video.close()

def upload_to_b2(bucket, file_path, destination_path):
    bucket.upload_local_file(
        local_file=file_path,
        file_name=destination_path
    )

if __name__ == '__main__':
    media_url = "https://www.youtube.com/shorts/sample"
    downloaded_file = download_media(media_url, 'local_input.mp4')
    extract_and_save_caption(media_url, 'caption.txt')
    
    processed_video = 'processed/output_video.mp4'
    process_video(downloaded_file, processed_video, 'logo.png')
    
    if os.path.exists(processed_video):
        bucket = get_b2_bucket()
        upload_to_b2(bucket, processed_video, 'processed/output_video.mp4')
        upload_to_b2(bucket, 'caption.txt', 'captions/caption.txt')

