#!/usr/bin/env python3
import requests
import urllib3
import ssl

# Disable SSL warnings
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# Create a session with SSL verification disabled
session = requests.Session()
session.verify = False

try:
    # Test 1: Health check
    print("=" * 50)
    print("TEST 1: Health Check")
    print("=" * 50)
    response = session.get('http://localhost:5000/health')
    print(f'Status: {response.status_code}')
    print(f'Response: {response.json()}')
    print()

    # Test 2: Sentiment analysis
    print("=" * 50)
    print("TEST 2: Sentiment Analysis")
    print("=" * 50)
    data = {
        'ticker': 'GC=F',
        'keyword': 'gold',
        'max_articles': 3
    }
    response = session.post('http://localhost:5000/sentiment/analyze', json=data)
    print(f'Status: {response.status_code}')
    result = response.json()
    print(f'Sentiment: {result.get("overall_sentiment")}')
    print(f'Score: {result.get("sentiment_score")}')
    print(f'Articles Analyzed: {result.get("articles_analyzed")}')
    print()

    # Test 3: Text analysis
    print("=" * 50)
    print("TEST 3: Text Sentiment Analysis")
    print("=" * 50)
    data = {'text': 'Gold prices are rising and markets are very positive!'}
    response = session.post('http://localhost:5000/sentiment/text', json=data)
    print(f'Status: {response.status_code}')
    result = response.json()
    print(f'Sentiment: {result.get("sentiment_label")}')
    print(f'Score: {result.get("sentiment_score")}')
    print()

    print("✅ All tests completed successfully!")

except Exception as e:
    print(f"❌ Error: {type(e).__name__}")
    print(f"Message: {str(e)}")
    import traceback
    traceback.print_exc()
