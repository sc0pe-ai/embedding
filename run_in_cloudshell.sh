#!/bin/bash
# Run the embedding service locally in Cloud Shell

echo "Setting up and running embedding service in Cloud Shell..."
echo ""

# Create venv if it doesn't exist
if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
fi

# Activate venv
source venv/bin/activate

# Install dependencies
echo "Installing dependencies (this may take a few minutes)..."
pip install --upgrade pip
pip install -r requirements.txt

echo ""
echo "Starting Flask server..."
echo "The server will start on port 8080"
echo "Model will load at startup (this takes a few minutes)"
echo ""
echo "In another Cloud Shell tab, you can test with:"
echo "  curl -X POST http://localhost:8080/embed/file -F 'file=@opencve_cdc.jsonl' -o embeddings.json"
echo ""

# Run the server
python app/routes.py

