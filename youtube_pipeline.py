import os
from openai import OpenAI
client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
def generate_image(prompt: str, output_path: str = "generated_image.png"):
"""
Generates an image using OpenAI's DALL-E 3 model based on the provided prompt
and saves it to the specified output path.
"""
response = client.images.generate(
model="dall-e-3",
prompt=prompt,
size="1024x1024",
quality="standard",
n=1,
)
image_url = response.data[0].url
# Download and save the image
import requests
image_data = requests.get(image_url).content
with open(output_path, "wb") as f:
f.write(image_data)
print(f"Image successfully saved to {output_path}")
if __name__ == "__main__":
prompt = "A futuristic cinematic YouTube video thumbnail featuring AI and automation, 4k"
resolution"
generate_image(prompt)
import os from openai import OpenAI
client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
def generate_image(prompt: str, output_path: str = "generated_image.png"): """ Generates an
image using OpenAI's DALL-E 3 model based on the provided prompt and saves it to the
specified output path. """ response = client.images.generate( model="dall-e-3", prompt=prompt,
size="1024x1024", quality="standard", n=1, ) image_url = response.data[0].url
Download and save the image
import requests image_data = requests.get(image_url).content with open(output_path, "wb") as
f: f.write(image_data) print(f"Image successfully saved to {output_path}")
if name == "main": prompt = "A futuristic cinematic YouTube video thumbnail featuring AI and
