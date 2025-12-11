"""
Test client for the Market Sentiment Analysis API
"""

import requests
import json
from datetime import datetime

# API base URL
BASE_URL = "http://localhost:5000"

def test_health_check():
    """Test the health check endpoint"""
    print("🔍 Testing health check...")
    response = requests.get(f"{BASE_URL}/health")
    print(f"Status: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
    print("-" * 50)

def test_single_text_analysis():
    """Test single text sentiment analysis"""
    print("📝 Testing single text analysis...")
    
    test_texts = [
        "Gold prices are soaring to new heights amid economic uncertainty",
        "Market crash leads to massive losses in gold investments",
        "Gold remains stable in today's trading session"
    ]
    
    for text in test_texts:
        payload = {"text": text}
        response = requests.post(
            f"{BASE_URL}/sentiment/text",
            json=payload,
            headers={"Content-Type": "application/json"}
        )
        
        print(f"Text: {text}")
        print(f"Status: {response.status_code}")
        if response.status_code == 200:
            result = response.json()
            print(f"Sentiment: {result['sentiment_label']} (Score: {result['sentiment_score']:.2f})")
        else:
            print(f"Error: {response.json()}")
        print("-" * 30)

def test_market_sentiment_analysis():
    """Test market sentiment analysis"""
    print("📊 Testing market sentiment analysis...")
    
    payload = {
        "ticker": "GC=F",
        "keyword": "gold",
        "max_articles": 5
    }
    
    response = requests.post(
        f"{BASE_URL}/sentiment/analyze",
        json=payload,
        headers={"Content-Type": "application/json"}
    )
    
    print(f"Status: {response.status_code}")
    
    if response.status_code == 200:
        result = response.json()
        print(f"Ticker: {result['ticker']}")
        print(f"Keyword: {result['keyword']}")
        print(f"Articles Found: {result['total_articles_found']}")
        print(f"Articles Analyzed: {result['articles_analyzed']}")
        print(f"Overall Sentiment: {result['overall_sentiment']}")
        print(f"Sentiment Score: {result['sentiment_score']:.3f}")
        
        print("\n📰 Article Details:")
        for i, article in enumerate(result['articles'], 1):
            print(f"{i}. {article['title'][:80]}...")
            print(f"   Sentiment: {article['sentiment_label']} ({article['sentiment_score']:.2f})")
            print(f"   Published: {article['published']}")
    else:
        print(f"Error: {response.json()}")

def main():
    """Run all tests"""
    print("🚀 Market Sentiment Analysis API Test Client")
    print("=" * 60)
    print(f"Testing API at: {BASE_URL}")
    print(f"Test started at: {datetime.now()}")
    print("=" * 60)
    
    try:
        # Test 1: Health Check
        test_health_check()
        
        # Test 2: Single Text Analysis
        test_single_text_analysis()
        
        # Test 3: Market Sentiment Analysis
        test_market_sentiment_analysis()
        
    except requests.exceptions.ConnectionError:
        print("❌ Error: Could not connect to the API server.")
        print("Make sure the API server is running on http://localhost:5000")
        print("Run: python sentiment_api.py")
    except Exception as e:
        print(f"❌ Unexpected error: {e}")

if __name__ == "__main__":
    main()
