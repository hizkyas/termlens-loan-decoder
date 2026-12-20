import secrets
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field, HttpUrl
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_current_user
from app.db.models import User, WebhookEndpoint, Workspace, WorkspaceMember
from app.db.session import get_db

router = APIRouter(prefix="/api/v1/enterprise", tags=["enterprise"])


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)


class MemberAdd(BaseModel):
    email: EmailStr
    role: Literal["admin", "analyst", "reviewer"] = "analyst"


class WebhookCreate(BaseModel):
    url: HttpUrl
    events: list[str] = Field(default_factory=lambda: ["agreement.analyzed", "risk.high_detected"])


@router.get("/workspaces")
def list_workspaces(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = (
        select(Workspace)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
        .where(WorkspaceMember.user_id == user.id)
        .options(selectinload(Workspace.members))
    )
    rows = db.scalars(stmt).all()
    return [
        {
            "id": ws.id,
            "name": ws.name,
            "owner_id": ws.owner_id,
            "member_count": len(ws.members),
            "my_role": next((m.role for m in ws.members if m.user_id == user.id), "viewer"),
            "created_at": ws.created_at,
        }
        for ws in rows
    ]


@router.post("/workspaces", status_code=status.HTTP_201_CREATED)
def create_workspace(
    payload: WorkspaceCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ws = Workspace(name=payload.name.strip(), owner_id=user.id)
    db.add(ws)
    db.flush()
    db.add(WorkspaceMember(workspace_id=ws.id, user_id=user.id, role="admin"))
    db.commit()
    db.refresh(ws)
    return {"id": ws.id, "name": ws.name, "owner_id": ws.owner_id, "my_role": "admin"}


@router.post("/workspaces/{workspace_id}/members", status_code=status.HTTP_201_CREATED)
def add_workspace_member(
    workspace_id: str,
    payload: MemberAdd,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    actor_membership = db.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user.id,
        )
    )
    if not actor_membership or actor_membership.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only workspace admins can manage members.",
        )

    target = db.scalar(select(User).where(User.email == payload.email.lower().strip()))
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target user not found.")

    existing = db.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == target.id,
        )
    )
    if existing:
        existing.role = payload.role
        db.commit()
        return {"user_id": target.id, "email": target.email, "role": existing.role}

    member = WorkspaceMember(workspace_id=workspace_id, user_id=target.id, role=payload.role)
    db.add(member)
    db.commit()
    return {"user_id": target.id, "email": target.email, "role": member.role}


@router.get("/webhooks")
def list_webhooks(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(WebhookEndpoint).where(WebhookEndpoint.user_id == user.id)).all()
    return [
        {
            "id": w.id,
            "url": w.url,
            "events": w.events,
            "is_active": w.is_active,
            "secret_preview": f"{w.secret[:6]}...",
            "created_at": w.created_at,
        }
        for w in rows
    ]


@router.post("/webhooks", status_code=status.HTTP_201_CREATED)
def create_webhook(
    payload: WebhookCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    secret = secrets.token_hex(24)
    wh = WebhookEndpoint(
        user_id=user.id,
        url=str(payload.url),
        secret=secret,
        events=payload.events,
    )
    db.add(wh)
    db.commit()
    db.refresh(wh)
    return {
        "id": wh.id,
        "url": wh.url,
        "secret": secret,
        "events": wh.events,
        "is_active": wh.is_active,
    }


@router.delete("/webhooks/{webhook_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_webhook(
    webhook_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    wh = db.get(WebhookEndpoint, webhook_id)
    if not wh or wh.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Webhook not found.")
    db.delete(wh)
    db.commit()
    return None
