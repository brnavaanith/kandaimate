"""
KadaiMate - Authentication & Account Recovery Routes
User registration, login (via email, username, or phone), password recovery,
profile retrieval, and language preference updates with strict validation and credential safety.
"""

import re
import secrets
import datetime
import logging
from typing import Dict, Any, Optional
import mysql.connector
from fastapi import APIRouter, HTTPException, status, Depends, Request, Response
from backend.database import get_db_cursor
from backend.utils.security import (
    hash_password,
    verify_password,
    create_access_token,
    create_persistent_session,
    revoke_session,
    get_current_user,
    SESSION_COOKIE_NAME,
    TOKEN_EXPIRY_SECONDS,
)
from backend.utils.validators import (
    UserRegisterRequest,
    UserLoginRequest,
    UserUpdateRequest,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserResponse,
    MessageResponse
)
from backend.services.email_service import (
    send_welcome_email,
    send_password_reset_email,
    is_smtp_configured,
    FRONTEND_URL,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

logger = logging.getLogger("kadaimate.auth")

EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$")


def _is_https_request(request: Request) -> bool:
    return (
        request.url.scheme == "https"
        or request.headers.get("x-forwarded-proto", "").lower() == "https"
    )


def _set_session_cookie(response: Response, request: Request, token: str) -> None:
    """Sets a persistent HttpOnly SameSite=Lax cookie (with Secure on HTTPS)."""
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=TOKEN_EXPIRY_SECONDS,
        expires=TOKEN_EXPIRY_SECONDS,
        httponly=True,
        secure=_is_https_request(request),
        samesite="lax",
        path="/",
    )


@router.post("/register", response_model=TokenResponse)
def register_user(data: UserRegisterRequest, request: Request, response: Response):
    """
    Registers a new shopkeeper account and returns an authentication token and user profile.
    Validates full name, email format, duplicate emails, password match, and triggers welcome email.
    Direct login: no OTP or email verification required.
    """
    owner_name = data.owner_name.strip()
    email = data.email.strip().lower() if data.email else None
    shop_name = data.shop_name.strip() if data.shop_name else "My Kirana Store"
    phone = data.phone.strip() if data.phone else None

    # Validate full name
    if len(owner_name) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Full name must be at least 2 characters."
        )

    # Validate email if provided
    if email and not EMAIL_REGEX.match(email):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please provide a valid email address (e.g., owner@example.com)."
        )

    # Validate password
    if len(data.password) < 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 6 characters."
        )

    # Validate confirm password if provided
    if data.confirm_password is not None and data.password != data.confirm_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password and Confirm Password do not match."
        )

    # Determine or generate username
    if data.username and len(data.username.strip()) >= 3:
        username = data.username.strip()
    elif email:
        # Generate base username from email prefix
        base_username = re.sub(r"[^a-zA-Z0-9_]", "", email.split("@")[0])[:30]
        if len(base_username) < 3:
            base_username = f"kirana_{secrets.token_hex(3)}"
        username = base_username
    else:
        username = f"kirana_{secrets.token_hex(4)}"

    try:
        with get_db_cursor(dictionary=True) as cursor:
            # Check duplicate email if provided
            if email:
                cursor.execute("SELECT id FROM users WHERE email = %s;", (email,))
                if cursor.fetchone():
                    logger.info(f"Registration rejected: duplicate email '{email}'")
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"An account with email '{email}' already exists. Please sign in or use another email."
                    )

            # Check duplicate username
            cursor.execute("SELECT id FROM users WHERE username = %s;", (username,))
            existing_user = cursor.fetchone()
            if existing_user:
                if data.username:
                    logger.info(f"Registration rejected: duplicate username '{username}'")
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Username '{username}' is already taken. Please choose another."
                    )
                else:
                    # Disambiguate generated username
                    username = f"{username}_{secrets.token_hex(2)}"

            # Check duplicate phone if provided
            if phone:
                cursor.execute("SELECT id FROM users WHERE phone = %s;", (phone,))
                if cursor.fetchone():
                    logger.info(f"Registration rejected: duplicate phone '{phone}'")
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Phone number '{phone}' is already registered."
                    )

            hashed = hash_password(data.password)
            query = """
            INSERT INTO users (username, shop_name, owner_name, phone, email, password_hash, preferred_language)
            VALUES (%s, %s, %s, %s, %s, %s, %s);
            """
            cursor.execute(
                query,
                (
                    username,
                    shop_name,
                    owner_name,
                    phone,
                    email,
                    hashed,
                    data.preferred_language,
                )
            )
            user_id = cursor.lastrowid
            cursor.execute(
                "SELECT id, username, shop_name, owner_name, phone, email, preferred_language, created_at FROM users WHERE id = %s;",
                (user_id,)
            )
            user = cursor.fetchone()
            if not user:
                logger.error(f"Failed to retrieve user immediately after creation. user_id={user_id}")
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Account creation succeeded but user record could not be retrieved."
                )

    except HTTPException:
        raise
    except mysql.connector.Error as err:
        if err.errno == 1062:
            err_msg = str(err).lower()
            logger.warning(f"Registration unique constraint violation: {err}")
            if "email" in err_msg:
                detail = f"An account with email '{email}' already exists. Please sign in or use another email."
            elif "username" in err_msg:
                detail = f"Username '{username}' is already taken. Please choose another."
            elif "phone" in err_msg:
                detail = f"Phone number '{phone}' is already registered."
            else:
                detail = "An account with these details already exists."
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)
        logger.error(f"Database error during registration for '{email}': [{err.errno}] {err.msg}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred during registration. Please try again."
        )
    except Exception as ex:
        logger.exception(f"Unexpected error during registration for '{email}': {ex}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred during account creation. Please try again."
        )

    # Automatically send onboarding welcome email in background
    # Email delivery failures must not prevent successful account creation
    if user and user.get("email"):
        try:
            send_welcome_email(
                to_email=user["email"],
                owner_name=user["owner_name"],
                shop_name=user["shop_name"],
                async_mode=True
            )
            logger.info(f"Dispatched welcome email trigger for user '{user['username']}' ({user['email']})")
        except Exception as email_err:
            logger.warning(f"Welcome email dispatch failed for '{user.get('email')}' (registration succeeded): {email_err}")

    token = create_persistent_session(user["id"], user["username"])
    _set_session_cookie(response, request, token)
    logger.info(f"User '{user['username']}' (ID: {user['id']}) successfully registered and persistent session issued.")
    return {"access_token": token, "token_type": "bearer", "user": user}


@router.post("/login", response_model=TokenResponse)
def login_user(data: UserLoginRequest, request: Request, response: Response):
    """
    Authenticates a shopkeeper using their registered Email, Username, OR Phone number.
    Returns a freshly signed JWT token and user profile.
    """
    login_id = data.username.strip()
    if not login_id or not data.password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username/email and password are required."
        )

    try:
        with get_db_cursor(dictionary=True) as cursor:
            cursor.execute(
                """
                SELECT id, username, shop_name, owner_name, phone, email, password_hash, preferred_language, is_active, created_at 
                FROM users 
                WHERE username = %s OR email = %s OR (phone IS NOT NULL AND phone = %s)
                LIMIT 1;
                """,
                (login_id, login_id.lower(), login_id)
            )
            user = cursor.fetchone()
            if not user or not verify_password(data.password, user["password_hash"]):
                logger.info(f"Failed login attempt for identifier: '{login_id}'")
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Incorrect username, email, or password."
                )

            if not user.get("is_active", True):
                logger.warning(f"Login rejected: account deactivated for user '{user['username']}'")
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Account is deactivated. Please contact support."
                )

    except HTTPException:
        raise
    except mysql.connector.Error as err:
        logger.error(f"Database error during login for '{login_id}': [{err.errno}] {err.msg}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred during login. Please try again."
        )
    except Exception as ex:
        logger.exception(f"Unexpected error during login for '{login_id}': {ex}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred during login. Please try again."
        )

    token = create_persistent_session(user["id"], user["username"])
    _set_session_cookie(response, request, token)
    user.pop("password_hash", None)
    logger.info(f"User '{user['username']}' (ID: {user['id']}) logged in successfully.")
    return {"access_token": token, "token_type": "bearer", "user": user}


@router.post("/logout", response_model=MessageResponse)
def logout_user(request: Request, response: Response):
    """
    Revokes the active persistent session in the database and clears the HttpOnly session cookie.
    """
    auth_header = request.headers.get("Authorization", "")
    bearer_token = auth_header.split(" ", 1)[1].strip() if auth_header.lower().startswith("bearer ") else None
    cookie_token = request.cookies.get(SESSION_COOKIE_NAME)
    for tok in (cookie_token, bearer_token):
        if tok:
            revoke_session(tok)
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        httponly=True,
        secure=_is_https_request(request),
        samesite="lax",
    )
    return {"success": True, "message": "Signed out successfully."}


@router.post("/forgot-password", response_model=MessageResponse)
def forgot_password(data: ForgotPasswordRequest):
    """
    Initiates a password recovery request for a registered merchant email.
    Generates a secure, cryptographically random reset token, stores it with 15-minute expiry,
    and dispatches a password reset email containing the recovery link.
    Never exposes whether an email address exists in the system.
    """
    email = data.email.strip().lower()
    if not EMAIL_REGEX.match(email):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please provide a valid email address."
        )

    generic_msg = (
        f"If a KadaiMate store account is registered with {email}, "
        "password reset instructions have been sent. The link is valid for 15 minutes."
    )

    try:
        with get_db_cursor(dictionary=True) as cursor:
            cursor.execute("SELECT id, username, owner_name, email FROM users WHERE email = %s;", (email,))
            user = cursor.fetchone()

            if not user:
                logger.info("Password reset requested for unregistered email (generic response returned).")
                return {
                    "success": True,
                    "message": generic_msg,
                    "reset_link": None,
                }

            # Avoid duplicate emails from rapid repeated requests within 60 seconds
            recent_cutoff = datetime.datetime.now() - datetime.timedelta(seconds=60)
            cursor.execute(
                """
                SELECT reset_token FROM password_resets
                WHERE user_id = %s AND is_used = FALSE AND created_at >= %s
                ORDER BY created_at DESC LIMIT 1;
                """,
                (user["id"], recent_cutoff),
            )
            recent_record = cursor.fetchone()
            if recent_record:
                logger.info(f"Suppressed duplicate password reset email for user ID {user['id']} within cooldown.")
                recent_url = f"{FRONTEND_URL}/#reset-password?token={recent_record['reset_token']}"
                return {
                    "success": True,
                    "message": generic_msg,
                    "reset_link": recent_url if not is_smtp_configured() else None,
                }

            # Invalidate any existing unused reset tokens for this user
            cursor.execute(
                "UPDATE password_resets SET is_used = TRUE WHERE user_id = %s AND is_used = FALSE;",
                (user["id"],),
            )

            # Generate 32-byte secure URL-safe reset token
            reset_token = secrets.token_urlsafe(32)
            expires_at = datetime.datetime.now() + datetime.timedelta(minutes=15)

            cursor.execute(
                """
                INSERT INTO password_resets (user_id, email, reset_token, expires_at, is_used)
                VALUES (%s, %s, %s, %s, FALSE);
                """,
                (user["id"], user["email"], reset_token, expires_at),
            )
    except HTTPException:
        raise
    except mysql.connector.Error as err:
        logger.error(f"Database error during forgot-password: [{err.errno}] {err.msg}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to process password recovery right now. Please try again later.",
        )

    reset_url = f"{FRONTEND_URL}/#reset-password?token={reset_token}"
    live_smtp = is_smtp_configured()
    delivered = send_password_reset_email(
        to_email=user["email"],
        owner_name=user["owner_name"],
        reset_link=reset_url,
        expires_in_minutes=15,
        async_mode=not live_smtp,
    )

    if live_smtp and not delivered:
        logger.error(f"Password reset email delivery failed for user ID {user['id']}.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to deliver password recovery email right now. Please check email settings or try again later.",
        )

    return {
        "success": True,
        "message": generic_msg,
        "reset_link": reset_url if not live_smtp else None,
    }


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(data: ResetPasswordRequest):
    """
    Completes password reset using a valid, unexpired reset token.
    Validates password strength and matching confirm password, updates password hash,
    and permanently invalidates the token to prevent replay attacks.
    """
    token = data.token.strip()
    if not token:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reset token is required.")

    if len(data.new_password) < 6:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Password must be at least 6 characters.")

    if data.new_password != data.confirm_password:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="New password and Confirm Password do not match.")

    with get_db_cursor(dictionary=True) as cursor:
        cursor.execute(
            """
            SELECT id, user_id, email, expires_at, is_used 
            FROM password_resets 
            WHERE reset_token = %s 
            LIMIT 1;
            """,
            (token,)
        )
        record = cursor.fetchone()

        if not record or record["is_used"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This password reset link is invalid or has already been used. Please request a new one."
            )

        # Check expiration
        now = datetime.datetime.now()
        if record["expires_at"] < now:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This password reset link has expired. Please request a new one."
            )

        # Update user's password
        new_hashed = hash_password(data.new_password)
        cursor.execute("UPDATE users SET password_hash = %s WHERE id = %s;", (new_hashed, record["user_id"]))

        # Mark token as used
        cursor.execute("UPDATE password_resets SET is_used = TRUE WHERE id = %s;", (record["id"],))

    return {
        "success": True,
        "message": "Your password has been reset successfully! You can now sign in with your new credentials."
    }


@router.get("/me", response_model=UserResponse)
def get_current_profile(current_user: dict = Depends(get_current_user)):
    """
    Retrieves the authenticated shopkeeper's profile and guarantees current database state.
    """
    with get_db_cursor(dictionary=True) as cursor:
        cursor.execute(
            "SELECT id, username, shop_name, owner_name, phone, email, preferred_language, created_at FROM users WHERE id = %s;",
            (current_user["user_id"],)
        )
        user = cursor.fetchone()
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User account not found.")
        return user


@router.put("/preferences", response_model=UserResponse)
def update_preferences(data: UserUpdateRequest, current_user: dict = Depends(get_current_user)):
    """
    Updates user settings including preferred UI language (en, ta, hi, te, ml, kn).
    """
    updates = []
    params = []
    if data.shop_name is not None:
        updates.append("shop_name = %s")
        params.append(data.shop_name.strip())
    if data.owner_name is not None:
        updates.append("owner_name = %s")
        params.append(data.owner_name.strip())
    if data.phone is not None:
        updates.append("phone = %s")
        params.append(data.phone.strip() if data.phone else None)
    if data.email is not None:
        updates.append("email = %s")
        params.append(data.email.strip().lower() if data.email else None)
    if data.preferred_language is not None:
        updates.append("preferred_language = %s")
        params.append(data.preferred_language)

    if updates:
        query = f"UPDATE users SET {', '.join(updates)} WHERE id = %s;"
        params.append(current_user["user_id"])
        with get_db_cursor() as cursor:
            cursor.execute(query, tuple(params))

    return get_current_profile(current_user)
