"""
Market Sentiment Analysis API with Historical Tracking
"""

from flask import Flask, request
from flask_restx import Api, Resource, fields
from flask_cors import CORS
import feedparser
import google.generativeai as genai
import os
import json
import re
import sqlite3
from dotenv import load_dotenv
from datetime import datetime, timedelta
import time
from typing import List, Dict, Any
import ssl
import urllib.request

# Disable SSL certificate verification for feedparser
ssl._create_default_https_context = ssl._create_unverified_context

# Load environment variables
load_dotenv()

# Initialize Flask app
app = Flask(__name__)
CORS(app)

# Configure Flask-RESTX API
api = Api(
    app,
    version='2.0',
    title='Market Sentiment Analysis API with Historical Tracking',
    description='Analyze market sentiment using Google Gemini 2.5 AI with historical tracking',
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

# Database setup
DATABASE = 'sentiment_history.db'

def init_database():
    """Initialize SQLite database for historical tracking"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    # Create sentiment_analyses table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS sentiment_analyses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker TEXT NOT NULL,
            keyword TEXT NOT NULL,
            overall_sentiment TEXT NOT NULL,
            sentiment_score REAL NOT NULL,
            articles_analyzed INTEGER NOT NULL,
            timestamp TEXT NOT NULL,
            analysis_data TEXT NOT NULL
        )
    ''')
    
    # Create sentiment_trends table for aggregated data
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS sentiment_trends (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker TEXT NOT NULL,
            date TEXT NOT NULL,
            avg_sentiment_score REAL NOT NULL,
            total_analyses INTEGER NOT NULL,
            positive_count INTEGER NOT NULL,
            negative_count INTEGER NOT NULL,
            neutral_count INTEGER NOT NULL,
            UNIQUE(ticker, date)
        )
    ''')
    
    conn.commit()
    conn.close()

def save_sentiment_analysis(ticker: str, keyword: str, overall_sentiment: str, 
                          sentiment_score: float, articles_analyzed: int, 
                          analysis_data: dict) -> int:
    """Save sentiment analysis to database"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    timestamp = datetime.now().isoformat()
    
    cursor.execute('''
        INSERT INTO sentiment_analyses 
        (ticker, keyword, overall_sentiment, sentiment_score, articles_analyzed, timestamp, analysis_data)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', (ticker, keyword, overall_sentiment, sentiment_score, articles_analyzed, 
          timestamp, json.dumps(analysis_data)))
    
    analysis_id = cursor.lastrowid
    
    # Update daily trends
    update_daily_trends(ticker, overall_sentiment, sentiment_score)
    
    conn.commit()
    conn.close()
    
    return analysis_id

def update_daily_trends(ticker: str, sentiment: str, score: float):
    """Update daily sentiment trends"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    today = datetime.now().strftime('%Y-%m-%d')
    
    # Check if trend exists for today
    cursor.execute('''
        SELECT * FROM sentiment_trends WHERE ticker = ? AND date = ?
    ''', (ticker, today))
    
    existing = cursor.fetchone()
    
    if existing:
        # Update existing trend
        total_analyses = existing[3] + 1
        avg_score = (existing[2] * existing[3] + score) / total_analyses
        
        positive_count = existing[4] + (1 if sentiment == 'POSITIVE' else 0)
        negative_count = existing[5] + (1 if sentiment == 'NEGATIVE' else 0)
        neutral_count = existing[6] + (1 if sentiment == 'NEUTRAL' else 0)
        
        cursor.execute('''
            UPDATE sentiment_trends 
            SET avg_sentiment_score = ?, total_analyses = ?, 
                positive_count = ?, negative_count = ?, neutral_count = ?
            WHERE ticker = ? AND date = ?
        ''', (avg_score, total_analyses, positive_count, negative_count, neutral_count, ticker, today))
    else:
        # Create new trend
        positive_count = 1 if sentiment == 'POSITIVE' else 0
        negative_count = 1 if sentiment == 'NEGATIVE' else 0
        neutral_count = 1 if sentiment == 'NEUTRAL' else 0
        
        cursor.execute('''
            INSERT INTO sentiment_trends 
            (ticker, date, avg_sentiment_score, total_analyses, positive_count, negative_count, neutral_count)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (ticker, today, score, 1, positive_count, negative_count, neutral_count))
    
    conn.commit()
    conn.close()

def get_sentiment_history(ticker: str = None, days: int = 30, limit: int = 100) -> List[Dict]:
    """Get historical sentiment analyses"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    query = '''
        SELECT id, ticker, keyword, overall_sentiment, sentiment_score, 
               articles_analyzed, timestamp
        FROM sentiment_analyses
    '''
    params = []
    
    if ticker:
        query += ' WHERE ticker = ?'
        params.append(ticker)
    
    if days:
        cutoff_date = (datetime.now() - timedelta(days=days)).isoformat()
        if ticker:
            query += ' AND timestamp >= ?'
        else:
            query += ' WHERE timestamp >= ?'
        params.append(cutoff_date)
    
    query += ' ORDER BY timestamp DESC LIMIT ?'
    params.append(limit)
    
    cursor.execute(query, params)
    rows = cursor.fetchall()
    
    results = []
    for row in rows:
        results.append({
            'id': row[0],
            'ticker': row[1],
            'keyword': row[2],
            'overall_sentiment': row[3],
            'sentiment_score': row[4],
            'articles_analyzed': row[5],
            'timestamp': row[6]
        })
    
    conn.close()
    return results

def get_sentiment_trends(ticker: str = None, days: int = 30) -> List[Dict]:
    """Get sentiment trends over time"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    cutoff_date = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d')
    
    query = '''
        SELECT ticker, date, avg_sentiment_score, total_analyses,
               positive_count, negative_count, neutral_count
        FROM sentiment_trends
        WHERE date >= ?
    '''
    params = [cutoff_date]
    
    if ticker:
        query += ' AND ticker = ?'
        params.append(ticker)
    
    query += ' ORDER BY date ASC'
    
    cursor.execute(query, params)
    rows = cursor.fetchall()
    
    results = []
    for row in rows:
        results.append({
            'ticker': row[0],
            'date': row[1],
            'avg_sentiment_score': row[2],
            'total_analyses': row[3],
            'positive_count': row[4],
            'negative_count': row[5],
            'neutral_count': row[6],
            'dominant_sentiment': 'POSITIVE' if row[4] > max(row[5], row[6]) else 'NEGATIVE' if row[5] > row[6] else 'NEUTRAL'
        })
    
    conn.close()
    return results

# Initialize database
init_database()

# API Models
sentiment_request_model = api.model('SentimentRequest', {
    'ticker': fields.String(required=True, description='Stock ticker (e.g. GC=F)', example='GC=F'),
    'keyword': fields.String(required=True, description='Search keyword', example='gold'),
    'max_articles': fields.Integer(description='Max articles to analyze', default=5)
})

text_request_model = api.model('TextRequest', {
    'text': fields.String(required=True, description='Text to analyze', example='Gold prices rising')
})

history_query_model = api.model('HistoryQuery', {
    'ticker': fields.String(description='Filter by ticker', required=False),
    'days': fields.Integer(description='Number of days to look back', default=30),
    'limit': fields.Integer(description='Maximum number of records', default=100)
})

trends_query_model = api.model('TrendsQuery', {
    'ticker': fields.String(description='Filter by ticker', required=False),
    'days': fields.Integer(description='Number of days to look back', default=30)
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
            try:
                feed = feedparser.parse(rss_url)
            except Exception as e:
                return {'error': f'Failed to fetch RSS feed: {str(e)}'}, 500
            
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
            
            result = {
                'ticker': ticker,
                'keyword': keyword,
                'timestamp': datetime.now().isoformat(),
                'articles_analyzed': len(articles),
                'overall_sentiment': overall_sentiment,
                'sentiment_score': final_score,
                'articles': articles
            }
            
            # Save to database
            # analysis_id = save_sentiment_analysis(
            #     ticker, keyword, overall_sentiment, 
            #     final_score, len(articles), result
            # )
            # result['id'] = analysis_id
            
            return result
            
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

@api.route('/sentiment/history')
class SentimentHistory(Resource):
    @api.expect(history_query_model)
    def post(self):
        """Get historical sentiment analyses with optional filtering"""
        try:
            data = request.get_json() if request.is_json else {}
            ticker = data.get('ticker')
            days = data.get('days', 30)
            limit = data.get('limit', 100)
            
            history = get_sentiment_history(ticker, days, limit)
            
            return {
                'history': history,
                'total_records': len(history),
                'filters': {
                    'ticker': ticker,
                    'days': days,
                    'limit': limit
                }
            }
            
        except Exception as e:
            return {'error': str(e)}, 500

    def get(self):
        """Get recent sentiment analyses"""
        try:
            ticker = request.args.get('ticker')
            days = int(request.args.get('days', 30))
            limit = int(request.args.get('limit', 100))
            
            history = get_sentiment_history(ticker, days, limit)
            
            return {
                'history': history,
                'total_records': len(history),
                'filters': {
                    'ticker': ticker,
                    'days': days,
                    'limit': limit
                }
            }
            
        except Exception as e:
            return {'error': str(e)}, 500

@api.route('/sentiment/trends')
class SentimentTrends(Resource):
    @api.expect(trends_query_model)
    def post(self):
        """Get sentiment trends over time"""
        try:
            data = request.get_json() if request.is_json else {}
            ticker = data.get('ticker')
            days = data.get('days', 30)
            
            trends = get_sentiment_trends(ticker, days)
            
            return {
                'trends': trends,
                'total_days': len(trends),
                'filters': {
                    'ticker': ticker,
                    'days': days
                }
            }
            
        except Exception as e:
            return {'error': str(e)}, 500

    def get(self):
        """Get sentiment trends over time"""
        try:
            ticker = request.args.get('ticker')
            days = int(request.args.get('days', 30))
            
            trends = get_sentiment_trends(ticker, days)
            
            # Calculate summary statistics
            if trends:
                avg_score = sum(t['avg_sentiment_score'] for t in trends) / len(trends)
                total_positive = sum(t['positive_count'] for t in trends)
                total_negative = sum(t['negative_count'] for t in trends)
                total_neutral = sum(t['neutral_count'] for t in trends)
                
                summary = {
                    'average_sentiment_score': avg_score,
                    'total_positive': total_positive,
                    'total_negative': total_negative,
                    'total_neutral': total_neutral,
                    'sentiment_distribution': {
                        'positive_percentage': (total_positive / (total_positive + total_negative + total_neutral)) * 100 if (total_positive + total_negative + total_neutral) > 0 else 0,
                        'negative_percentage': (total_negative / (total_positive + total_negative + total_neutral)) * 100 if (total_positive + total_negative + total_neutral) > 0 else 0,
                        'neutral_percentage': (total_neutral / (total_positive + total_negative + total_neutral)) * 100 if (total_positive + total_negative + total_neutral) > 0 else 0
                    }
                }
            else:
                summary = {}
            
            return {
                'trends': trends,
                'summary': summary,
                'total_days': len(trends),
                'filters': {
                    'ticker': ticker,
                    'days': days
                }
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
            'version': '2.0',
            'features': ['historical_tracking', 'trend_analysis', 'sentiment_analysis']
        }

@app.route('/')
def home():
    return {
        'message': 'Market Sentiment Analysis API with Historical Tracking',
        'documentation': '/docs/',
        'version': '2.0',
        'features': ['historical_tracking', 'trend_analysis', 'sentiment_analysis']
    }

if __name__ == '__main__':
    print("🚀 Starting Market Sentiment Analysis API with Historical Tracking...")
    print("📚 Documentation: http://localhost:5000/docs/")
    print("🔍 Health check: http://localhost:5000/health")
    print("📊 Historical data: http://localhost:5000/sentiment/history")
    print("📈 Trends: http://localhost:5000/sentiment/trends")
    app.run(debug=True, use_reloader=False, host='0.0.0.0', port=5000)
