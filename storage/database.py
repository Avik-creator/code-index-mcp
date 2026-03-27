import sqlite3
from queue import Queue
from contextlib import contextmanager
from config import get_config

class DatabaseConnection:
    _pool = Queue()
    MAX_POOL_SIZE = 5

    def __init__(self):
        self.config = get_config()
        # Initialize connection pool
        for _ in range(self.MAX_POOL_SIZE):
            self._pool_connect()

    def _pool_connect(self):
        try:
            conn = sqlite3.connect(
                str(self.config.db_path),
                check_same_thread=False
            )
            self._pool.put(conn)
        except sqlite3.Error as e:
            # Log connection error and retry
            print(f"Database connection error: {e}")
            raise

    @contextmanager
def get_connection(self):
        try:
            conn = self._pool.get(timeout=5)
            yield conn
        except (sqlite3.Error, Queue.Empty) as e:
            print(f"Connection error: {e}")
            self._pool_connect()
            conn = self._pool.get()
            yield conn
        finally:
            self._pool.put(conn)

    def execute(self, query, params=()):


        with self.get_connection() as conn:
            try:
                cursor = conn.cursor()
                cursor.execute(query, params)
                conn.commit()
                return cursor
            except sqlite3.Error as e:
                conn.rollback()
                print(f"Query error: {e}")
                raise

# Global instance
database = DatabaseConnection()
