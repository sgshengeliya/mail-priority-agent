from app.db import init_db
from app.config import DATABASE_PATH

if __name__ == "__main__":
    init_db()
    print(f"OK: database initialized at {DATABASE_PATH}")
