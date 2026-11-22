"""
KadaiMate - Database Module
Provides robust, thread-safe connection pooling to MySQL using mysql-connector-python.
Safely manages queries, transactions, and idempotent schema initialization.
"""

import os
from contextlib import contextmanager
from pathlib import Path
from typing import Generator, Optional, Any, Dict, List
import mysql.connector
from mysql.connector import pooling
from dotenv import load_dotenv

# Load environment configuration from .env file (if present)
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# Database connection settings with sensible defaults
DB_HOST: str = os.getenv("DB_HOST", "localhost")
DB_PORT: int = int(os.getenv("DB_PORT", "3306"))
DB_USER: str = os.getenv("DB_USER", "root")
DB_PASSWORD: str = os.getenv("DB_PASSWORD", "")
DB_NAME: str = os.getenv("DB_NAME", "kadaimate_db")
POOL_NAME: str = "kadaimate_pool"
POOL_SIZE: int = int(os.getenv("DB_POOL_SIZE", "5"))

_pool: Optional[pooling.MySQLConnectionPool] = None


def get_pool() -> pooling.MySQLConnectionPool:
    """
    Initializes or returns the existing MySQL connection pool.
    """
    global _pool
    if _pool is None:
        dbconfig = {
            "host": DB_HOST,
            "port": DB_PORT,
            "user": DB_USER,
            "password": DB_PASSWORD,
            "database": DB_NAME,
            "charset": "utf8mb4",
            "collation": "utf8mb4_unicode_ci",
            "autocommit": False,
        }
        _pool = pooling.MySQLConnectionPool(
            pool_name=POOL_NAME,
            pool_size=POOL_SIZE,
            pool_reset_session=True,
            **dbconfig
        )
    return _pool


@contextmanager
def get_db_connection() -> Generator[mysql.connector.connection.MySQLConnection, None, None]:
    """
    Context manager that checks out a connection from the pool and
    guarantees it is returned cleanly to the pool after execution.
    Rolls back automatically on unhandled exception.
    """
    connection = None
    try:
        pool = get_pool()
        connection = pool.get_connection()
        yield connection
    except Exception:
        if connection and connection.is_connected():
            connection.rollback()
        raise
    finally:
        if connection and connection.is_connected():
            connection.close()  # Returns connection back to pool


@contextmanager
def get_db_cursor(dictionary: bool = True) -> Generator[mysql.connector.cursor.MySQLCursor, None, None]:
    """
    Convenience context manager yielding a database cursor and committing upon exit.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor(dictionary=dictionary)
        try:
            yield cursor
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()


def test_connection() -> Dict[str, Any]:
    """
    Tests connectivity to the MySQL database without throwing unhandled exceptions.
    Returns status dictionary detailing connection state, database name, and table list.
    """
    try:
        # First attempt connecting directly or via pool
        conn = mysql.connector.connect(
            host=DB_HOST,
            port=DB_PORT,
            user=DB_USER,
            password=DB_PASSWORD,
            database=DB_NAME,
            charset="utf8mb4",
            collation="utf8mb4_unicode_ci",
            connection_timeout=5,
        )
        if conn.is_connected():
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT VERSION() as version, DATABASE() as current_db;")
            info = cursor.fetchone() or {}
            
            cursor.execute("SHOW TABLES;")
            tables = [list(row.values())[0] for row in cursor.fetchall()]
            
            cursor.close()
            conn.close()
            return {
                "success": True,
                "message": "Connected successfully to MySQL.",
                "database": info.get("current_db"),
                "version": info.get("version"),
                "tables": tables,
            }
    except mysql.connector.Error as err:
        return {
            "success": False,
            "message": f"MySQL Connection Error [{err.errno}]: {err.msg}",
            "error_code": err.errno,
            "host": DB_HOST,
            "port": DB_PORT,
            "database": DB_NAME,
        }
    except Exception as ex:
        return {
            "success": False,
            "message": f"Unexpected error connecting to database: {str(ex)}",
            "host": DB_HOST,
            "port": DB_PORT,
            "database": DB_NAME,
        }


def init_db(schema_path: Optional[Path] = None) -> Dict[str, Any]:
    """
    Executes schema.sql statements safely against kadaimate_db.
    Uses CREATE TABLE IF NOT EXISTS, preserving all existing data and tables.
    """
    if schema_path is None:
        schema_path = BASE_DIR / "backend" / "schema.sql"

    if not schema_path.exists():
        return {"success": False, "message": f"Schema file not found at {schema_path}"}

    try:
        # Connect to MySQL server (without specifying DB first to allow DB creation if needed)
        conn = mysql.connector.connect(
            host=DB_HOST,
            port=DB_PORT,
            user=DB_USER,
            password=DB_PASSWORD,
            charset="utf8mb4",
            collation="utf8mb4_unicode_ci",
            connection_timeout=5,
        )
        cursor = conn.cursor()
        
        with open(schema_path, "r", encoding="utf-8") as f:
            sql_script = f.read()

        # Split statements by semicolon while ignoring comments and empty lines
        statements = []
        delimiter = ";"
        current_stmt = []

        for line in sql_script.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("--") or stripped.startswith("/*"):
                continue
            current_stmt.append(line)
            if stripped.endswith(delimiter):
                statement_str = "\n".join(current_stmt).strip()
                if statement_str:
                    statements.append(statement_str)
                current_stmt = []

        executed_count = 0
        for stmt in statements:
            if stmt:
                cursor.execute(stmt)
                executed_count += 1

        conn.commit()
        cursor.close()
        conn.close()

        return {
            "success": True,
            "message": f"Successfully executed {executed_count} schema statements safely.",
        }
    except mysql.connector.Error as err:
        return {
            "success": False,
            "message": f"MySQL Error [{err.errno}]: {err.msg}",
            "error_code": err.errno,
        }
    except Exception as ex:
        return {
            "success": False,
            "message": f"Unexpected error during schema initialization: {str(ex)}",
        }


if __name__ == "__main__":
    import json
    print("Testing connection...")
    result = test_connection()
    print(json.dumps(result, indent=2))
