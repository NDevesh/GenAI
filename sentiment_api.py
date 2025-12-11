"""
Market Sentiment Analysis API
Built with Flask-RESTX for automatic OpenAPI documentation
"""

from flask import Flask, request, jsonify
from flask_restx import Api, Resource, fields, Namespace
from flask_cors import CORS
import feedparser
import google.generativeai as genai
import os
import json
import re
from dotenv import load_dotenv
from datetime import datetime
import time
from typing import Dict, List, Any

# Load environment variables
load_dotenv()

# Initialize Flask app
app = Flask(__name__)
CORS(app)

# Configure Flask-RESTX API with OpenAPI documentation
api = Api(
    app,
    version='1.0',
    title='Market Sentiment Analysis API',
    description='An API for analyzing market sentiment using Google Gemini 2.5 AI',
    doc='/docs/',  # Swagger UI will be available at /docs/
    contact_email='your-email@example.com',
    license='MIT'
)

# Create namespace for sentiment analysis endpoints
sentiment_ns = Namespace('sentiment', description='Market sentiment analysis operations')
api.add_namespace(sentiment_ns, path='/api/v1/sentiment')

# Configure Gemini AI
api_key = os.getenv('GOOGLE_API_KEY')
if not api_key:
    print("WARNING: GOOGLE_API_KEY not found in environment variables")
    print("Please set your API key using the setup_api_key.py script")
else:
    genai.configure(api_key=api_key)
    model = genai.GenerativeModel('gemini-2.0-flash-exp')

# Define API models for request/response schemas
sentiment_request = api.model('SentimentRequest', {
    'ticker': fields.String(required=True, description='Stock ticker symbol (e.g., GC=F for Gold)', example='GC=F'),
    'keyword': fields.String(required=True, description='Keyword to filter news articles', example='gold'),
    'max_articles': fields.Integer(required=False, description='Maximum number of articles to analyze', default=10, example=10)
})

single_text_request = api.model('SingleTextRequest', {
    'text': fields.String(required=True, description='Text to analyze for sentiment', example='Gold prices are rising due to strong demand')
})

article_info = api.model('ArticleInfo', {
    'title': fields.String(description='Article title'),
    'link': fields.String(description='Article URL'),
    'published': fields.String(description='Publication date'),
    'summary': fields.String(description='Article summary'),
    'sentiment_label': fields.String(description='Sentiment classification', enum=['POSITIVE', 'NEGATIVE', 'NEUTRAL']),
    'sentiment_score': fields.Float(description='Confidence score (0-1)')
})

sentiment_response = api.model('SentimentResponse', {
    'ticker': fields.String(description='Analyzed ticker symbol'),
    'keyword': fields.String(description='Search keyword used'),
    'timestamp': fields.String(description='Analysis timestamp'),
    'total_articles_found': fields.Integer(description='Total articles in RSS feed'),
    'articles_analyzed': fields.Integer(description='Articles matching keyword and analyzed'),
    'overall_sentiment': fields.String(description='Overall sentiment classification', enum=['POSITIVE', 'NEGATIVE', 'NEUTRAL']),
    'sentiment_score': fields.Float(description='Overall sentiment score'),
    'articles': fields.List(fields.Nested(article_info), description='Detailed analysis of each article')
})

error_response = api.model('ErrorResponse', {
    'error': fields.String(description='Error message'),
    'code': fields.Integer(description='Error code')
})

health_response = api.model('HealthResponse', {
    'status': fields.String(description='API health status'),
    'timestamp': fields.String(description='Current timestamp'),
    'version': fields.String(description='API version'),
    'gemini_configured': fields.Boolean(description='Whether Gemini AI is configured'),
    'message': fields.String(required=False, description='Additional status message')
})

class SentimentAnalyzer:
    """Core sentiment analysis functionality"""
    
    def __init__(self):
        self.model = model if 'model' in globals() else None
    
    def analyze_sentiment_with_gemini(self, text: str) -> Dict[str, Any]:
        """
        Analyze sentiment using Gemini 2.5
        """
        if not self.model:
            return {'label': 'NEUTRAL', 'score': 0.5, 'error': 'Gemini API not configured'}
        
        prompt = f"""
        Analyze the sentiment of the following financial news text. 
        Return your response in JSON format with two fields:
        - "label": either "POSITIVE", "NEGATIVE", or "NEUTRAL" 
        - "score": a confidence score between 0 and 1 (where 1 is very confident)
        
        Text to analyze: "{text}"
        
        Response (JSON only):
        """
        
        try:
            response = self.model.generate_content(prompt)
            response_text = response.text.strip()
            
            # Extract JSON from response
            json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
            if json_match:
                result = json.loads(json_match.group())
                return result
            else:
                # Fallback parsing
                if 'POSITIVE' in response_text.upper():
                    return {'label': 'POSITIVE', 'score': 0.7}
                elif 'NEGATIVE' in response_text.upper():
                    return {'label': 'NEGATIVE', 'score': 0.7}
                else:
                    return {'label': 'NEUTRAL', 'score': 0.5}
        except Exception as e:
            print(f"Error analyzing sentiment: {e}")
            return {'label': 'NEUTRAL', 'score': 0.5, 'error': str(e)}
    
    def analyze_market_sentiment(self, ticker: str, keyword: str, max_articles: int = 10) -> Dict[str, Any]:
        """
        Analyze market sentiment for a given ticker and keyword
        """
        try:
            # Construct RSS URL
            rss_url = f"https://finance.yahoo.com/rss/headline?s={ticker}"
            
            # Parse RSS feed
            feed = feedparser.parse(rss_url)
            
            if not feed.entries:
                return {
                    'error': f'No articles found for ticker {ticker}',
                    'code': 404
                }
            
            # Filter and analyze articles
            analyzed_articles = []
            total_scores = 0
            num_articles = 0
            
            for i, entry in enumerate(feed.entries[:max_articles]):
                # Check if keyword is in title or summary
                if keyword.lower() not in (entry.get('summary', '').lower() + entry.get('title', '').lower()):
                    continue
                
                # Analyze sentiment
                text_to_analyze = entry.get('title', '') + " " + entry.get('summary', '')
                sentiment = self.analyze_sentiment_with_gemini(text_to_analyze)
                
                # Process article info
                article_data = {
                    'title': entry.get('title', 'N/A'),
                    'link': entry.get('link', 'N/A'),
                    'published': entry.get('published', 'N/A'),
                    'summary': entry.get('summary', 'N/A')[:200] + '...' if len(entry.get('summary', '')) > 200 else entry.get('summary', 'N/A'),
                    'sentiment_label': sentiment['label'],
                    'sentiment_score': sentiment['score']
                }
                
                analyzed_articles.append(article_data)
                
                # Calculate overall sentiment
                if sentiment['label'] == 'POSITIVE':
                    total_scores += sentiment['score']
                    num_articles += 1
                elif sentiment['label'] == 'NEGATIVE':
                    total_scores -= sentiment['score']
                    num_articles += 1
                
                # Add delay to avoid rate limiting
                time.sleep(0.5)
            
            # Calculate final sentiment
            final_score = total_scores / max(num_articles, 1)
            overall_sentiment = 'POSITIVE' if final_score > 0 else 'NEGATIVE' if final_score < 0 else 'NEUTRAL'
            
            return {
                'ticker': ticker,
                'keyword': keyword,
                'timestamp': datetime.now().isoformat(),
                'total_articles_found': len(feed.entries),
                'articles_analyzed': len(analyzed_articles),
                'overall_sentiment': overall_sentiment,
                'sentiment_score': final_score,
                'articles': analyzed_articles
            }
            
        except Exception as e:
            return {
                'error': f'Error analyzing market sentiment: {str(e)}',
                'code': 500
            }

# Initialize sentiment analyzer
analyzer = SentimentAnalyzer()

@sentiment_ns.route('/analyze')
class MarketSentimentAnalysis(Resource):
    @api.expect(sentiment_request)
    @api.marshal_with(sentiment_response, code=200, description='Successful sentiment analysis')
    @api.marshal_with(error_response, code=400, description='Bad request')
    @api.marshal_with(error_response, code=500, description='Internal server error')
    def post(self):
        """
        Analyze market sentiment for a specific ticker and keyword
        
        This endpoint fetches recent news articles for a given ticker symbol,
        filters them by keyword, and performs sentiment analysis using Google Gemini 2.5.
        """
        try:
            data = request.get_json()
            
            if not data:
                return {'error': 'No JSON data provided', 'code': 400}, 400
            
            ticker = data.get('ticker')
            keyword = data.get('keyword')
            max_articles = data.get('max_articles', 10)
            
            if not ticker or not keyword:
                return {'error': 'Both ticker and keyword are required', 'code': 400}, 400
            
            result = analyzer.analyze_market_sentiment(ticker, keyword, max_articles)
            
            if 'error' in result:
                return result, result.get('code', 500)
            
            return result, 200
            
        except Exception as e:
            return {'error': str(e), 'code': 500}, 500

single_text_response = api.model('SingleTextResponse', {
    'text': fields.String(description='Original text'),
    'sentiment_label': fields.String(description='Sentiment classification', enum=['POSITIVE', 'NEGATIVE', 'NEUTRAL']),
    'sentiment_score': fields.Float(description='Confidence score'),
    'timestamp': fields.String(description='Analysis timestamp')
})

@sentiment_ns.route('/analyze-text')
class SingleTextSentimentAnalysis(Resource):
    @api.expect(single_text_request)
    @api.marshal_with(single_text_response, code=200, description='Successful sentiment analysis')
    @api.marshal_with(error_response, code=400, description='Bad request')
    def post(self):
        """
        Analyze sentiment of a single text string
        
        This endpoint performs sentiment analysis on any text using Google Gemini 2.5.
        Useful for testing or analyzing individual pieces of content.
        """
        try:
            data = request.get_json()
            
            if not data or not data.get('text'):
                return {'error': 'Text field is required', 'code': 400}, 400
            
            text = data.get('text')
            sentiment = analyzer.analyze_sentiment_with_gemini(text)
            
            return {
                'text': text,
                'sentiment_label': sentiment['label'],
                'sentiment_score': sentiment['score'],
                'timestamp': datetime.now().isoformat()
            }, 200
            
        except Exception as e:
            return {'error': str(e), 'code': 500}, 500

@sentiment_ns.route('/health')
class HealthCheck(Resource):
    @api.marshal_with(health_response, code=200, description='API health status')
    def get(self):
        """
        API health check endpoint
        
        Returns the current status of the API and its dependencies.
        """
        health_status = {
            'status': 'healthy',
            'timestamp': datetime.now().isoformat(),
            'version': '1.0',
            'gemini_configured': bool(analyzer.model)
        }
        
        if not analyzer.model:
            health_status['status'] = 'warning'
            health_status['message'] = 'Gemini API not configured'
        
        return health_status, 200

# Root endpoint
@api.route('/info')
class ApiInfo(Resource):
    def get(self):
        """Get API information and available endpoints"""
        return {
            'message': 'Market Sentiment Analysis API',
            'version': '1.0',
            'documentation': '/docs/',
            'endpoints': {
                'sentiment_analysis': '/api/v1/sentiment/analyze',
                'text_analysis': '/api/v1/sentiment/analyze-text',
                'health_check': '/api/v1/sentiment/health'
            }
        }

if __name__ == '__main__':
    print("🚀 Starting Market Sentiment Analysis API...")
    print("📚 API Documentation available at: http://localhost:5000/docs/")
    print("🔍 Health check available at: http://localhost:5000/api/v1/sentiment/health")
    app.run(debug=True, host='0.0.0.0', port=5000)
v g 