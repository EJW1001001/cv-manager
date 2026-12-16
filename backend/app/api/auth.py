"""``/api/auth`` routes: register, login, logout, current user, change password.

Thin layer: parsing, cookies and translating ``AuthError`` into HTTP errors. The rules
live in :mod:`backend.app.services.auth_service`.
"""

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from .. import config
from ..deps import client_ip, current_session, current_user, get_db
from ..schemas.auth import ChangePasswordRequest, LoginRequest, RegisterRequest, UserOut
from ..services import auth_service

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _error(error: auth_service.AuthError) -> HTTPException:
    headers = {"Retry-After": str(error.retry_after)} if error.retry_after else None
    return HTTPException(status_code=error.status_code, detail=error.code, headers=headers)


def _set_cookies(response: Response, cookies: auth_service.SessionCookies) -> None:
    secure = config.cookie_secure()
    # The session cookie is invisible to JavaScript; the CSRF one must be readable so the
    # client can echo it in the X-CSRF-Token header.
    response.set_cookie(
        config.SESSION_COOKIE, cookies.session_value, max_age=cookies.max_age,
        httponly=True, samesite="lax", secure=secure, path="/",
    )
    response.set_cookie(
        config.CSRF_COOKIE, cookies.csrf_value, max_age=cookies.max_age,
        httponly=False, samesite="lax", secure=secure, path="/",
    )


def _clear_cookies(response: Response) -> None:
    secure = config.cookie_secure()
    response.delete_cookie(config.SESSION_COOKIE, httponly=True, samesite="lax", secure=secure, path="/")
    response.delete_cookie(config.CSRF_COOKIE, httponly=False, samesite="lax", secure=secure, path="/")


@router.post("/register", response_model=UserOut, status_code=201)
def register(payload: RegisterRequest, request: Request, response: Response, db=Depends(get_db)):
    """Create an account and sign it in. 400 weak password/invalid email, 409 email taken."""
    try:
        user = auth_service.register(
            db, payload.email, payload.password, payload.display_name, client_ip(request)
        )
        # Sign in right away; the password was just validated, so go straight to a session.
        cookies = auth_service.start_session(db, user["id"])
    except auth_service.AuthError as error:
        raise _error(error) from error
    _set_cookies(response, cookies)
    return user


@router.post("/login", response_model=UserOut)
def login(payload: LoginRequest, request: Request, response: Response, db=Depends(get_db)):
    """Sign in. 401 ``invalid_credentials`` (same for unknown email), 429 with ``Retry-After``."""
    try:
        user, cookies = auth_service.login(db, payload.email, payload.password, client_ip(request))
    except auth_service.AuthError as error:
        raise _error(error) from error
    _set_cookies(response, cookies)
    return user


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db=Depends(get_db)):
    """End the session and clear both cookies.

    Without a valid session this still clears the cookies (so a stale browser recovers); with
    one, the CSRF check applies so another site cannot sign the user out.
    """
    cookie = request.cookies.get(config.SESSION_COOKIE)
    if auth_service.resolve_session(db, cookie) is not None:
        current_session(request, db)  # raises 403 on a missing/wrong CSRF token
        auth_service.end_session(db, cookie)
    _clear_cookies(response)


@router.get("/me", response_model=UserOut)
def me(user=Depends(current_user)):
    """The signed-in user, or 401."""
    return user


@router.post("/change-password", status_code=204)
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    session=Depends(current_session),
    db=Depends(get_db),
):
    """Change the password (needs the current one) and sign out the user's other sessions."""
    try:
        auth_service.change_password(
            db, session.user["id"], session.token, payload.current_password, payload.new_password,
            client_ip(request),
        )
    except auth_service.AuthError as error:
        raise _error(error) from error
