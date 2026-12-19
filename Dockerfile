# Packs your assistant and LaneSure's data into one container for Google Cloud Run or any container host.
FROM python:3.12-slim
# Tesseract reads scanned pages. Remove it if you use a vision model instead.
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
COPY app/requirements.txt app/requirements.txt
RUN pip install --no-cache-dir -r app/requirements.txt
# The embedding model is downloaded at build time, so a container starts without a network fetch.
ENV FASTEMBED_CACHE_PATH=/srv/models
RUN python -c "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5', cache_dir='/srv/models')"
COPY . .
# Set your keys and LLM_CHAIN as secrets or environment variables on your host, never in this file.
ENV LLM_CHAIN="https://generativelanguage.googleapis.com/v1beta/openai/|gemini-flash-lite-latest|GEMINI_API_KEY,https://generativelanguage.googleapis.com/v1beta/openai/|gemini-flash-latest|GEMINI_API_KEY,https://api.groq.com/openai/v1|qwen/qwen3.8-27b|GROQ_API_KEY,https://api.groq.com/openai/v1|openai/gpt-oss-20b|GROQ_API_KEY,https://api.groq.com/openai/v1|openai/gpt-oss-120b|GROQ_API_KEY,https://openrouter.ai/api/v1|nvidia/nemotron-3-ultra-550b-a55b:free|OPENROUTER_API_KEY,https://openrouter.ai/api/v1|nvidia/nemotron-3.5-super-vl:free|OPENROUTER_API_KEY,https://openrouter.ai/api/v1|recursive/flint-v1.1:free|OPENROUTER_API_KEY,https://openrouter.ai/api/v1|z-ai/glm-5.3:free|OPENROUTER_API_KEY,https://openrouter.ai/api/v1|google/gemma-4-31b-it:free|OPENROUTER_API_KEY"
CMD ["python", "app/app.py"]
