#!/usr/bin/env python3
"""
Local testing script for the embedding service
"""
import requests
import json

BASE_URL = "http://localhost:8080"

def test_health_check():
    """Test the health check endpoint"""
    print("Testing health check...")
    response = requests.get(f"{BASE_URL}/")
    print(f"Status: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
    print()

def test_embed_text():
    """Test embedding a single text"""
    print("Testing single text embedding...")
    payload = {
        "text": "This is a test sentence for embedding."
    }
    response = requests.post(f"{BASE_URL}/embed", json=payload)
    print(f"Status: {response.status_code}")
    if response.status_code == 200:
        data = response.json()
        print(f"Embedding dimension: {data['dimension']}")
        print(f"First 5 values: {data['embeddings'][0][:5]}")
    else:
        print(f"Error: {response.text}")
    print()

def test_embed_batch():
    """Test embedding multiple texts"""
    print("Testing batch text embedding...")
    payload = {
        "texts": [
            "First sentence to embed.",
            "Second sentence to embed.",
            "Third sentence to embed."
        ]
    }
    response = requests.post(f"{BASE_URL}/embed", json=payload)
    print(f"Status: {response.status_code}")
    if response.status_code == 200:
        data = response.json()
        print(f"Number of embeddings: {data['count']}")
        print(f"Embedding dimension: {data['dimension']}")
    else:
        print(f"Error: {response.text}")
    print()

def test_embed_cve():
    """Test embedding a CVE event"""
    print("Testing CVE embedding...")
    payload = {
        "payload": {
            "cve_id": "CVE-2024-0001",
            "title": "Test CVE",
            "description": "This is a test CVE description for embedding purposes.",
            "vendors": ["vendor1", "vendor2"],
            "weaknesses": ["CWE-79"],
            "metrics": {
                "cvssV3_1": {
                    "data": {
                        "score": 7.5,
                        "vector": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:N/A:N"
                    }
                },
                "epss": {
                    "data": {
                        "score": 0.5
                    }
                }
            },
            "updated_at": "2024-01-01T00:00:00Z"
        },
        "source_metadata": {
            "is_deleted": False,
            "change_type": "created"
        }
    }
    response = requests.post(f"{BASE_URL}/embed/cve", json=payload)
    print(f"Status: {response.status_code}")
    if response.status_code == 200:
        data = response.json()
        print(f"CVE ID: {data['cve_id']}")
        print(f"Embedding dimension: {data['dimension']}")
        print(f"Document preview: {data['document'][:100]}...")
    else:
        print(f"Error: {response.text}")
    print()

if __name__ == "__main__":
    print("=" * 50)
    print("Testing Embedding Service Locally")
    print("=" * 50)
    print()
    
    try:
        test_health_check()
        print("Note: Model loading may take a few minutes on first request...")
        print()
        test_embed_text()
        test_embed_batch()
        test_embed_cve()
        print("=" * 50)
        print("All tests completed!")
        print("=" * 50)
    except requests.exceptions.ConnectionError:
        print("Error: Could not connect to the server.")
        print("Make sure the Flask app is running on http://localhost:8080")
    except Exception as e:
        print(f"Error: {e}")

