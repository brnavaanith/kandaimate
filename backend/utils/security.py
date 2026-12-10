"""
KadaiMate - Security and Authentication Utility
Provides robust password hashing (PBKDF2-HMAC-SHA256, 600,000 iterations),
tamper-proof signed HMAC-SHA256 tokens, and FastAPI dependency injection.
"""

import os
import hmac
import hashlib
import base64
import json
import time
import secrets
import datetime
from typing import Optional, Dict, Any
from fastapi import HTTPException, status, Depends, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from dotenv import load_dotenv
from pathlib import Path
from backend.database import get_db_cursor

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env")

_DEV_JWT_FALLBACK = "kadaimate_super_secure_secret_key_kirana_saas_2026"
_is_production = bool(os.getenv("VERCEL")) or os.getenv("ENVIRONMENT", "development").strip().lower() in ("production", "prod")
_configured_secret = os.getenv("JWT_SECRET", "").strip()
if _is_production and (not _configured_secret or _configured_secret == _DEV_JWT_FALLBACK):
    raise RuntimeError("JWT_SECRET must be set to a strong, non-default secret in production.")

SECRET_KEY = _configured_secret or _DEV_JWT_FALLBACK
TOKEN_EXPIRY_SECONDS = 7 * 24 * 3600  # 7 days

security_bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    """
    Hashes a password using PBKDF2-HMAC-SHA256 with a cryptographically secure random salt.
    Format: iterations$salt$hash_hex
    """
    salt = os.urandom(16).hex()
    iterations = 600000
    derived = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        iterations
    )
    return f"{iterations}${salt}${derived.hex()}"


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verifies a plain password against the stored PBKDF2-HMAC-SHA256 hash.
    Uses constant-time comparison to prevent timing attacks.
    """
    try:
        parts = hashed_password.split("$")
        if len(parts) != 3:
            return False
        iterations = int(parts[0])
        salt = parts[1]
        stored_hash = parts[2]
        
        test_hash = hashlib.pbkdf2_hmac(
            "sha256",
            plain_password.encode("utf-8"),
            salt.encode("utf-8"),
            iterations
        ).hex()
        
        return hmac.compare_digest(stored_hash, test_hash)
    except Exception:
        return False


def create_access_token(data: Dict[str, Any], expires_in: int = TOKEN_EXPIRY_SECONDS) -> str:
    """
    Generates a secure HMAC-SHA256 signed bearer token.
    Token format: base64(payload).signature
    """
    payload = data.copy()
    if "jti" not in payload:
        payload["jti"] = secrets.token_hex(16)
    payload["exp"] = int(time.time()) + expires_in
    payload_json = json.dumps(payload, separators=(',', ':'), sort_keys=True).encode("utf-8")
    payload_b64 = base64.urlsafe_b64encode(payload_json).decode("utf-8").rstrip("=")
    
    signature = hmac.new(
        SECRET_KEY.encode("utf-8"),
        payload_b64.encode("utf-8"),
        hashlib.sha256
    ).hexdigest()
    
    return f"{payload_b64}.{signature}"


def create_persistent_session(user_id: int, username: str, expires_in: int = TOKEN_EXPIRY_SECONDS) -> str:
    """
    Creates a signed session token with a unique JTI and persists it in user_sessions
    so sessions can be validated and revoked on logout.
    """
    jti = secrets.token_hex(16)
    token = create_access_token({"user_id": user_id, "username": username, "jti": jti}, expires_in=expires_in)
    expires_at = datetime.datetime.now() + datetime.timedelta(seconds=expires_in)
    with get_db_cursor() as cursor:
        cursor.execute(
            "INSERT INTO user_sessions (jti, user_id, expires_at, is_revoked) VALUES (%s, %s, %s, FALSE);",
            (jti, user_id, expires_at),
        )
    return token


def revoke_session(token: str) -> None:
    """Marks a session token as revoked in user_sessions."""
    if not token:
        return
    try:
        parts = token.split(".")
        if len(parts) != 2:
            return
        payload_b64, signature = parts[0], parts[1]
        expected_sig = hmac.new(
            SECRET_KEY.encode("utf-8"),
            payload_b64.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(signature, expected_sig):
            return
        padding = 4 - (len(payload_b64) % 4)
        if padding < 4:
            payload_b64 += "=" * padding
        payload = json.loads(base64.urlsafe_b64decode(payload_b64.encode("utf-8")).decode("utf-8"))
        jti = payload.get("jti")
        if jti:
            with get_db_cursor() as cursor:
                cursor.execute("UPDATE user_sessions SET is_revoked = TRUE WHERE jti = %s;", (jti,))
    except Exception:
        pass


def decode_access_token(token: str) -> Dict[str, Any]:
    """
    Decodes and validates the signature and expiration time of an access token.
    Raises HTTPException on signature mismatch or token expiration.
    """
    try:
        parts = token.split(".")
        if len(parts) != 2:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token structure"
            )
        
        payload_b64, signature = parts[0], parts[1]
        
        expected_sig = hmac.new(
            SECRET_KEY.encode("utf-8"),
            payload_b64.encode("utf-8"),
            hashlib.sha256
        ).hexdigest()
        
        if not hmac.compare_digest(signature, expected_sig):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token signature"
            )
        
        # Add padding back if necessary
        padding = 4 - (len(payload_b64) % 4)
        if padding < 4:
            payload_b64 += "=" * padding
            
        payload_json = base64.urlsafe_b64decode(payload_b64.encode("utf-8"))
        payload = json.loads(payload_json.decode("utf-8"))
        
        if payload.get("exp", 0) < time.time():
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token has expired"
            )
            
        return payload
    except HTTPException:
        raise
    except Exception as ex:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Authentication error: {str(ex)}"
        )


SESSION_COOKIE_NAME = "km_session"


def _validate_token_and_session(token: str) -> Dict[str, Any]:
    """Decodes token and verifies persistent session is active (not revoked/expired) in DB."""
    payload = decode_access_token(token)
    jti = payload.get("jti")
    if jti:
        with get_db_cursor(dictionary=True) as cursor:
            cursor.execute(
                "SELECT is_revoked, expires_at FROM user_sessions WHERE jti = %s LIMIT 1;",
                (jti,),
            )
            sess = cursor.fetchone()
            if not sess or sess["is_revoked"] or sess["expires_at"] < datetime.datetime.now():
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Session has expired or been revoked. Please sign in again.",
                )
    return payload


def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_bearer)
) -> Dict[str, Any]:
    """
    FastAPI dependency that extracts and validates the token from either
    the Authorization Bearer header or the persistent HttpOnly session cookie.
    """
    token = credentials.credentials if credentials else request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization token required"
        )
    return _validate_token_and_session(token)


def get_optional_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_bearer)
) -> Optional[Dict[str, Any]]:
    """
    Optional dependency: returns user payload if valid token/cookie is supplied, otherwise None.
    """
    token = credentials.credentials if credentials else request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        return None
    try:
        return _validate_token_and_session(token)
    except Exception:
        return None
