FROM python:3.11-slim

# Prevent Python from buffering stdout logs
ENV PYTHONUNBUFFERED=1

# Set working directory
WORKDIR /app

# System dependencies required for torch and psycopg2
RUN apt-get update && apt-get install -y \
    gcc \
    libpq-dev \
    git \
    && rm -rf /var/lib/apt/lists/*

# Copy dependency file first for better Docker caching
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Cloud Run expects the service to listen on $PORT
ENV PORT=8080

# Expose port (not strictly required, but good practice)
EXPOSE 8080

# Start the app
CMD ["python", "main.py"]