import os
from supabase import create_client

# Initialize Supabase client using environment variables 
url = os.getenv('SUPABASE_URL')
key = os.getenv('SUPABASE_KEY')
supabase = create_client(url, key)

print("Supabase client initialized successfully.")

