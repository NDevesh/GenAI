"""
Advanced Market Sentiment Analysis API with Enhanced Features
Simplified version without email functionality for now
"""

import os
import json
import sqlite3
import logging
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Any
import feedparser
import google.generativeai as genai
from flask import Flask, request, jsonify
from flask_restx import Api, Resource, fields
from flask_cors import CORS
import pandas as pd
import yfinance as yf
from dataclasses import dataclass
from functools import wraps
import time
import threading

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize Flask app
app = Flask(__name__)
CORS(app)

# Configure Flask-RESTX
api = Api(app, version='2.0', title='Advanced Market Sentiment Analysis API',
         description='AI-Powered Market Sentiment Analysis with Real-time Data',
         doc='/docs/')

# Namespaces
sentiment_ns = api.namespace('sentiment', description='Sentiment Analysis Operations')
market_ns = api.namespace('market', description='Market Data Operations')

@dataclass
class Config:
    """Configuration class"""
    GEMINI_API_KEY: str = os.getenv('GEMINI_API_KEY', 'AIzaSyB5dPl6Uj0hFdUxGCqrJJBBkYZ_p1EWvl0')
    DATABASE_PATH: str = 'advanced_sentiment.db'
    MAX_ARTICLES: int = 100
    CACHE_DURATION: int = 300  # 5 minutes
    RSS_FEEDS: Dict[str, str] = None

    def __post_init__(self):
        self.RSS_FEEDS = {
            'yahoo': 'https://feeds.finance.yahoo.com/rss/2.0/headline',
            'google': 'https://news.google.com/rss/search?q={ticker}&hl=en-US&gl=US&ceid=US:en',
            'reuters': 'https://www.reuters.com/rssFeed/businessNews'
        }

config = Config()

# Configure Gemini AI
genai.configure(api_key=config.GEMINI_API_KEY)
gemini_model = genai.GenerativeModel('gemini-1.5-pro')

class DatabaseManager:
    """Enhanced database manager for storing sentiment analysis data"""
    
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.init_database()
    
    def init_database(self):
        """Initialize database with required tables"""
        try:
            with sqlite3.connect(self.db_path) as conn:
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
                        confidence_score REAL NOT NULL,
                        articles_analyzed INTEGER NOT NULL,
                        stock_price REAL,
                        volume INTEGER,
                        market_cap REAL,
                        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                    )
                ''')
                
                # News articles table
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS news_articles (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        analysis_id INTEGER,
                        title TEXT NOT NULL,
                        link TEXT NOT NULL,
                        published TEXT,
                        summary TEXT,
                        sentiment_label TEXT NOT NULL,
                        sentiment_score REAL NOT NULL,
                        confidence_score REAL NOT NULL,
                        news_source TEXT NOT NULL,
                        FOREIGN KEY (analysis_id) REFERENCES sentiment_history (id)
                    )
                ''')
                
                # User preferences table
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS user_preferences (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        watchlist TEXT,
                        theme TEXT DEFAULT 'light',
                        email_alerts BOOLEAN DEFAULT FALSE,
                        alert_thresholds TEXT,
                        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
                    )
                ''')
                
                conn.commit()
                logger.info("Database initialized successfully")
        
        except Exception as e:
            logger.error(f"Database initialization error: {e}")
            raise
    
    def save_analysis(self, analysis_data: Dict) -> int:
        """Save sentiment analysis results to database"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                
                # Insert sentiment analysis
                cursor.execute('''
                    INSERT INTO sentiment_history 
                    (timestamp, ticker, keyword, overall_sentiment, sentiment_score, 
                     confidence_score, articles_analyzed, stock_price, volume, market_cap)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    analysis_data['timestamp'],
                    analysis_data['ticker'],
                    analysis_data['keyword'],
                    analysis_data['overall_sentiment'],
                    analysis_data['sentiment_score'],
                    analysis_data['confidence_score'],
                    analysis_data['articles_analyzed'],
                    analysis_data.get('stock_data', {}).get('current_price'),
                    analysis_data.get('stock_data', {}).get('volume'),
                    analysis_data.get('stock_data', {}).get('market_cap')
                ))
                
                analysis_id = cursor.lastrowid
                
                # Insert articles
                for article in analysis_data.get('articles', []):
                    cursor.execute('''
                        INSERT INTO news_articles 
                        (analysis_id, title, link, published, summary, sentiment_label, 
                         sentiment_score, confidence_score, news_source)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (
                        analysis_id,
                        article['title'],
                        article['link'],
                        article['published'],
                        article['summary'],
                        article['sentiment_label'],
                        article['sentiment_score'],
                        article['confidence_score'],
                        article['news_source']
                    ))
                
                conn.commit()
                return analysis_id
                
        except Exception as e:
            logger.error(f"Error saving analysis: {e}")
            raise
    
    def get_sentiment_history(self, ticker: str, days: int = 30) -> List[Dict]:
        """Retrieve sentiment history for a ticker"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                
                cursor.execute('''
                    SELECT * FROM sentiment_history 
                    WHERE ticker = ? AND timestamp >= ?
                    ORDER BY timestamp DESC
                ''', (ticker, (datetime.now() - timedelta(days=days)).isoformat()))
                
                columns = [description[0] for description in cursor.description]
                return [dict(zip(columns, row)) for row in cursor.fetchall()]
                
        except Exception as e:
            logger.error(f"Error retrieving sentiment history: {e}")
            return []
    
    def get_trending_tickers(self, days: int = 7) -> List[Dict]:
        """Get trending tickers based on analysis frequency"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                
                cursor.execute('''
                    SELECT ticker, COUNT(*) as analysis_count, 
                           AVG(sentiment_score) as avg_sentiment,
                           MAX(timestamp) as last_analysis
                    FROM sentiment_history 
                    WHERE timestamp >= ?
                    GROUP BY ticker
                    ORDER BY analysis_count DESC, avg_sentiment DESC
                    LIMIT 10
                ''', ((datetime.now() - timedelta(days=days)).isoformat(),))
                
                columns = [description[0] for description in cursor.description]
                return [dict(zip(columns, row)) for row in cursor.fetchall()]
                
        except Exception as e:
            logger.error(f"Error retrieving trending tickers: {e}")
            return []

class MarketDataProvider:
    """Enhanced market data provider using yfinance"""
    
    def __init__(self):
        self.cache = {}
        self.cache_duration = 300  # 5 minutes
    
    def get_stock_data(self, ticker: str) -> Optional[Dict]:
        """Get comprehensive stock data"""
        try:
            # Check cache first
            cache_key = f"stock_{ticker}"
            if cache_key in self.cache:
                cached_time, data = self.cache[cache_key]
                if time.time() - cached_time < self.cache_duration:
                    return data
            
            # Fetch fresh data
            stock = yf.Ticker(ticker)
            info = stock.info
            hist = stock.history(period="1d")
            
            if hist.empty:
                return None
            
            stock_data = {
                'ticker': ticker,
                'current_price': float(hist['Close'].iloc[-1]),
                'volume': int(hist['Volume'].iloc[-1]),
                'market_cap': info.get('marketCap', 0),
                'pe_ratio': info.get('trailingPE'),
                'dividend_yield': info.get('dividendYield'),
                'fifty_two_week_high': info.get('fiftyTwoWeekHigh'),
                'fifty_two_week_low': info.get('fiftyTwoWeekLow'),
                'company_name': info.get('longName', ticker)
            }
            
            # Cache the data
            self.cache[cache_key] = (time.time(), stock_data)
            return stock_data
            
        except Exception as e:
            logger.error(f"Error fetching stock data for {ticker}: {e}")
            return None

class AdvancedSentimentAnalyzer:
    """Enhanced sentiment analyzer with confidence scoring and risk assessment"""
    
    def __init__(self, model, db_manager: DatabaseManager):
        self.model = model
        self.db_manager = db_manager
        self.market_provider = MarketDataProvider()
    
    def analyze_sentiment(self, ticker: str, keyword: str, max_articles: int = 25, sources: List[str] = None) -> Dict:
        """Perform comprehensive sentiment analysis"""
        try:
            if sources is None:
                sources = ['yahoo', 'google']
            
            # Fetch articles from multiple sources
            all_articles = []
            source_breakdown = {}
            
            for source in sources:
                articles = self._fetch_articles_from_source(source, ticker, keyword, max_articles // len(sources))
                all_articles.extend(articles)
                
                if articles:
                    source_sentiments = [a['sentiment_score'] for a in articles]
                    source_breakdown[source] = {
                        'articles_count': len(articles),
                        'avg_sentiment_score': sum(source_sentiments) / len(source_sentiments),
                        'avg_sentiment_label': self._get_sentiment_label(sum(source_sentiments) / len(source_sentiments))
                    }
            
            # Limit total articles
            all_articles = all_articles[:max_articles]
            
            if not all_articles:
                raise ValueError("No articles found for analysis")
            
            # Calculate overall sentiment
            sentiment_scores = [article['sentiment_score'] for article in all_articles]
            confidence_scores = [article['confidence_score'] for article in all_articles]
            
            overall_score = sum(sentiment_scores) / len(sentiment_scores)
            overall_confidence = sum(confidence_scores) / len(confidence_scores)
            overall_sentiment = self._get_sentiment_label(overall_score)
            
            # Get stock data
            stock_data = self.market_provider.get_stock_data(ticker)
            
            # Calculate risk analysis
            risk_analysis = self._calculate_risk_analysis(sentiment_scores, confidence_scores, len(all_articles))
            
            # Prepare response
            analysis_result = {
                'ticker': ticker,
                'keyword': keyword,
                'timestamp': datetime.now().isoformat(),
                'articles_analyzed': len(all_articles),
                'overall_sentiment': overall_sentiment,
                'sentiment_score': overall_score,
                'confidence_score': overall_confidence,
                'articles': all_articles,
                'source_breakdown': source_breakdown,
                'stock_data': stock_data,
                'risk_analysis': risk_analysis
            }
            
            # Save to database
            self.db_manager.save_analysis(analysis_result)
            
            return analysis_result
            
        except Exception as e:
            logger.error(f"Error in sentiment analysis: {e}")
            raise
    
    def _fetch_articles_from_source(self, source: str, ticker: str, keyword: str, max_articles: int) -> List[Dict]:
        """Fetch articles from a specific source"""
        try:
            articles = []
            
            if source == 'yahoo':
                # Yahoo Finance RSS
                feed_url = f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={ticker}"
                feed = feedparser.parse(feed_url)
                
                for entry in feed.entries[:max_articles]:
                    if keyword.lower() in entry.title.lower() or keyword.lower() in entry.get('summary', '').lower():
                        article_sentiment = self._analyze_article_sentiment(entry.title, entry.get('summary', ''))
                        articles.append({
                            'title': entry.title,
                            'link': entry.link,
                            'published': entry.get('published', ''),
                            'summary': entry.get('summary', entry.title),
                            'sentiment_label': article_sentiment['label'],
                            'sentiment_score': article_sentiment['score'],
                            'confidence_score': article_sentiment['confidence'],
                            'key_factors': article_sentiment['factors'],
                            'risk_level': article_sentiment['risk_level'],
                            'news_source': 'yahoo'
                        })
            
            elif source == 'google':
                # Google News RSS (general business news)
                feed_url = f"https://news.google.com/rss/search?q={ticker}+{keyword}&hl=en-US&gl=US&ceid=US:en"
                feed = feedparser.parse(feed_url)
                
                for entry in feed.entries[:max_articles]:
                    article_sentiment = self._analyze_article_sentiment(entry.title, entry.get('summary', ''))
                    articles.append({
                        'title': entry.title,
                        'link': entry.link,
                        'published': entry.get('published', ''),
                        'summary': entry.get('summary', entry.title),
                        'sentiment_label': article_sentiment['label'],
                        'sentiment_score': article_sentiment['score'],
                        'confidence_score': article_sentiment['confidence'],
                        'key_factors': article_sentiment['factors'],
                        'risk_level': article_sentiment['risk_level'],
                        'news_source': 'google'
                    })
            
            return articles
            
        except Exception as e:
            logger.error(f"Error fetching articles from {source}: {e}")
            return []
    
    def _analyze_article_sentiment(self, title: str, content: str) -> Dict:
        """Analyze sentiment of individual article using Gemini AI"""
        try:
            prompt = f"""
            Analyze the sentiment of this financial news article with advanced scoring:

            Title: {title}
            Content: {content}

            Please provide:
            1. Sentiment label (POSITIVE, NEGATIVE, or NEUTRAL)
            2. Sentiment score (-1.0 to 1.0, where -1.0 is very negative, 0 is neutral, 1.0 is very positive)
            3. Confidence score (0.0 to 1.0, how confident you are in this assessment)
            4. Key factors (3-5 key words/phrases that influenced the sentiment)
            5. Risk level (LOW, MEDIUM, HIGH based on uncertainty and volatility indicators)

            Focus on financial implications, market impact, and investor sentiment.
            
            Respond in JSON format:
            {{
                "sentiment_label": "POSITIVE/NEGATIVE/NEUTRAL",
                "sentiment_score": float,
                "confidence_score": float,
                "key_factors": ["factor1", "factor2", "factor3"],
                "risk_level": "LOW/MEDIUM/HIGH"
            }}
            """
            
            response = self.model.generate_content(prompt)
            
            # Clean and parse response
            response_text = response.text.strip()
            if response_text.startswith('```json'):
                response_text = response_text[7:-3]
            elif response_text.startswith('```'):
                response_text = response_text[3:-3]
            
            result = json.loads(response_text)
            
            # Validate and normalize
            result['sentiment_score'] = max(-1.0, min(1.0, float(result.get('sentiment_score', 0))))
            result['confidence_score'] = max(0.0, min(1.0, float(result.get('confidence_score', 0.5))))
            result['sentiment_label'] = result.get('sentiment_label', 'NEUTRAL').upper()
            result['risk_level'] = result.get('risk_level', 'MEDIUM').upper()
            
            if 'key_factors' not in result:
                result['key_factors'] = ['market', 'financial', 'business']
            
            return result
            
        except Exception as e:
            logger.error(f"Error analyzing article sentiment: {e}")
            # Return neutral sentiment as fallback
            return {
                'label': 'NEUTRAL',
                'score': 0.0,
                'confidence': 0.3,
                'factors': ['analysis_error'],
                'risk_level': 'HIGH'
            }
    
    def _get_sentiment_label(self, score: float) -> str:
        """Convert sentiment score to label"""
        if score > 0.1:
            return 'POSITIVE'
        elif score < -0.1:
            return 'NEGATIVE'
        else:
            return 'NEUTRAL'
    
    def _calculate_risk_analysis(self, sentiment_scores: List[float], confidence_scores: List[float], article_count: int) -> Dict:
        """Calculate risk analysis based on sentiment data"""
        if not sentiment_scores:
            return {
                'risk_level': 'HIGH',
                'risk_score': 1.0,
                'sentiment_volatility': 1.0,
                'news_volume_factor': 0.0,
                'price_volatility_factor': 0.5
            }
        
        # Calculate sentiment volatility
        avg_sentiment = sum(sentiment_scores) / len(sentiment_scores)
        sentiment_variance = sum((s - avg_sentiment) ** 2 for s in sentiment_scores) / len(sentiment_scores)
        sentiment_volatility = min(1.0, sentiment_variance * 2)
        
        # Calculate confidence factor
        avg_confidence = sum(confidence_scores) / len(confidence_scores)
        confidence_factor = 1 - avg_confidence
        
        # News volume factor
        news_volume_factor = min(1.0, article_count / 50)
        
        # Overall risk score
        risk_score = (sentiment_volatility * 0.4 + confidence_factor * 0.4 + news_volume_factor * 0.2)
        
        # Risk level classification
        if risk_score < 0.3:
            risk_level = 'LOW'
        elif risk_score < 0.7:
            risk_level = 'MEDIUM'
        else:
            risk_level = 'HIGH'
        
        return {
            'risk_level': risk_level,
            'risk_score': risk_score,
            'sentiment_volatility': sentiment_volatility,
            'news_volume_factor': news_volume_factor,
            'price_volatility_factor': 0.5  # Placeholder for future price analysis
        }

# Initialize components
db_manager = DatabaseManager(config.DATABASE_PATH)
sentiment_analyzer = AdvancedSentimentAnalyzer(gemini_model, db_manager)

# API Models
sentiment_request = api.model('SentimentRequest', {
    'ticker': fields.String(required=True, description='Stock ticker symbol'),
    'keyword': fields.String(required=True, description='Search keyword'),
    'max_articles': fields.Integer(default=25, description='Maximum articles to analyze'),
    'sources': fields.List(fields.String, default=['yahoo', 'google'], description='News sources to use')
})

comparison_request = api.model('ComparisonRequest', {
    'tickers': fields.List(fields.String, required=True, description='List of ticker symbols to compare'),
    'keyword': fields.String(required=True, description='Search keyword for comparison')
})

# API Routes
@sentiment_ns.route('/analyze')
class SentimentAnalysis(Resource):
    @api.doc('analyze_sentiment')
    @api.expect(sentiment_request)
    def post(self):
        """Perform advanced sentiment analysis"""
        try:
            data = request.json
            if not data:
                return {'error': 'No JSON data provided'}, 400
            
            ticker = data.get('ticker', '').upper().strip()
            keyword = data.get('keyword', '').strip()
            
            if not ticker:
                return {'error': 'Ticker symbol is required'}, 400
            if not keyword:
                return {'error': 'Keyword is required'}, 400
            
            logger.info(f"Starting analysis for {ticker} with keyword '{keyword}'")
            
            result = sentiment_analyzer.analyze_sentiment(
                ticker=ticker,
                keyword=keyword,
                max_articles=data.get('max_articles', 25),
                sources=data.get('sources', ['yahoo', 'google'])
            )
            
            logger.info(f"Analysis completed for {ticker}")
            return result, 200
        except Exception as e:
            logger.error(f"Analysis error for {data.get('ticker', 'unknown')}: {str(e)}")
            return {
                'error': 'Analysis failed',
                'details': str(e),
                'ticker': data.get('ticker', 'unknown')
            }, 500

@sentiment_ns.route('/history/<string:ticker>')
class SentimentHistory(Resource):
    @api.doc('get_sentiment_history')
    def get(self, ticker):
        """Get sentiment history for a ticker"""
        try:
            days = request.args.get('days', 30, type=int)
            history = db_manager.get_sentiment_history(ticker, days)
            return {'ticker': ticker, 'history': history}, 200
        except Exception as e:
            return {'error': str(e)}, 500

@sentiment_ns.route('/trending')
class TrendingTickers(Resource):
    @api.doc('get_trending_tickers')
    def get(self):
        """Get trending tickers based on analysis frequency"""
        try:
            days = request.args.get('days', 7, type=int)
            trending = db_manager.get_trending_tickers(days)
            return {'trending_tickers': trending}, 200
        except Exception as e:
            return {'error': str(e)}, 500

@sentiment_ns.route('/compare')
class SentimentComparison(Resource):
    @api.doc('compare_sentiment')
    @api.expect(comparison_request)
    def post(self):
        """Compare sentiment across multiple tickers"""
        try:
            data = request.json
            tickers = data['tickers']
            keyword = data['keyword']
            
            results = {}
            for ticker in tickers:
                try:
                    analysis = sentiment_analyzer.analyze_sentiment(ticker, keyword, max_articles=10)
                    results[ticker] = {
                        'sentiment': analysis['overall_sentiment'],
                        'score': analysis['sentiment_score'],
                        'confidence': analysis['confidence_score'],
                        'articles_count': analysis['articles_analyzed'],
                        'stock_data': analysis.get('stock_data')
                    }
                except Exception as e:
                    logger.error(f"Error analyzing {ticker}: {e}")
                    results[ticker] = {
                        'sentiment': 'ERROR',
                        'score': 0,
                        'confidence': 0,
                        'articles_count': 0,
                        'error': str(e)
                    }
            
            return {'comparison_results': results}, 200
        except Exception as e:
            return {'error': str(e)}, 500

@market_ns.route('/stock/<string:ticker>')
class StockData(Resource):
    @api.doc('get_stock_data')
    def get(self, ticker):
        """Get comprehensive stock market data"""
        try:
            market_provider = MarketDataProvider()
            stock_data = market_provider.get_stock_data(ticker)
            if stock_data:
                return stock_data, 200
            else:
                return {'error': 'Stock data not found'}, 404
        except Exception as e:
            return {'error': str(e)}, 500

@app.route('/health')
def health_check():
    """Enhanced health check endpoint"""
    try:
        # Test database connection
        with sqlite3.connect(config.DATABASE_PATH) as conn:
            conn.execute('SELECT 1').fetchone()
        
        return {
            'status': 'healthy',
            'timestamp': datetime.now().isoformat(),
            'version': '2.0',
            'features': {
                'sentiment_analysis': True,
                'historical_data': True,
                'market_data': True,
                'comparison': True,
                'trending': True,
                'database': True,
                'gemini_ai': True
            }
        }, 200
    except Exception as e:
        return {
            'status': 'unhealthy',
            'error': str(e),
            'timestamp': datetime.now().isoformat()
        }, 500

if __name__ == '__main__':
    logger.info("Starting Advanced Market Sentiment Analysis API...")
    logger.info("Features: Enhanced AI analysis, Historical tracking, Market data, Comparison tools")
    app.run(debug=True, host='0.0.0.0', port=5000)
