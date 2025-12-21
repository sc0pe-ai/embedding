FROM python:3.11-slim

WORKDIR /app

# Create virtual environment
RUN python -m venv /app/venv

# Activate virtual environment and install dependencies
ENV PATH="/app/venv/bin:$PATH"

COPY requirements.txt .

RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

COPY . .

ENV PORT=8080

# Use the virtual environment's Python interpreter
CMD ["/app/venv/bin/python", "main.py"]