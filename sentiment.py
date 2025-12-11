import feedparser
import google.generativeai as genai
import os
import json
import re
from dotenv import load_dotenv
from datetime import datetime
import time

# Load environment variables from .env file
load_dotenv()

ticker = "GC=F"
keyword = "gold"      

# Configure Gemini 2.5
# You'll need to set your API key. Get it from: https://makersuite.google.com/app/apikey
api_key = os.getenv('GOOGLE_API_KEY')  # Set this environment variable
if not api_key:
    print("Please set your GOOGLE_API_KEY environment variable")
    print("Get your API key from: https://makersuite.google.com/app/apikey")
    exit(1)

genai.configure(api_key=api_key)
model = genai.GenerativeModel('gemini-2.0-flash-exp')

def analyze_sentiment_with_gemini(text):
    """
    Analyze sentiment using Gemini 2.5
    Returns a dictionary with label and score
    """
    prompt = f"""
    Analyze the sentiment of the following financial news text. 
    Return your response in JSON format with two fields:
    - "label": either "POSITIVE", "NEGATIVE", or "NEUTRAL" 
    - "score": a confidence score between 0 and 1 (where 1 is very confident)
    
    Text to analyze: "{text}"
    
    Response (JSON only):
    """
    
    try:
        response = model.generate_content(prompt)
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
        return {'label': 'NEUTRAL', 'score': 0.5}

# rss_url = f"https://news.google.com/rss/search?q={ticker}+{keyword}&hl=en-US&gl=US&ceid=US:en"
rss_url = f"https://finance.yahoo.com/rss/headline?s={ticker}"

feed = feedparser.parse(rss_url)

total_scores = 0
num_articles = 0
# Get current timestamp
timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
# if keyword.lower() in entry.title.lower() or keyword.lower() in entry.summary.lower():
for i, entry in enumerate(feed.entries):
    if keyword.lower() not in entry.summary.lower():
        continue

    print(f"Title {i+1}: {entry.title}")
    print(f"Link: {entry.link}")
    print(f"Published: {entry.published}")
    print(f"Summary: {entry.summary}")

    sentiment = analyze_sentiment_with_gemini(entry.title + " " + entry.summary)

    print(f"Sentiment: {sentiment['label']}, Score: {sentiment['score']}\n")
    print('-'*40)
    if sentiment['label'] == 'POSITIVE':
        total_scores += sentiment['score']
        num_articles += 1
    elif sentiment['label'] == 'NEGATIVE':
        total_scores -= sentiment['score']
        num_articles += 1


final_score = total_scores / max(num_articles, 1)

final_sentiment = 'POSITIVE' if final_score > 0 else 'NEGATIVE' if final_score < 0 else 'NEUTRAL'
print(f"Final Sentiment Score for {ticker} based on {num_articles} articles. Final score being: {final_score}")
print(f"Interpretation: {final_sentiment}")

# Prepare data for JSON
output_data = {
    "timestamp": entry.published,
    "overall_sentiment": final_sentiment,
    # "sentiment_distribution": sentiment_counts,
    "analyzed_items": num_articles
}

# Save to JSON file
filename = f"market_sentiment_{datetime.now().strftime('%Y%m%d')}.json"
with open(filename, 'w', encoding='utf-8') as f:
    json.dump(output_data, f, indent=4, ensure_ascii=False)

print(f"Analysis complete. Overall market sentiment: {final_sentiment}")
print(f"Results saved to {filename}")