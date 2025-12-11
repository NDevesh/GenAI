#!/usr/bin/env python3
"""
SQLite Database Inspector for sentiment_history.db
"""

import sqlite3
import json
from datetime import datetime

def inspect_database():
    """Inspect the sentiment history database"""
    
    # Connect to database
    conn = sqlite3.connect('sentiment_history.db')
    cursor = conn.cursor()
    
    print("=" * 60)
    print("📊 SENTIMENT HISTORY DATABASE INSPECTION")
    print("=" * 60)
    
    # Get all tables
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
    tables = cursor.fetchall()
    
    print(f"\n📁 TABLES FOUND: {len(tables)}")
    for table in tables:
        print(f"   - {table[0]}")
    
    print("\n" + "=" * 60)
    
    # Inspect each table
    for table in tables:
        table_name = table[0]
        print(f"\n📋 TABLE: {table_name}")
        print("-" * 40)
        
        # Get table schema
        cursor.execute(f"PRAGMA table_info({table_name});")
        columns = cursor.fetchall()
        
        print("📝 COLUMNS:")
        for col in columns:
            col_id, name, data_type, not_null, default, primary_key = col
            nullable = "NOT NULL" if not_null else "NULL"
            pk = "(PRIMARY KEY)" if primary_key else ""
            default_val = f"DEFAULT {default}" if default else ""
            print(f"   {col_id}: {name} - {data_type} {nullable} {default_val} {pk}")
        
        # Get row count
        cursor.execute(f"SELECT COUNT(*) FROM {table_name};")
        count = cursor.fetchone()[0]
        print(f"\n📊 TOTAL ROWS: {count}")
        
        if count > 0:
            # Show sample data
            print(f"\n🔍 SAMPLE DATA (First 5 rows):")
            cursor.execute(f"SELECT * FROM {table_name} LIMIT 5;")
            rows = cursor.fetchall()
            
            for i, row in enumerate(rows, 1):
                print(f"\nRow {i}:")
                for j, (col_info, value) in enumerate(zip(columns, row)):
                    col_name = col_info[1]
                    # Format JSON data if it's the analysis_data column
                    if col_name == 'analysis_data' and value:
                        try:
                            formatted_value = json.loads(value)
                            formatted_value = json.dumps(formatted_value, indent=2)[:200] + "..." if len(str(formatted_value)) > 200 else json.dumps(formatted_value, indent=2)
                        except:
                            formatted_value = str(value)[:100] + "..." if len(str(value)) > 100 else value
                    else:
                        formatted_value = str(value)[:100] + "..." if len(str(value)) > 100 else value
                    print(f"   {col_name}: {formatted_value}")
        
        print("\n" + "-" * 40)
    
    # Show recent activity summary
    print(f"\n📈 RECENT ACTIVITY SUMMARY")
    print("-" * 40)
    
    try:
        # Recent analyses
        cursor.execute("""
            SELECT ticker, COUNT(*) as count, 
                   AVG(sentiment_score) as avg_score,
                   MAX(timestamp) as latest
            FROM sentiment_analyses 
            GROUP BY ticker 
            ORDER BY latest DESC 
            LIMIT 10;
        """)
        analyses_summary = cursor.fetchall()
        
        if analyses_summary:
            print("\n🎯 ANALYSES BY TICKER:")
            print("Ticker | Count | Avg Score | Latest Analysis")
            print("-" * 45)
            for ticker, count, avg_score, latest in analyses_summary:
                score_formatted = f"{avg_score:.3f}" if avg_score else "N/A"
                latest_formatted = latest[:19] if latest else "N/A"  # Remove microseconds
                print(f"{ticker:<7} | {count:<5} | {score_formatted:<9} | {latest_formatted}")
        
        # Trend summary
        cursor.execute("""
            SELECT ticker, COUNT(*) as days_tracked, 
                   AVG(avg_sentiment_score) as overall_avg,
                   SUM(total_analyses) as total_analyses
            FROM sentiment_trends 
            GROUP BY ticker 
            ORDER BY total_analyses DESC;
        """)
        trends_summary = cursor.fetchall()
        
        if trends_summary:
            print(f"\n📊 TRENDS SUMMARY:")
            print("Ticker | Days | Overall Avg | Total Analyses")
            print("-" * 45)
            for ticker, days, avg_score, total in trends_summary:
                score_formatted = f"{avg_score:.3f}" if avg_score else "N/A"
                print(f"{ticker:<7} | {days:<4} | {score_formatted:<11} | {total}")
        
    except Exception as e:
        print(f"Error getting summary: {e}")
    
    print("\n" + "=" * 60)
    print("✅ DATABASE INSPECTION COMPLETE")
    print("=" * 60)
    
    conn.close()

if __name__ == "__main__":
    inspect_database()
