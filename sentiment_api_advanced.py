"""
Advanced Market Sentiment Analysis API
Enhanced with historical tracking, multiple data sources, and advanced features
"""

from flask import Flask, request, jsonify
from flask_restx import Api, Resource, fields
from flask_cors import CORS
import feedparser
import google.generativeai as genai
import os
import json
import re
from dotenv import load_dotenv
from datetime import datetime, timedelta
import time
import sqlite3
import pandas as pd
import yfinance as yf
from typing import Dict, List, Any, Optional
import threading
import schedule
import smtplib
from email.mime.text import MimeText
from email.mime.multipart import MimeMultipart

# Load environment variables
load_dotenv()

# Initialize Flask app
app = Flask(__name__)
CORS(app)

# Configure Flask-RESTX API
api = Api(
    app,
    version='2.0',
    title='Advanced Market Sentiment Analysis API',
    description='Enhanced sentiment analysis with historical tracking, multiple data sources, and AI-powered insights',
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
DATABASE_PATH = 'sentiment_history.db'

def init_database():
    """Initialize SQLite database for historical data"""
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    # Sentiment history table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS sentiment_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            ticker TEXT NOT NULL,
            keyword TEXT NOT NULL,
            overall_sentiment TEXT NOT NULL,
            sentiment_score REAL NOT NULL,
            articles_analyzed INTEGER NOT NULL,
            confidence_score REAL DEFAULT 0.5,
            news_sources TEXT DEFAULT 'yahoo',
            market_cap REAL,
            stock_price REAL,
            volume INTEGER
        )
    ''')
    
    # News articles table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS news_articles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            ticker TEXT NOT NULL,
            title TEXT NOT NULL,
            link TEXT UNIQUE NOT NULL,
            published TEXT NOT NULL,
            summary TEXT NOT NULL,
            sentiment_label TEXT NOT NULL,
            sentiment_score REAL NOT NULL,
            news_source TEXT DEFAULT 'yahoo'
        )
    ''')
    
    # User preferences table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS user_preferences (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT UNIQUE NOT NULL,
            watchlist TEXT NOT NULL DEFAULT '[]',
            alert_settings TEXT NOT NULL DEFAULT '{}',
            theme TEXT DEFAULT 'light',
            email TEXT,
            created_at TEXT NOT NULL
        )
    ''')
    
    # Alerts table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            ticker TEXT NOT NULL,
            alert_type TEXT NOT NULL,
            threshold_value REAL NOT NULL,
            is_active BOOLEAN DEFAULT TRUE,
            created_at TEXT NOT NULL,
            last_triggered TEXT
        )
    ''')
    
    conn.commit()
    conn.close()

# Initialize database
init_database()

# News sources configuration
NEWS_SOURCES = {
    'yahoo': {
        'url_template': 'https://finance.yahoo.com/rss/headline?s={}',
        'name': 'Yahoo Finance'
    },
    'google': {
        'url_template': 'https://news.google.com/rss/search?q={}+stock&hl=en-US&gl=US&ceid=US:en',
        'name': 'Google News'
    },
    'reuters': {
        'url_template': 'https://feeds.reuters.com/reuters/businessNews',
        'name': 'Reuters Business'
    }
}

class DatabaseManager:
    """Handles all database operations"""
    
    @staticmethod
    def save_sentiment_analysis(data: dict):
        """Save sentiment analysis to database"""
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO sentiment_history 
            (timestamp, ticker, keyword, overall_sentiment, sentiment_score, 
             articles_analyzed, confidence_score, news_sources, stock_price, volume)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            data['timestamp'], data['ticker'], data['keyword'], 
            data['overall_sentiment'], data['sentiment_score'],
            data['articles_analyzed'], data.get('confidence_score', 0.5),
            data.get('news_sources', 'yahoo'), data.get('stock_price'),
            data.get('volume')
        ))
        
        conn.commit()
        conn.close()
    
    @staticmethod
    def save_news_articles(articles: List[dict], ticker: str):
        """Save news articles to database"""
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        for article in articles:
            try:
                cursor.execute('''
                    INSERT OR IGNORE INTO news_articles 
                    (timestamp, ticker, title, link, published, summary, 
                     sentiment_label, sentiment_score, news_source)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    datetime.now().isoformat(), ticker, article['title'],
                    article['link'], article['published'], article.get('summary', ''),
                    article['sentiment_label'], article['sentiment_score'],
                    article.get('news_source', 'yahoo')
                ))
            except sqlite3.IntegrityError:
                # Article already exists
                continue
        
        conn.commit()
        conn.close()
    
    @staticmethod
    def get_sentiment_history(ticker: str, days: int = 30) -> List[dict]:
        """Get historical sentiment data"""
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        start_date = (datetime.now() - timedelta(days=days)).isoformat()
        
        cursor.execute('''
            SELECT * FROM sentiment_history 
            WHERE ticker = ? AND timestamp >= ?
            ORDER BY timestamp DESC
        ''', (ticker, start_date))
        
        columns = [desc[0] for desc in cursor.description]
        results = [dict(zip(columns, row)) for row in cursor.fetchall()]
        
        conn.close()
        return results
    
    @staticmethod
    def get_trending_tickers(days: int = 7) -> List[dict]:
        """Get trending tickers based on analysis frequency"""
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        start_date = (datetime.now() - timedelta(days=days)).isoformat()
        
        cursor.execute('''
            SELECT ticker, COUNT(*) as analysis_count,
                   AVG(sentiment_score) as avg_sentiment,
                   MAX(timestamp) as last_analysis
            FROM sentiment_history 
            WHERE timestamp >= ?
            GROUP BY ticker
            ORDER BY analysis_count DESC, avg_sentiment DESC
            LIMIT 10
        ''', (start_date,))
        
        columns = [desc[0] for desc in cursor.description]
        results = [dict(zip(columns, row)) for row in cursor.fetchall()]
        
        conn.close()
        return results

class MarketDataProvider:
    """Provides stock market data from various sources"""
    
    @staticmethod
    def get_stock_data(ticker: str) -> dict:
        """Get current stock data using yfinance"""
        try:
            stock = yf.Ticker(ticker)
            info = stock.info
            history = stock.history(period="1d")
            
            if not history.empty:
                current_price = history['Close'].iloc[-1]
                volume = history['Volume'].iloc[-1]
            else:
                current_price = info.get('currentPrice', 0)
                volume = info.get('volume', 0)
            
            return {
                'ticker': ticker,
                'current_price': float(current_price) if current_price else 0,
                'volume': int(volume) if volume else 0,
                'market_cap': info.get('marketCap', 0),
                'pe_ratio': info.get('trailingPE', 0),
                'dividend_yield': info.get('dividendYield', 0),
                'fifty_two_week_high': info.get('fiftyTwoWeekHigh', 0),
                'fifty_two_week_low': info.get('fiftyTwoWeekLow', 0),
                'company_name': info.get('longName', ticker)
            }
        except Exception as e:
            print(f"Error fetching stock data for {ticker}: {e}")
            return {'ticker': ticker, 'current_price': 0, 'volume': 0}

class AdvancedSentimentAnalyzer:
    """Enhanced sentiment analysis with multiple models and confidence scoring"""
    
    def __init__(self):
        self.model = model
        self.confidence_threshold = 0.7
    
    def analyze_sentiment_with_confidence(self, text: str) -> dict:
        """Analyze sentiment with confidence scoring"""
        if not self.model:
            return self._fallback_sentiment(text)
        
        prompt = f"""
        Analyze the sentiment of this financial text with high precision.
        
        Return ONLY a JSON object with these exact fields:
        {{
            "label": "POSITIVE" | "NEGATIVE" | "NEUTRAL",
            "score": confidence_score_0_to_1,
            "confidence": analysis_confidence_0_to_1,
            "key_factors": ["factor1", "factor2", "factor3"],
            "risk_level": "LOW" | "MEDIUM" | "HIGH"
        }}
        
        Text: "{text}"
        
        JSON Response:
        """
        
        try:
            response = self.model.generate_content(prompt)
            result = json.loads(re.search(r'\{.*\}', response.text, re.DOTALL).group())
            
            # Validate response structure
            required_fields = ['label', 'score', 'confidence', 'key_factors', 'risk_level']
            if all(field in result for field in required_fields):
                return result
            else:
                return self._fallback_sentiment(text)
                
        except Exception as e:
            print(f"Error in sentiment analysis: {e}")
            return self._fallback_sentiment(text)
    
    def _fallback_sentiment(self, text: str) -> dict:
        """Fallback sentiment analysis using keyword matching"""
        positive_words = ['gain', 'rise', 'up', 'bull', 'growth', 'profit', 'strong', 'beat', 'exceed']
        negative_words = ['fall', 'drop', 'down', 'bear', 'loss', 'weak', 'miss', 'decline']
        
        text_lower = text.lower()
        positive_count = sum(1 for word in positive_words if word in text_lower)
        negative_count = sum(1 for word in negative_words if word in text_lower)
        
        if positive_count > negative_count:
            sentiment = 'POSITIVE'
            score = 0.6 + (positive_count * 0.1)
        elif negative_count > positive_count:
            sentiment = 'NEGATIVE'
            score = 0.6 + (negative_count * 0.1)
        else:
            sentiment = 'NEUTRAL'
            score = 0.5
        
        return {
            'label': sentiment,
            'score': min(score, 1.0),
            'confidence': 0.6,
            'key_factors': ['keyword_analysis'],
            'risk_level': 'MEDIUM'
        }
    
    def analyze_multiple_sources(self, ticker: str, keyword: str, max_articles: int = 10) -> dict:
        """Analyze sentiment from multiple news sources"""
        all_articles = []
        source_results = {}
        
        for source_name, source_config in NEWS_SOURCES.items():
            try:
                if source_name == 'yahoo':
                    url = source_config['url_template'].format(ticker)
                else:
                    url = source_config['url_template'].format(f"{ticker} {keyword}")
                
                feed = feedparser.parse(url)
                articles = self._process_feed(feed, ticker, keyword, source_name, max_articles // len(NEWS_SOURCES))
                
                all_articles.extend(articles)
                source_results[source_name] = {
                    'articles_found': len(articles),
                    'source_name': source_config['name']
                }
                
                time.sleep(0.5)  # Rate limiting
                
            except Exception as e:
                print(f"Error processing {source_name}: {e}")
                source_results[source_name] = {
                    'articles_found': 0,
                    'error': str(e)
                }
        
        # Calculate overall sentiment
        if all_articles:
            sentiment_scores = []
            confidence_scores = []
            
            for article in all_articles:
                if article['sentiment_label'] == 'POSITIVE':
                    sentiment_scores.append(article['sentiment_score'])
                elif article['sentiment_label'] == 'NEGATIVE':
                    sentiment_scores.append(-article['sentiment_score'])
                
                confidence_scores.append(article.get('confidence_score', 0.5))
            
            overall_score = sum(sentiment_scores) / len(sentiment_scores) if sentiment_scores else 0
            overall_confidence = sum(confidence_scores) / len(confidence_scores)
            overall_sentiment = 'POSITIVE' if overall_score > 0.1 else 'NEGATIVE' if overall_score < -0.1 else 'NEUTRAL'
            
            # Get stock data
            stock_data = MarketDataProvider.get_stock_data(ticker)
            
            result = {
                'ticker': ticker,
                'keyword': keyword,
                'timestamp': datetime.now().isoformat(),
                'articles_analyzed': len(all_articles),
                'overall_sentiment': overall_sentiment,
                'sentiment_score': overall_score,
                'confidence_score': overall_confidence,
                'articles': all_articles[:20],  # Limit response size
                'source_breakdown': source_results,
                'stock_data': stock_data,
                'risk_analysis': self._calculate_risk_metrics(all_articles, stock_data)
            }
            
            # Save to database
            DatabaseManager.save_sentiment_analysis(result)
            DatabaseManager.save_news_articles(all_articles, ticker)
            
            return result
        else:
            return {
                'error': 'No articles found matching criteria',
                'ticker': ticker,
                'keyword': keyword,
                'timestamp': datetime.now().isoformat()
            }
    
    def _process_feed(self, feed, ticker: str, keyword: str, source_name: str, max_articles: int) -> List[dict]:
        """Process RSS feed and extract articles"""
        articles = []
        
        for entry in feed.entries[:max_articles * 2]:  # Get extra to filter
            if keyword.lower() not in (entry.get('title', '').lower() + entry.get('summary', '').lower()):
                continue
            
            text_to_analyze = entry.get('title', '') + " " + entry.get('summary', '')
            sentiment = self.analyze_sentiment_with_confidence(text_to_analyze)
            
            article_data = {
                'title': entry.get('title', 'N/A'),
                'link': entry.get('link', 'N/A'),
                'published': entry.get('published', 'N/A'),
                'summary': entry.get('summary', 'N/A')[:300] + '...' if len(entry.get('summary', '')) > 300 else entry.get('summary', 'N/A'),
                'sentiment_label': sentiment['label'],
                'sentiment_score': sentiment['score'],
                'confidence_score': sentiment.get('confidence', 0.5),
                'key_factors': sentiment.get('key_factors', []),
                'risk_level': sentiment.get('risk_level', 'MEDIUM'),
                'news_source': source_name
            }
            
            articles.append(article_data)
            
            if len(articles) >= max_articles:
                break
        
        return articles
    
    def _calculate_risk_metrics(self, articles: List[dict], stock_data: dict) -> dict:
        """Calculate risk metrics based on sentiment and stock data"""
        if not articles:
            return {'risk_level': 'UNKNOWN', 'risk_score': 0.5}
        
        # Sentiment volatility
        sentiment_scores = [article['sentiment_score'] for article in articles]
        sentiment_std = pd.Series(sentiment_scores).std() if len(sentiment_scores) > 1 else 0
        
        # News volume risk
        news_volume_risk = min(len(articles) / 20, 1.0)  # More news = higher risk
        
        # Price volatility (if available)
        price_risk = 0.5  # Default
        if stock_data.get('current_price') and stock_data.get('fifty_two_week_high') and stock_data.get('fifty_two_week_low'):
            price_range = stock_data['fifty_two_week_high'] - stock_data['fifty_two_week_low']
            current_position = (stock_data['current_price'] - stock_data['fifty_two_week_low']) / price_range
            price_risk = abs(0.5 - current_position) * 2  # Higher risk at extremes
        
        # Combined risk score
        risk_score = (sentiment_std * 0.4 + news_volume_risk * 0.3 + price_risk * 0.3)
        
        if risk_score < 0.3:
            risk_level = 'LOW'
        elif risk_score < 0.7:
            risk_level = 'MEDIUM'
        else:
            risk_level = 'HIGH'
        
        return {
            'risk_level': risk_level,
            'risk_score': risk_score,
            'sentiment_volatility': sentiment_std,
            'news_volume_factor': news_volume_risk,
            'price_volatility_factor': price_risk
        }

# Initialize analyzer
analyzer = AdvancedSentimentAnalyzer()

# API Models
sentiment_request_model = api.model('SentimentRequest', {
    'ticker': fields.String(required=True, description='Stock ticker', example='GC=F'),
    'keyword': fields.String(required=True, description='Search keyword', example='gold'),
    'max_articles': fields.Integer(description='Max articles to analyze', default=10),
    'sources': fields.List(fields.String, description='News sources to use', default=['yahoo'])
})

# API Routes
@api.route('/sentiment/analyze')
class AdvancedSentimentAnalysis(Resource):
    @api.expect(sentiment_request_model)
    def post(self):
        """Enhanced sentiment analysis with multiple sources and historical tracking"""
        try:
            data = request.get_json()
            ticker = data['ticker']
            keyword = data['keyword']
            max_articles = data.get('max_articles', 10)
            
            result = analyzer.analyze_multiple_sources(ticker, keyword, max_articles)
            return result
            
        except Exception as e:
            return {'error': str(e)}, 500

@api.route('/sentiment/history/<string:ticker>')
class SentimentHistory(Resource):
    def get(self, ticker):
        """Get historical sentiment data for a ticker"""
        days = request.args.get('days', 30, type=int)
        history = DatabaseManager.get_sentiment_history(ticker, days)
        return {'ticker': ticker, 'history': history}

@api.route('/sentiment/trending')
class TrendingTickers(Resource):
    def get(self):
        """Get trending tickers based on analysis activity"""
        days = request.args.get('days', 7, type=int)
        trending = DatabaseManager.get_trending_tickers(days)
        return {'trending_tickers': trending}

@api.route('/market/stock/<string:ticker>')
class StockData(Resource):
    def get(self, ticker):
        """Get current stock market data"""
        stock_data = MarketDataProvider.get_stock_data(ticker)
        return stock_data

@api.route('/sentiment/compare')
class CompareSentiment(Resource):
    def post(self):
        """Compare sentiment across multiple tickers"""
        try:
            data = request.get_json()
            tickers = data.get('tickers', [])
            keyword = data.get('keyword', 'stock')
            
            results = {}
            for ticker in tickers[:5]:  # Limit to 5 tickers
                try:
                    result = analyzer.analyze_multiple_sources(ticker, keyword, 5)
                    results[ticker] = {
                        'sentiment': result.get('overall_sentiment'),
                        'score': result.get('sentiment_score'),
                        'confidence': result.get('confidence_score'),
                        'articles_count': result.get('articles_analyzed', 0),
                        'stock_data': result.get('stock_data', {})
                    }
                except Exception as e:
                    results[ticker] = {'error': str(e)}
                
                time.sleep(0.5)  # Rate limiting
            
            return {'comparison_results': results}
            
        except Exception as e:
            return {'error': str(e)}, 500

@api.route('/health')
class Health(Resource):
    def get(self):
        """Enhanced health check with system status"""
        db_status = 'healthy'
        try:
            conn = sqlite3.connect(DATABASE_PATH)
            conn.close()
        except:
            db_status = 'error'
        
        return {
            'status': 'healthy' if analyzer.model and db_status == 'healthy' else 'degraded',
            'timestamp': datetime.now().isoformat(),
            'gemini_configured': bool(analyzer.model),
            'database_status': db_status,
            'version': '2.0',
            'features': {
                'historical_tracking': True,
                'multiple_sources': True,
                'risk_analysis': True,
                'stock_data': True
            }
        }

if __name__ == '__main__':
    print("🚀 Starting Advanced Market Sentiment Analysis API v2.0...")
    print("📊 Features: Historical tracking, Multiple sources, Risk analysis")
    print("📚 Documentation: http://localhost:5000/docs/")
    print("🔍 Health check: http://localhost:5000/health")
    app.run(debug=True, host='0.0.0.0', port=5000)
