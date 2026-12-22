import sqlite3

conn = sqlite3.connect('auction.db')
with open('scripts/migrations/003_production_features.sql', 'r', encoding='utf-8') as f:
    conn.executescript(f.read())
conn.commit()
conn.close()
print('✅ Migration 003 applied successfully')

# Verify tables created
conn = sqlite3.connect('auction.db')
tables = conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall()
print('\nAll tables:', ', '.join([t[0] for t in tables]))
conn.close()
