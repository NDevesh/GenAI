"""
Simplified Market Sentiment Analysis API with OpenAPI documentation
"""

from flask import Flask, request
from flask_restx import Api, Resource, fields
from flask_cors import CORS
import feedparser
import google.generativeai as genai
import os
import json
import re
from dotenv import load_dotenv
from datetime import datetime
import time

# Load environment variables
load_dotenv()

# Initialize Flask app
app = Flask(__name__)
CORS(app)

# Configure Flask-RESTX API
api = Api(
    app,
    version='1.0',
    title='Market Sentiment Analysis API',
    description='Analyze market sentiment using Google Gemini 2.5 AI',
    doc='/docs/'
)

# Configure Gemini AI
api_key = os.getenv('GOOGLE_API_KEY')
if api_key:
    genai.configure(api_key=api_key)
    model = genai.GenerativeModel('gemini-2.0-flash-exp')
else:
    model = None
    print("WARNING: GOOGLE_API_KEY not configured")

# API Models
sentiment_request_model = api.model('SentimentRequest', {
    'ticker': fields.String(required=True, description='Stock ticker (e.g. GC=F)', example='GC=F'),
    'keyword': fields.String(required=True, description='Search keyword', example='gold'),
    'max_articles': fields.Integer(description='Max articles to analyze', default=5)
})

text_request_model = api.model('TextRequest', {
    'text': fields.String(required=True, description='Text to analyze', example='Gold prices rising')
})

def analyze_sentiment_with_gemini(text: str) -> dict:
    """Analyze sentiment using Gemini 2.5"""
    if not model:
        return {'label': 'NEUTRAL', 'score': 0.5}
    
    prompt = f"""
    Analyze sentiment of this financial text. Respond only with JSON:
    {{"label": "POSITIVE|NEGATIVE|NEUTRAL", "score": 0.0-1.0}}
    
    Text: "{text}"
    """
    
    try:
        response = model.generate_content(prompt)
        result = json.loads(re.search(r'\{.*\}', response.text).group())
        return result
    except:
        sentiment = 'POSITIVE' if any(word in text.upper() for word in ['RISE', 'GAIN', 'UP', 'BULL']) else 'NEGATIVE' if any(word in text.upper() for word in ['FALL', 'DROP', 'DOWN', 'BEAR']) else 'NEUTRAL'
        return {'label': sentiment, 'score': 0.6}

@api.route('/sentiment/analyze')
class SentimentAnalyze(Resource):
    @api.expect(sentiment_request_model)
    def post(self):
        """Analyze market sentiment for ticker + keyword"""
        try:
            data = request.get_json()
            ticker = data['ticker']
            keyword = data['keyword']
            max_articles = data.get('max_articles', 5)
            
            # Get RSS feed
            rss_url = f"https://finance.yahoo.com/rss/headline?s={ticker}"
            feed = feedparser.parse(rss_url)
            
            if not feed.entries:
                return {'error': 'No articles found'}, 404
            
            # Analyze articles
            articles = []
            total_score = 0
            analyzed_count = 0
            
            for entry in feed.entries[:max_articles]:
                if keyword.lower() not in (entry.get('title', '') + entry.get('summary', '')).lower():
                    continue
                
                text = entry.get('title', '') + " " + entry.get('summary', '')
                sentiment = analyze_sentiment_with_gemini(text)
                
                article_data = {
                    'title': entry.get('title', '')[:100] + '...',
                    'link': entry.get('link', ''),
                    'published': entry.get('published', ''),
                    'sentiment_label': sentiment['label'],
                    'sentiment_score': sentiment['score']
                }
                articles.append(article_data)
                
                if sentiment['label'] == 'POSITIVE':
                    total_score += sentiment['score']
                    analyzed_count += 1
                elif sentiment['label'] == 'NEGATIVE':
                    total_score -= sentiment['score']
                    analyzed_count += 1
                
                time.sleep(0.3)  # Rate limiting
            
            final_score = total_score / max(analyzed_count, 1)
            overall_sentiment = 'POSITIVE' if final_score > 0 else 'NEGATIVE' if final_score < 0 else 'NEUTRAL'
            
            return {
                'ticker': ticker,
                'keyword': keyword,
                'timestamp': datetime.now().isoformat(),
                'articles_analyzed': len(articles),
                'overall_sentiment': overall_sentiment,
                'sentiment_score': final_score,
                'articles': articles
            }
            
        except Exception as e:
            return {'error': str(e)}, 500

@api.route('/sentiment/text')
class TextAnalyze(Resource):
    @api.expect(text_request_model)
    def post(self):
        """Analyze sentiment of single text"""
        try:
            data = request.get_json()
            text = data['text']
            
            sentiment = analyze_sentiment_with_gemini(text)
            
            return {
                'text': text,
                'sentiment_label': sentiment['label'],
                'sentiment_score': sentiment['score'],
                'timestamp': datetime.now().isoformat()
            }
            
        except Exception as e:
            return {'error': str(e)}, 500

@api.route('/health')
class Health(Resource):
    def get(self):
        """API health check"""
        return {
            'status': 'healthy',
            'timestamp': datetime.now().isoformat(),
            'gemini_configured': bool(model),
            'version': '1.0'
        }

@app.route('/')
def home():
    return {
        'message': 'Market Sentiment Analysis API',
        'documentation': '/docs/',
        'version': '1.0'
    }

if __name__ == '__main__':
    print("🚀 Starting Market Sentiment Analysis API...")
    print("📚 Documentation: http://localhost:5000/docs/")
    print("🔍 Health check: http://localhost:5000/health")
    app.run(debug=True, use_reloader=False, host='0.0.0.0', port=5000)
