"""
Direct API test without external requests
"""
import sys
import os
sys.path.append(os.getcwd())

from sentiment_api_simple import app, analyze_sentiment_with_gemini

def test_sentiment_function():
    """Test the core sentiment analysis function"""
    print("🧪 Testing sentiment analysis function...")
    
    test_texts = [
        "Gold prices are rising due to strong market demand",
        "Gold futures fall amid selling pressure",
        "Gold remains stable in today's trading"
    ]
    
    for text in test_texts:
        result = analyze_sentiment_with_gemini(text)
        print(f"Text: {text}")
        print(f"Sentiment: {result['label']} (Score: {result['score']:.2f})")
        print("-" * 40)

def test_api_endpoints():
    """Test API endpoints using Flask test client"""
    print("\n🔍 Testing API endpoints...")
    
    with app.test_client() as client:
        # Test health endpoint
        print("Testing /health endpoint...")
        response = client.get('/health')
        print(f"Status: {response.status_code}")
        print(f"Response: {response.get_json()}")
        print("-" * 40)
        
        # Test text analysis endpoint
        print("Testing /sentiment/text endpoint...")
        test_data = {"text": "Gold market shows strong bullish momentum"}
        response = client.post('/sentiment/text', 
                             json=test_data,
                             content_type='application/json')
        print(f"Status: {response.status_code}")
        print(f"Response: {response.get_json()}")
        print("-" * 40)
        
        # Test market analysis endpoint
        print("Testing /sentiment/analyze endpoint...")
        market_data = {
            "ticker": "GC=F",
            "keyword": "gold", 
            "max_articles": 2
        }
        response = client.post('/sentiment/analyze',
                             json=market_data, 
                             content_type='application/json')
        print(f"Status: {response.status_code}")
        result = response.get_json()
        if response.status_code == 200:
            print(f"Ticker: {result.get('ticker')}")
            print(f"Articles analyzed: {result.get('articles_analyzed')}")
            print(f"Overall sentiment: {result.get('overall_sentiment')}")
            print(f"Sentiment score: {result.get('sentiment_score', 0):.3f}")
        else:
            print(f"Error: {result}")

if __name__ == "__main__":
    print("🚀 Direct API Testing")
    print("=" * 50)
    
    # Test core functionality
    test_sentiment_function()
    
    # Test API endpoints
    test_api_endpoints()
    
    print("\n✅ API testing completed!")
