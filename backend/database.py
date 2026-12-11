"""
KadaiMate - Database Module
Provides robust, thread-safe connection pooling to MySQL using mysql-connector-python.
Safely manages queries, transactions, and idempotent schema initialization.
"""

import os
from contextlib import contextmanager
from pathlib import Path
from typing import Generator, Optional, Any, Dict, List
import certifi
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
_default_pool_size = "1" if os.getenv("VERCEL") else "5"
POOL_SIZE: int = int(os.getenv("DB_POOL_SIZE", _default_pool_size))
DB_CONNECT_TIMEOUT: int = int(os.getenv("DB_CONNECT_TIMEOUT", "10"))
DB_SSL_CA: str = os.getenv("DB_SSL_CA", "").strip()
DB_SSL_VERIFY: str = os.getenv("DB_SSL_VERIFY", "").strip().lower()
DB_SSL_DISABLED: str = os.getenv("DB_SSL_DISABLED", "").strip().lower()

_pool: Optional[pooling.MySQLConnectionPool] = None


def _is_tidb_cloud(host: str, port: int) -> bool:
    """
    Detects TiDB Cloud endpoints by hostname suffix or remote port 4000.
    """
    normalized = (host or "").strip().rstrip(".").lower()
    if normalized == "tidbcloud.com" or normalized.endswith(".tidbcloud.com"):
        return True
    if port == 4000 and normalized not in ("localhost", "127.0.0.1", "::1", ""):
        return True
    return False


def _build_db_config(include_database: bool = True) -> Dict[str, Any]:
    """
    Builds MySQL connection configuration with strict TLS/SSL for TiDB Cloud
    and optional TLS/SSL for other cloud databases while preserving local non-SSL defaults.
    """
    cfg: Dict[str, Any] = {
        "host": DB_HOST,
        "port": DB_PORT,
        "user": DB_USER,
        "password": DB_PASSWORD,
        "charset": "utf8mb4",
        "collation": "utf8mb4_unicode_ci",
        "connection_timeout": DB_CONNECT_TIMEOUT,
    }
    if include_database:
        cfg["database"] = DB_NAME

    if _is_tidb_cloud(DB_HOST, DB_PORT):
        # TiDB Cloud requires TLS; never allow disabling TLS and always verify cert + identity.
        cfg["ssl_ca"] = DB_SSL_CA or certifi.where()
        cfg["ssl_verify_cert"] = True
        cfg["ssl_verify_identity"] = True
        return cfg

    if DB_SSL_DISABLED in ("true", "1", "yes"):
        cfg["ssl_disabled"] = True
        return cfg

    if DB_SSL_CA:
        cfg["ssl_ca"] = DB_SSL_CA
        if DB_SSL_VERIFY in ("true", "1", "yes"):
            cfg["ssl_verify_cert"] = True
            cfg["ssl_verify_identity"] = True
        elif DB_SSL_VERIFY in ("false", "0", "no"):
            cfg["ssl_verify_cert"] = False
    elif DB_SSL_VERIFY in ("true", "1", "yes"):
        cfg["ssl_ca"] = certifi.where()
        cfg["ssl_verify_cert"] = True
        cfg["ssl_verify_identity"] = True

    return cfg


def get_pool() -> pooling.MySQLConnectionPool:
    """
    Initializes or returns the existing MySQL connection pool.
    """
    global _pool
    if _pool is None:
        dbconfig = _build_db_config(include_database=True)
        dbconfig["autocommit"] = False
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
        if not connection.is_connected():
            connection.reconnect(attempts=3, delay=1)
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
        # Connect directly using shared config (includes optional SSL/TLS)
        conn = mysql.connector.connect(**_build_db_config(include_database=True))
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
        conn = mysql.connector.connect(**_build_db_config(include_database=False))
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


def ensure_schema_migrations() -> Dict[str, Any]:
    """
    Verifies and applies required schema migrations safely and idempotently:
    1. Ensures 'email' column exists in 'users' table.
    2. Ensures 'idx_users_email' index exists on 'users' table.
    3. Ensures 'password_resets' table exists.
    Preserves all existing user records and demo login data.
    """
    migrations_applied = []
    try:
        with get_db_cursor(dictionary=True) as cursor:
            # 1. Check if email column exists in users
            cursor.execute(
                """
                SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS
                WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'users' AND COLUMN_NAME = 'email';
                """,
                (DB_NAME,)
            )
            col = cursor.fetchone()
            if not col:
                cursor.execute("ALTER TABLE users ADD COLUMN email VARCHAR(191) UNIQUE NULL AFTER phone;")
                migrations_applied.append("Added email column to users table")

            # 2. Check if idx_users_email index exists
            cursor.execute(
                """
                SELECT COUNT(*) as cnt FROM INFORMATION_SCHEMA.STATISTICS
                WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'users' AND INDEX_NAME = 'idx_users_email';
                """,
                (DB_NAME,)
            )
            idx = cursor.fetchone()
            if not idx or idx["cnt"] == 0:
                cursor.execute("CREATE INDEX idx_users_email ON users (email);")
                migrations_applied.append("Created idx_users_email index on users table")

            # 3. Check if password_resets table exists
            cursor.execute(
                """
                SELECT COUNT(*) as cnt FROM INFORMATION_SCHEMA.TABLES
                WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'password_resets';
                """,
                (DB_NAME,)
            )
            tbl = cursor.fetchone()
            if not tbl or tbl["cnt"] == 0:
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS password_resets (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        user_id INT NOT NULL,
                        email VARCHAR(191) NOT NULL,
                        reset_token VARCHAR(128) NOT NULL UNIQUE,
                        expires_at DATETIME NOT NULL,
                        is_used BOOLEAN NOT NULL DEFAULT FALSE,
                        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        CONSTRAINT fk_password_reset_user FOREIGN KEY (user_id)
                            REFERENCES users (id) ON DELETE CASCADE,
                        INDEX idx_reset_token (reset_token),
                        INDEX idx_reset_email (email)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
                    """
                )
                migrations_applied.append("Created password_resets table")

            # 4. Check if user_sessions table exists (for persistent HttpOnly sessions & revocation)
            cursor.execute(
                """
                SELECT COUNT(*) as cnt FROM INFORMATION_SCHEMA.TABLES
                WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'user_sessions';
                """,
                (DB_NAME,)
            )
            sess_tbl = cursor.fetchone()
            if not sess_tbl or sess_tbl["cnt"] == 0:
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS user_sessions (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        jti VARCHAR(64) NOT NULL UNIQUE,
                        user_id INT NOT NULL,
                        expires_at DATETIME NOT NULL,
                        is_revoked BOOLEAN NOT NULL DEFAULT FALSE,
                        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        CONSTRAINT fk_user_sessions_user FOREIGN KEY (user_id)
                            REFERENCES users (id) ON DELETE CASCADE,
                        INDEX idx_sessions_jti (jti),
                        INDEX idx_sessions_user (user_id)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
                    """
                )
                migrations_applied.append("Created user_sessions table")

            # 5. Ensure user_id ownership columns, indexes, and FKs on all 7 business tables
            business_tables = [
                ("products", "fk_products_user", "idx_products_user"),
                ("customers", "fk_customers_user", "idx_customers_user"),
                ("sales", "fk_sales_user", "idx_sales_user"),
                ("sale_items", "fk_sale_items_user", "idx_sale_items_user"),
                ("expenses", "fk_expenses_user", "idx_expenses_user"),
                ("customer_transactions", "fk_transactions_user", "idx_transactions_user"),
                ("stock_movements", "fk_stock_user", "idx_stock_user"),
            ]
            for tbl_name, fk_name, idx_name in business_tables:
                cursor.execute(
                    """
                    SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS
                    WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s AND COLUMN_NAME = 'user_id';
                    """,
                    (DB_NAME, tbl_name)
                )
                if not cursor.fetchone():
                    cursor.execute(f"ALTER TABLE {tbl_name} ADD COLUMN user_id INT NULL AFTER id;")
                    migrations_applied.append(f"Added user_id column to {tbl_name}")

                cursor.execute(
                    """
                    SELECT COUNT(*) as cnt FROM INFORMATION_SCHEMA.STATISTICS
                    WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s AND INDEX_NAME = %s;
                    """,
                    (DB_NAME, tbl_name, idx_name)
                )
                idx_row = cursor.fetchone()
                if not idx_row or idx_row["cnt"] == 0:
                    cursor.execute(f"CREATE INDEX {idx_name} ON {tbl_name} (user_id);")
                    migrations_applied.append(f"Created {idx_name} on {tbl_name}")

                cursor.execute(
                    """
                    SELECT COUNT(*) as cnt FROM INFORMATION_SCHEMA.TABLE_CONSTRAINTS
                    WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s AND CONSTRAINT_NAME = %s AND CONSTRAINT_TYPE = 'FOREIGN KEY';
                    """,
                    (DB_NAME, tbl_name, fk_name)
                )
                fk_row = cursor.fetchone()
                if not fk_row or fk_row["cnt"] == 0:
                    cursor.execute(
                        f"ALTER TABLE {tbl_name} ADD CONSTRAINT {fk_name} FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE;"
                    )
                    migrations_applied.append(f"Added FK {fk_name} on {tbl_name}")

            # 6. Scope barcode and phone uniqueness per user instead of globally
            cursor.execute(
                """
                SELECT INDEX_NAME FROM INFORMATION_SCHEMA.STATISTICS
                WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'products' AND COLUMN_NAME = 'barcode' AND NON_UNIQUE = 0 AND INDEX_NAME != 'uq_products_user_barcode';
                """,
                (DB_NAME,)
            )
            for row in cursor.fetchall():
                cursor.execute(f"ALTER TABLE products DROP INDEX {row['INDEX_NAME']};")
                migrations_applied.append(f"Dropped global unique index {row['INDEX_NAME']} on products")

            cursor.execute(
                """
                SELECT COUNT(*) as cnt FROM INFORMATION_SCHEMA.STATISTICS
                WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'products' AND INDEX_NAME = 'uq_products_user_barcode';
                """,
                (DB_NAME,)
            )
            if cursor.fetchone()["cnt"] == 0:
                cursor.execute("ALTER TABLE products ADD UNIQUE KEY uq_products_user_barcode (user_id, barcode);")
                migrations_applied.append("Added uq_products_user_barcode on products")

            cursor.execute(
                """
                SELECT INDEX_NAME FROM INFORMATION_SCHEMA.STATISTICS
                WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'customers' AND COLUMN_NAME = 'phone' AND NON_UNIQUE = 0 AND INDEX_NAME != 'uq_customers_user_phone';
                """,
                (DB_NAME,)
            )
            for row in cursor.fetchall():
                cursor.execute(f"ALTER TABLE customers DROP INDEX {row['INDEX_NAME']};")
                migrations_applied.append(f"Dropped global unique index {row['INDEX_NAME']} on customers")

            cursor.execute(
                """
                SELECT COUNT(*) as cnt FROM INFORMATION_SCHEMA.STATISTICS
                WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'customers' AND INDEX_NAME = 'uq_customers_user_phone';
                """,
                (DB_NAME,)
            )
            if cursor.fetchone()["cnt"] == 0:
                cursor.execute("ALTER TABLE customers ADD UNIQUE KEY uq_customers_user_phone (user_id, phone);")
                migrations_applied.append("Added uq_customers_user_phone on customers")

        return {
            "success": True,
            "migrations_applied": migrations_applied,
            "message": f"Schema migrations verified. {len(migrations_applied)} migrations applied."
        }
    except mysql.connector.Error as err:
        return {
            "success": False,
            "message": f"MySQL Migration Error [{err.errno}]: {err.msg}",
            "error_code": err.errno,
        }
    except Exception as ex:
        return {
            "success": False,
            "message": f"Unexpected error during schema migrations: {str(ex)}",
        }


if __name__ == "__main__":
    import json
    print("Testing connection...")
    result = test_connection()
    print(json.dumps(result, indent=2))
