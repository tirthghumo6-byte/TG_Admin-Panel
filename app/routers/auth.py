from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import (
    create_access_token,
    get_current_admin,
    hash_password,
    verify_password,
)
from app.models.admin import AdminUser
from app.schemas.common import (
    AdminCreateRequest,
    AdminLoginRequest,
    AdminLoginResponse,
    AdminUserOut,
)

router = APIRouter(prefix="/auth", tags=["Admin Auth"])


@router.post("/login", response_model=AdminLoginResponse)
def login_admin(payload: AdminLoginRequest, db: Session = Depends(get_db)):
    admin = db.query(AdminUser).filter(AdminUser.email == payload.email.lower().strip()).first()
    if not admin or not admin.is_active or not verify_password(payload.password, admin.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    token = create_access_token(
        subject=admin.email,
        extra_claims={"admin_id": admin.id, "role": admin.role},
    )
    return {
        "accessToken": token,
        "tokenType": "bearer",
        "admin": {
            "id": admin.id,
            "fullName": admin.full_name,
            "email": admin.email,
            "role": admin.role,
            "designation": admin.designation,
        },
    }


@router.get("/me", response_model=AdminUserOut)
def get_me(current_admin: AdminUser = Depends(get_current_admin)):
    return {
        "id": current_admin.id,
        "fullName": current_admin.full_name,
        "email": current_admin.email,
        "role": current_admin.role,
        "designation": current_admin.designation,
    }


@router.post("/users", response_model=AdminUserOut, status_code=status.HTTP_201_CREATED)
def create_admin_user(
    payload: AdminCreateRequest,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    if current_admin.role not in ("super_admin", "trip_manager"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient role privileges")
    email = payload.email.lower().strip()
    if db.query(AdminUser).filter(AdminUser.email == email).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Admin email already exists")

    user = AdminUser(
        full_name=payload.fullName.strip(),
        email=email,
        password_hash=hash_password(payload.password),
        role=payload.role,
        designation=payload.designation,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return {
        "id": user.id,
        "fullName": user.full_name,
        "email": user.email,
        "role": user.role,
        "designation": user.designation,
    }
