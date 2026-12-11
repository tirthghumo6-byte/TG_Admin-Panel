from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_admin
from app.models.admin import AdminUser, ComplianceBanner

router = APIRouter(prefix="/compliance-banners", tags=["Compliance Banners"])


@router.get("")
def list_compliance_banners(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    banners = (
        db.query(ComplianceBanner)
        .filter(ComplianceBanner.is_dismissed.is_(False))
        .order_by(ComplianceBanner.id.desc())
        .all()
    )
    return {
        "items": [
            {
                "id": b.id,
                "title": b.title,
                "badgeText": b.badge_text,
                "description": b.description,
                "pendingCount": b.pending_count,
                "severity": b.severity,
                "actionUrl": b.action_url,
                "isDismissed": b.is_dismissed,
            }
            for b in banners
        ]
    }


@router.patch("/{banner_id}/dismiss")
def dismiss_compliance_banner(
    banner_id: int,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    banner = db.query(ComplianceBanner).filter(ComplianceBanner.id == banner_id).first()
    if not banner:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Compliance banner not found")
    banner.is_dismissed = True
    banner.dismissed_at = datetime.now(timezone.utc)
    db.commit()
    return {"id": banner.id, "isDismissed": True, "dismissedAt": banner.dismissed_at}
