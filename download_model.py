#!/usr/bin/env python3
"""
Pre-download the model during Docker build to avoid rate limits at runtime
"""
import os
import sys
from transformers import AutoTokenizer, AutoModel

MODEL_NAME = "jinaai/jina-embeddings-v3"

print(f"Downloading model: {MODEL_NAME}")
print("This may take several minutes...")

try:
    # Download tokenizer
    print("Downloading tokenizer...")
    tokenizer = AutoTokenizer.from_pretrained(
        MODEL_NAME,
        trust_remote_code=True
    )
    print("✓ Tokenizer downloaded")
    
    # Download model
    print("Downloading model...")
    model = AutoModel.from_pretrained(
        MODEL_NAME,
        trust_remote_code=True
    )
    print("✓ Model downloaded")
    
    print("✓ Model download complete!")
    sys.exit(0)
    
except Exception as e:
    print(f"Error downloading model: {e}")
    print("This is okay - model will be downloaded at runtime if needed")
    sys.exit(0)  # Don't fail the build, allow runtime download

