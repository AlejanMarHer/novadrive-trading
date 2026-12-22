"""Alertas (sección 14): se crean sin duplicados, con fecha y fuente, y sin lenguaje de presión.

Privacidad: los textos no llevan montos, porque también salen por Telegram. El detalle se ve en la app.
"""
from __future__ import annotations

import uuid
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models import Alert, AlertDelivery, AlertPreferences, DecisionGuide, DecisionJournalEntry, InvestorProfile
from app.quant.portfolio import DEPOSIT_TYPES
from app.services import market_service as market
from app.services import etf_service, health_service, telegram
from app.services.core import all_parameters, param_value
from app.services.offers_service import active_positions, position_value, speculative_falls
from app.services.today_service import pending_journal_review, today_view

MAX_ATTEMPTS = 3
OWN_SOURCE = "Lo que registraste en la app"


def preferences(db: Session, user_id: uuid.UUID) -> AlertPreferences:
    row = db.get(AlertPreferences, user_id)
    if row is None:
        db.execute(pg_insert(AlertPreferences).values(user_id=user_id).on_conflict_do_nothing())
        db.commit()
        row = db.get(AlertPreferences, user_id)
    return row


def create_alert(
    db: Session, user_id: uuid.UUID, kind: str, dedupe_key: str, title: str, body: str, *, link: str | None = None,
    source: str = OWN_SOURCE, data_as_of: datetime | None = None,
) -> uuid.UUID | None:
    """Crea la alerta una sola vez por `dedupe_key`. Devuelve None si ya existía."""
    return db.execute(
        pg_insert(Alert)
        .values(
            id=uuid.uuid4(), user_id=user_id, kind=kind, dedupe_key=dedupe_key[:160], title=title[:200], body=body, link=link, source=source,
            data_as_of=data_as_of or datetime.now(timezone.utc),
        )
        .on_conflict_do_nothing(constraint="uq_alert_dedupe")
        .returning(Alert.id)
    ).scalar()


def generate(db: Session, profile: InvestorProfile, now: datetime) -> list[uuid.UUID]:
    """Revisa vencimientos, reflexiones, diario, cobertura y entidades. Se puede ejecutar muchas veces sin repetir avisos."""
    uid = profile.user_id
    today = now.astimezone(ZoneInfo(profile.timezone)).date()
    params = all_parameters(db)
    new: list[uuid.UUID | None] = []

    positions = active_positions(db, uid)
    reminder = int(param_value(params, "maturity_reminder_days", 15))
    for p in positions:
        if p.maturity_date is None:
            continue
        days = (p.maturity_date - today).days
        # Un aviso al entrar en el plazo y otro el día del vencimiento.
        if days <= reminder:
            stage = "vencida" if days <= 0 else "pronto"
            when = f"venció el {p.maturity_date:%d/%m/%Y}" if days < 0 else "vence hoy" if days == 0 else f"vence en {days} día(s), el {p.maturity_date:%d/%m/%Y}"
            new.append(create_alert(
                db, uid, "seguimiento", f"vencimiento:{p.id}:{p.maturity_date}:{stage}", f"«{p.name}» {when}",
                "Decide con calma si quieres renovarla, cambiarla o dejar el dinero disponible. Pregunta a la entidad si se renueva sola y hasta qué día puedes avisar.",
                link="/portafolio",
            ))

    for g in db.scalars(select(DecisionGuide).where(DecisionGuide.user_id == uid, DecisionGuide.status == "en_curso", DecisionGuide.current_step == 8)):
        if g.reflection_until and g.reflection_until <= now:
            new.append(create_alert(
                db, uid, "seguimiento", f"reflexion:{g.id}:{g.reflection_until.isoformat()}", "Terminó tu período de reflexión",
                f"Ya puedes continuar la guía «{g.title}» cuando quieras. Si cambiaste de opinión, también está bien.", link=f"/guia?id={g.id}",
            ))

    entries = list(db.scalars(select(DecisionJournalEntry).where(DecisionJournalEntry.user_id == uid)))
    pending = pending_journal_review(entries, today)
    if pending:
        e, months = pending
        new.append(create_alert(
            db, uid, "seguimiento", f"diario:{e.id}:{months}", f"Revisa una decisión de hace {months} meses",
            f"Compara lo que esperabas de «{e.title}» con lo que pasó. Son dos minutos.", link="/portafolio#diario",
        ))

    coverage = param_value(params, "fogafin_coverage_cop")
    groups: list[tuple[str, Decimal]] = []
    for p in positions:
        if p.entity and p.currency == "COP" and p.product_type in DEPOSIT_TYPES:
            i = next((i for i, (name, _) in enumerate(groups) if market.same_entity(name, p.entity)), None)
            if i is None:
                groups.append((p.entity, position_value(p)))
            else:
                groups[i] = (groups[i][0], groups[i][1] + position_value(p))
    for name, total in groups:
        if coverage is not None and total > Decimal(str(coverage)):
            new.append(create_alert(
                db, uid, "riesgo", f"fogafin:{market.normalize(name)}:{today:%Y-%m}", f"Tienes más de lo que cubre el seguro en {name}",
                "La suma de tus depósitos en esa entidad supera la cobertura de Fogafín. Revisa si te conviene repartir cuando venzan.", link="/portafolio",
            ))
        ent = market.entity_view(market.match_entity(db, name), today)
        if ent["known"] and ent["supervised"] is False:
            new.append(create_alert(
                db, uid, "riesgo", f"vigilancia:{market.normalize(name)}", f"{name} no aparece en la lista de entidades vigiladas",
                "La última lista oficial ya no incluye esta entidad. Puede ser una fusión o un cambio de nombre: confírmalo en la Superintendencia Financiera.",
                link="/portafolio", source="Superintendencia Financiera de Colombia",
                data_as_of=datetime.fromisoformat(ent["sfc_checked_at"]).replace(tzinfo=timezone.utc),
            ))
    for p in speculative_falls(db, uid, params):
        new.append(create_alert(
            db, uid, "riesgo", f"caida_cripto:{p.id}:{today:%Y-%m}", f"«{p.name}» ha caído bastante",
            "Antes de hacer algo, lee el plan y la condición de salida que escribiste cuando empezaste. Poner más dinero para recuperarte aumenta lo que puedes perder.",
            link="/portafolio", source="Binance (cierre diario) y TRM", data_as_of=datetime.combine(p.current_value_date, time.max, timezone.utc) if p.current_value_date else None,
        ))
    for c in etf_service.alert_candidates(db, profile, preferences(db, uid), today):
        as_of = datetime(c["as_of"].year, c["as_of"].month, c["as_of"].day, 21, tzinfo=timezone.utc)  # cierre de la bolsa de Nueva York
        new.append(create_alert(db, uid, c["kind"], c["key"], c["title"], c["body"], link=c["link"], source=c["source"], data_as_of=as_of))
    year, week, _ = now.isocalendar()
    for c in health_service.review(db, get_settings(), now, today)["checks"]:
        if c["status"] == "problema" and c["key"] != "tareas":  # si esto corre, las tareas ya volvieron
            new.append(create_alert(
                db, uid, "seguimiento", f"salud:{c['key']}:{year}-{week:02d}", f"La app necesita atención: {c['label'].lower()}", c["message"],
                link="/configuracion#sistema", source="Revisión automática de la app", data_as_of=now,
            ))
    db.commit()
    return [a for a in new if a]


def daily_summary(db: Session, profile: InvestorProfile, now: datetime) -> uuid.UUID | None:
    today = now.astimezone(ZoneInfo(profile.timezone)).date()
    action = today_view(db, profile, today)["primary_action"]
    lines = [f"Hoy: {action['title']}."]
    unread = db.scalar(
        select(func.count()).select_from(Alert).where(Alert.user_id == profile.user_id, Alert.read_at.is_(None), Alert.kind.in_(("riesgo", "seguimiento")))
    )
    if unread:
        lines.append(f"Tienes {unread} aviso(s) sin leer.")
    stale = [s["label"] for s in market.sources_view(db, today) if s["key"] != "banrep" and s["status"] != "vigente"]
    if stale:
        lines.append("Datos por actualizar: " + "; ".join(stale) + ".")
    new = create_alert(db, profile.user_id, "resumen", f"resumen:{today}", f"Tu resumen del {today:%d/%m/%Y}", " ".join(lines), link="/")
    db.commit()
    return new


def message_text(alert: Alert, settings: Settings, tz: str) -> str:
    when = (alert.data_as_of or alert.created_at).astimezone(ZoneInfo(tz))
    parts = [alert.title, "", alert.body, "", f"Datos: {alert.source or OWN_SOURCE}, {when:%d/%m/%Y %H:%M}."]
    if alert.link:
        parts.append(f"Ver en la app: {settings.app_url}{alert.link}")
    return "\n".join(parts)


def _skip_reason(db: Session, alert: Alert, prefs: AlertPreferences, settings: Settings, now: datetime) -> str | None:
    if not settings.telegram_ready:
        return "Telegram no está configurado"
    if not prefs.telegram_enabled:
        return "Desactivaste Telegram"
    allowed = {"resumen": prefs.daily_summary, "riesgo": prefs.risk_alerts, "seguimiento": prefs.follow_up_alerts, "prioritaria": prefs.opportunity_alerts}
    if not allowed.get(alert.kind, True):
        return "Desactivaste este tipo de aviso"
    sent = db.scalar(
        select(func.count()).select_from(AlertDelivery).join(Alert, Alert.id == AlertDelivery.alert_id)
        .where(Alert.user_id == alert.user_id, AlertDelivery.status == "enviada", AlertDelivery.sent_at > now - timedelta(hours=24))
    )
    if sent >= prefs.max_per_day:
        return "Llegaste al máximo de mensajes por día"
    return None


def deliver(db: Session, alert_id: uuid.UUID, settings: Settings, now: datetime) -> str:
    """Envía una alerta por Telegram como máximo una vez.

    La entrega se marca «enviando» y se confirma en la base ANTES de llamar a Telegram. Si el proceso muere a mitad de
    camino no se reintenta: es preferible perder un aviso (queda en la app) a repetirlo.
    """
    alert = db.get(Alert, alert_id)
    if alert is None:
        return "omitida"
    db.execute(
        pg_insert(AlertDelivery).values(alert_id=alert_id, channel="telegram", status="error", attempts=0)
        .on_conflict_do_nothing(constraint="uq_delivery_alert_channel")
    )
    d = db.scalars(select(AlertDelivery).where(AlertDelivery.alert_id == alert_id, AlertDelivery.channel == "telegram").with_for_update()).one()
    if d.status in ("enviada", "enviando", "omitida") or d.attempts >= MAX_ATTEMPTS:
        db.commit()
        return d.status
    reason = _skip_reason(db, alert, preferences(db, alert.user_id), settings, now)
    if reason:
        d.status, d.detail = "omitida", reason
        db.commit()
        return d.status
    d.status, d.attempts, d.detail = "enviando", d.attempts + 1, None
    db.commit()
    profile = db.get(InvestorProfile, alert.user_id)
    try:
        d.provider_message_id = telegram.send(settings, message_text(alert, settings, profile.timezone))
        d.status, d.sent_at = "enviada", datetime.now(timezone.utc)
    except telegram.TelegramError as exc:
        d.status, d.detail = "error", str(exc)
        if exc.permanent:
            d.attempts = MAX_ATTEMPTS
        db.commit()
        if not exc.permanent:
            raise
        return d.status
    db.commit()
    return d.status
