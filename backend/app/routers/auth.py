# -*- coding: utf-8 -*-
"""认证：注册 / 登录 / 当前用户 / 修改密码。"""
import re

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import config
from ..database import SessionLocal, get_db
from ..models import User
from ..schemas import ChangePasswordIn, LoginIn, RegisterIn, TokenOut, UserOut
from ..security import create_token, get_current_user, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])
_USERNAME_RE = re.compile(r"^[A-Za-z0-9_.\-\u4e00-\u9fff]{2,32}$")


def user_out(u: User) -> UserOut:
    return UserOut(id=u.id, username=u.username, display_name=u.display_name or u.username, is_admin=bool(u.is_admin))


def ensure_default_user():
    """启动时确保默认账号存在（admin / admin123，可用 CADFORGE_DEFAULT_USER/PASSWORD 覆盖；用户名设为空则关闭）。
    已存在同名用户时不做任何修改（不会重置密码）。"""
    username = config.DEFAULT_USERNAME
    if not username:
        return None
    db = SessionLocal()
    try:
        if db.query(User).filter(User.username == username).first() is not None:
            return None
        has_admin = db.query(User).filter(User.is_admin.is_(True)).first() is not None
        user = User(
            username=username,
            password_hash=hash_password(config.DEFAULT_PASSWORD),
            display_name="管理员" if not has_admin else username,
            is_admin=not has_admin,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user
    finally:
        db.close()


@router.post("/register", response_model=TokenOut)
def register(data: RegisterIn, db: Session = Depends(get_db)):
    username = data.username.strip()
    if not _USERNAME_RE.match(username):
        raise HTTPException(status_code=400, detail="用户名需为 2-32 位字母、数字、下划线、点、横线或中文")
    exists = db.query(User).filter(User.username == username).first()
    if exists is not None:
        raise HTTPException(status_code=409, detail="用户名已被注册")
    is_first = db.query(User).count() == 0
    user = User(
        username=username,
        password_hash=hash_password(data.password),
        display_name=(data.display_name or "").strip() or username,
        is_admin=is_first,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return TokenOut(token=create_token(user.id), user=user_out(user))


@router.post("/login", response_model=TokenOut)
def login(data: LoginIn, db: Session = Depends(get_db)):
    username = data.username.strip()
    user = db.query(User).filter(User.username == username).first()
    if user is None or not verify_password(data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    return TokenOut(token=create_token(user.id), user=user_out(user))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user_out(user)


@router.post("/change-password")
def change_password(data: ChangePasswordIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not verify_password(data.old_password, user.password_hash):
        raise HTTPException(status_code=400, detail="原密码不正确")
    user.password_hash = hash_password(data.new_password)
    db.add(user)
    db.commit()
    return {"ok": True, "message": "密码已修改"}
