FROM python:3.11-slim

WORKDIR /app

# Accept HF_TOKEN as build argument (optional, for authenticated downloads)
ARG HF_TOKEN
ENV HF_TOKEN=${HF_TOKEN}

# Create virtual environment
RUN python -m venv /app/venv

# Activate virtual environment and install dependencies
ENV PATH="/app/venv/bin:$PATH"

COPY requirements.txt .

RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Pre-download the model during build to avoid rate limits at runtime
# Use the venv Python to ensure cache is in the right location
COPY scripts/download_model.py .
RUN /app/venv/bin/python download_model.py || echo "Model download failed, will download at runtime"

COPY . .

ENV PORT=8080

# Use the virtual environment's Python interpreter
CMD ["/app/venv/bin/python", "app/routes.py"]