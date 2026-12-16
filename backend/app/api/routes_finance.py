"""Objetivos, deudas y diagnóstico financiero.

Sin `from __future__ import annotations`: el CRUD genérico usa tipos de un closure que FastAPI debe resolver.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_profile, not_found, user_today
from app.core.db import get_db
from app.models import Debt, FinancialDiagnostic, Goal, InvestorProfile
from app.schemas import DebtIn, DebtOut, DiagnosticIn, DiagnosticOut, GoalIn, GoalOut
from app.services.core import audit
from app.services.diagnostic_service import latest_diagnostic, run_engine, save_diagnostic, texts_for

router = APIRouter()


def _crud(model, schema_in, schema_out, path: str, tag: str, label: str):
    @router.get(f"/{path}", response_model=list[schema_out], tags=[tag], name=f"list_{path}")
    def list_items(profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
        return db.scalars(select(model).where(model.user_id == profile.user_id).order_by(model.created_at)).all()

    @router.post(f"/{path}", response_model=schema_out, status_code=201, tags=[tag], name=f"create_{path}")
    def create_item(body: schema_in, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
        row = model(user_id=profile.user_id, **body.model_dump())
        db.add(row)
        db.flush()
        audit(db, profile.user_id, "crear", model.__tablename__, str(row.id), {})
        db.commit()
        db.refresh(row)
        return row

    @router.put(f"/{path}/{{item_id}}", response_model=schema_out, tags=[tag], name=f"update_{path}")
    def update_item(item_id: uuid.UUID, body: schema_in, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
        row = db.get(model, item_id)
        if row is None or row.user_id != profile.user_id:
            raise not_found(label)
        for k, v in body.model_dump().items():
            setattr(row, k, v)
        audit(db, profile.user_id, "actualizar", model.__tablename__, str(row.id), {})
        db.commit()
        db.refresh(row)
        return row

    @router.delete(f"/{path}/{{item_id}}", status_code=204, tags=[tag], name=f"delete_{path}")
    def delete_item(item_id: uuid.UUID, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
        row = db.get(model, item_id)
        if row is None or row.user_id != profile.user_id:
            raise not_found(label)
        db.delete(row)
        audit(db, profile.user_id, "eliminar", model.__tablename__, str(item_id), {})
        db.commit()
        return Response(status_code=204)


_crud(Goal, GoalIn, GoalOut, "goals", "objetivos", "Objetivo")
_crud(Debt, DebtIn, DebtOut, "debts", "deudas", "Deuda")


def _out(row: FinancialDiagnostic) -> DiagnosticOut:
    return DiagnosticOut(id=row.id, created_at=row.created_at, inputs=row.inputs, result=row.result, texts=texts_for(row.result))


@router.post("/diagnostics", response_model=DiagnosticOut, status_code=201, tags=["diagnostico"])
def create_diagnostic(body: DiagnosticIn, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    inputs = body.model_dump(mode="json")
    try:
        row = save_diagnostic(db, profile, inputs, user_today(profile))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"code": "invalid_input", "message": str(exc)}) from exc
    return _out(row)


@router.post("/diagnostics/preview", tags=["diagnostico"])
def preview_diagnostic(body: DiagnosticIn, profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    """Calcula sin guardar (para ver el efecto de un cambio antes de registrarlo)."""
    try:
        result = run_engine(db, profile, body.model_dump(mode="json"), user_today(profile))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"code": "invalid_input", "message": str(exc)}) from exc
    return {"result": result, "texts": texts_for(result)}


@router.get("/diagnostics/latest", response_model=DiagnosticOut | None, tags=["diagnostico"])
def get_latest(profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    row = latest_diagnostic(db, profile.user_id)
    return _out(row) if row else None


@router.get("/diagnostics", tags=["diagnostico"])
def history(profile: InvestorProfile = Depends(current_profile), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(FinancialDiagnostic)
        .where(FinancialDiagnostic.user_id == profile.user_id)
        .order_by(FinancialDiagnostic.created_at.desc())
        .limit(50)
    ).all()
    return [
        {"id": r.id, "created_at": r.created_at, "traffic_light": r.traffic_light, "investable_capital": int(r.investable_capital)}
        for r in rows
    ]
