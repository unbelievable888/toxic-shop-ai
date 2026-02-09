import os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()
key = os.getenv("KIMI_API_KEY")
print(f"Key length: {len(key) if key else 'None'}")

client = OpenAI(
    api_key=key,
    base_url="https://oneapi.qunhequnhe.com/v1/",
)

try:
    response = client.models.list()
    print("Authentication successful")
    for model in response.data:
        print(f"- {model.id}")
except Exception as e:
    print(f"Authentication failed: {e}")
