import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.databases.database import get_db
from app.models.user import User
from app.schemas.auth import LoginRequest, LoginResponse, RegisterRequest, RegisterResponse
from app.services.password_service import hash_password, verify_password
from app.services.jwt_service import create_access_token
from app.models.password_reset_token import PasswordResetToken
from app.schemas.password_reset import ForgotPasswordRequest, PasswordResetRequest, PasswordResetResponse
from app.services.email_service import send_password_reset_email
from app.services.password_reset_service import build_reset_link, generate_reset_token, hash_reset_token


router = APIRouter(prefix="/api/auth", tags=["Authentication"])
logger = logging.getLogger(__name__)


def _deliver_reset_email(recipient: str, reset_link: str) -> bool:
    try:
        send_password_reset_email(recipient, reset_link)
    except Exception as exc:
        logger.warning("Password reset email delivery failed (%s)", type(exc).__name__)
        return False
    return True


@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
def register_user(request: RegisterRequest, db: Session = Depends(get_db)):
    email = str(request.email).strip().lower()

    existing_user = db.scalar(select(User).where(User.email == email))
    if existing_user is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        email=email,
        hashed_password=hash_password(request.password),
        is_active=True,
    )

    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )
    db.refresh(user)

    return {
        "message": "User registered successfully.",
        "user": user,
    }


@router.post("/login", response_model=LoginResponse)
def login_user(request: LoginRequest, db: Session = Depends(get_db)):
    email = str(request.email).strip().lower()
    user = db.scalar(select(User).where(User.email == email))

    if user is None or not verify_password(request.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive.",
        )

    access_token = create_access_token(user_id=user.id)
    return {"access_token": access_token, "token_type": "bearer"}


@router.post("/forgot-password", response_model=PasswordResetResponse)
def forgot_password(
    request: ForgotPasswordRequest,
    db: Session = Depends(get_db),
):
    generic_response = {"message": "If an account exists for that email, password reset instructions will be sent."}
    email = str(request.email).strip().lower()
    user = db.scalar(select(User).where(User.email == email, User.is_active.is_(True)))
    if user is None:
        return generic_response

    raw_token, token_hash, expires_at = generate_reset_token()
    now = datetime.now(timezone.utc)
    reset_record = PasswordResetToken(
        user_id=user.id,
        token_hash=token_hash,
        expires_at=expires_at,
        created_at=now,
    )
    db.add(reset_record)
    db.commit()

    delivered = _deliver_reset_email(
        user.email,
        build_reset_link(raw_token),
    )
    if not delivered:
        db.delete(reset_record)
        db.commit()
        return generic_response

    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id,
        PasswordResetToken.used_at.is_(None),
        PasswordResetToken.id != reset_record.id,
    ).update({PasswordResetToken.used_at: now}, synchronize_session=False)
    db.commit()
    return generic_response


@router.post("/reset-password", response_model=PasswordResetResponse)
def reset_password(request: PasswordResetRequest, db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    token_hash = hash_reset_token(request.token)
    reset_record = db.scalar(select(PasswordResetToken).where(
        PasswordResetToken.token_hash == token_hash,
        PasswordResetToken.used_at.is_(None),
    ))

    if reset_record is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset token.")

    expires_at = reset_record.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        reset_record.used_at = now
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset token.")

    user = db.get(User, reset_record.user_id)
    if user is None or not user.is_active:
        db.execute(
            update(PasswordResetToken)
            .where(PasswordResetToken.id == reset_record.id, PasswordResetToken.used_at.is_(None))
            .values(used_at=now)
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset token.")

    consumed = db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.id == reset_record.id, PasswordResetToken.used_at.is_(None))
        .values(used_at=now)
    )
    if consumed.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset token.")

    user.hashed_password = hash_password(request.new_password)
    db.commit()
    return {"message": "Password reset successfully."}
