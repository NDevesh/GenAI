# Market Sentiment Analysis API

A REST API for analyzing market sentiment using Google Gemini 2.5 AI, built with Flask-RESTX and OpenAPI documentation.

## Features

- 🤖 **AI-Powered Analysis**: Uses Google Gemini 2.5 for advanced sentiment analysis
- 📊 **Market Sentiment**: Analyzes news articles for specific stock tickers
- 🔍 **Single Text Analysis**: Analyze sentiment of any text
- 📚 **OpenAPI Documentation**: Automatic Swagger UI documentation
- 🌐 **RESTful API**: Standard HTTP methods and JSON responses
- 🔄 **CORS Enabled**: Can be used from web applications

## Quick Start

### 1. Start the API Server

```bash
python sentiment_api.py
```

The API will be available at: `http://localhost:5000`

### 2. View API Documentation

Open your browser and go to: `http://localhost:5000/docs/`

This will show you the interactive Swagger UI with all available endpoints.

### 3. Test the API

Run the test client:

```bash
python test_api_client.py
```

## API Endpoints

### Base URL: `http://localhost:5000`

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | API information and available endpoints |
| `/docs/` | GET | Interactive Swagger UI documentation |
| `/api/v1/sentiment/health` | GET | Health check and API status |
| `/api/v1/sentiment/analyze` | POST | Analyze market sentiment for ticker + keyword |
| `/api/v1/sentiment/analyze-text` | POST | Analyze sentiment of single text |

## Usage Examples

### 1. Health Check

```bash
curl http://localhost:5000/api/v1/sentiment/health
```

### 2. Market Sentiment Analysis

```bash
curl -X POST http://localhost:5000/api/v1/sentiment/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "ticker": "GC=F",
    "keyword": "gold",
    "max_articles": 5
  }'
```

### 3. Single Text Analysis

```bash
curl -X POST http://localhost:5000/api/v1/sentiment/analyze-text \
  -H "Content-Type: application/json" \
  -d '{
    "text": "Gold prices are rising due to strong market demand"
  }'
```

## Request/Response Examples

### Market Sentiment Analysis

**Request:**
```json
{
  "ticker": "GC=F",
  "keyword": "gold",
  "max_articles": 3
}
```

**Response:**
```json
{
  "ticker": "GC=F",
  "keyword": "gold",
  "timestamp": "2025-11-05T10:30:00.123456",
  "total_articles_found": 20,
  "articles_analyzed": 3,
  "overall_sentiment": "POSITIVE",
  "sentiment_score": 0.75,
  "articles": [
    {
      "title": "Gold Prices Surge on Economic Uncertainty",
      "link": "https://example.com/news/1",
      "published": "Tue, 05 Nov 2025 09:00:00 +0000",
      "summary": "Gold futures climbed to new heights...",
      "sentiment_label": "POSITIVE",
      "sentiment_score": 0.85
    }
  ]
}
```

### Single Text Analysis

**Request:**
```json
{
  "text": "Gold market shows strong performance today"
}
```

**Response:**
```json
{
  "text": "Gold market shows strong performance today",
  "sentiment_label": "POSITIVE",
  "sentiment_score": 0.8,
  "timestamp": "2025-11-05T10:30:00.123456"
}
```

## Configuration

### Environment Variables

Create a `.env` file or set environment variables:

```bash
GOOGLE_API_KEY=your_gemini_api_key_here
```

### Getting a Gemini API Key

1. Go to [Google AI Studio](https://makersuite.google.com/app/apikey)
2. Sign in with your Google account
3. Create a new API key
4. Set it as an environment variable or run `python setup_api_key.py`

## Common Stock Tickers

| Symbol | Description |
|--------|-------------|
| `GC=F` | Gold Futures |
| `SI=F` | Silver Futures |
| `CL=F` | Crude Oil Futures |
| `AAPL` | Apple Inc. |
| `TSLA` | Tesla Inc. |
| `BTC-USD` | Bitcoin |

## Rate Limits

- **Free Tier**: 10 requests per minute per project
- **Paid Plans**: Higher limits available

The API includes automatic delays between requests to avoid rate limiting.

## Error Handling

The API returns standard HTTP status codes:

- `200`: Success
- `400`: Bad Request (missing required fields)
- `404`: Not Found (no articles found)
- `500`: Internal Server Error

Error responses include details:

```json
{
  "error": "Error message description",
  "code": 400
}
```

## Dependencies

- Flask
- Flask-RESTX
- Flask-CORS
- google-generativeai
- feedparser
- python-dotenv
- requests (for testing)

## Development

### Running in Development Mode

The API runs in debug mode by default with auto-reload on file changes.

### Testing

Use the included test client or the interactive Swagger UI for testing endpoints.

### Production Deployment

For production, consider using:
- Gunicorn or uWSGI as WSGI server
- Nginx as reverse proxy
- Environment-specific configuration
- Proper logging and monitoring

## License

MIT License
