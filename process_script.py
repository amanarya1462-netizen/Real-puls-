import os
from supabase import create_client
from moviepy.editor import VideoFileClip, ImageClip, CompositeVideoClip

# Initialize Supabase client
url = os.getenv('SUPABASE_URL')
key = os.getenv('SUPABASE_KEY')
supabase = create_client(url, key)

def process_video(input_path, output_path, logo_path):
    print("Loading video and logo...")
    video = VideoFileClip(input_path)
    logo = ImageClip(logo_path).set_duration(video.duration)
    
    # Resize logo if necessary (e.g., width of 100 pixels)
    logo = logo.resize(width=100)
    
    # Position logo at the top right corner
    logo = logo.set_position(("right", "top"))
    
    print("Overlaying logo and rendering video...")
    final_video = CompositeVideoClip([video, logo])
    
    final_video.write_videofile(output_path, codec='libx264')
    print("Video processing complete.")

if __name__ == "__main__":
    # Example usage paths - replace with your actual file handling logic
    input_video = "input.mp4"
    output_video = "output.mp4"
    logo_image = "logo.png"
    
    if os.path.exists(input_video) and os.path.exists(logo_image):
        process_video(input_video, output_video, logo_image)
    else:
        print("Input video or logo file not found.")


