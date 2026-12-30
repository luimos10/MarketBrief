"""
Sesiones de mercado y nombres de archivo por edición.

Cada corrida del brief corresponde a la próxima apertura (Tokio, Londres o
Nueva York). Los outputs se nombran con la fecha de esa apertura y el slug de
la sesión para no sobrescribir las otras dos ediciones del día.

Todas las horas se calculan con `zoneinfo` (DST incluido) y los feriados de
bolsa se saltan con el calendario curado de abajo.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

EXCHANGES = [
    ("Tokio", "Asia/Tokyo", 9, 0, "tokio"),
    ("Londres", "Europe/London", 8, 0, "londres"),
    ("Nueva York", "America/New_York", 9, 30, "ny"),
]

# Calendario curado de feriados de bolsa (días de cierre completo).
# Actualizar al inicio de cada año. No incluye cierres anticipados.
EXCHANGE_HOLIDAYS: dict[str, set[date]] = {
    "tokio": {
        # 2026
        date(2026, 1, 1), date(2026, 1, 2), date(2026, 1, 3),
        date(2026, 1, 12), date(2026, 2, 11), date(2026, 2, 23),
        date(2026, 3, 20), date(2026, 4, 29), date(2026, 5, 3),
        date(2026, 5, 4), date(2026, 5, 5), date(2026, 5, 6),
        date(2026, 7, 20), date(2026, 8, 11), date(2026, 9, 21),
        date(2026, 9, 22), date(2026, 9, 23), date(2026, 10, 12),
        date(2026, 11, 3), date(2026, 11, 23), date(2026, 12, 31),
        # 2027
        date(2027, 1, 1), date(2027, 1, 2), date(2027, 1, 3),
        date(2027, 1, 11), date(2027, 2, 11), date(2027, 2, 23),
        date(2027, 3, 22), date(2027, 4, 29), date(2027, 5, 3),
        date(2027, 5, 4), date(2027, 5, 5), date(2027, 7, 19),
        date(2027, 8, 11), date(2027, 9, 20), date(2027, 9, 23),
        date(2027, 10, 11), date(2027, 11, 3), date(2027, 11, 23),
        date(2027, 12, 31),
    },
    "londres": {
        # 2026
        date(2026, 1, 1), date(2026, 4, 3), date(2026, 4, 6),
        date(2026, 5, 4), date(2026, 5, 25), date(2026, 8, 31),
        date(2026, 12, 25), date(2026, 12, 28),
        # 2027
        date(2027, 1, 1), date(2027, 3, 26), date(2027, 3, 29),
        date(2027, 5, 3), date(2027, 5, 31), date(2027, 8, 30),
        date(2027, 12, 27), date(2027, 12, 28),
    },
    "ny": {
        # 2026
        date(2026, 1, 1), date(2026, 1, 19), date(2026, 2, 16),
        date(2026, 4, 3), date(2026, 5, 25), date(2026, 6, 19),
        date(2026, 7, 3), date(2026, 9, 7), date(2026, 11, 26),
        date(2026, 12, 25),
        # 2027
        date(2027, 1, 1), date(2027, 1, 18), date(2027, 2, 15),
        date(2027, 3, 26), date(2027, 5, 31), date(2027, 6, 18),
        date(2027, 7, 5), date(2027, 9, 6), date(2027, 11, 25),
        date(2027, 12, 24),
    },
}


def _as_utc(now_utc: datetime | None) -> datetime:
    now = now_utc or datetime.now(timezone.utc)
    if now.tzinfo is None:
        return now.replace(tzinfo=timezone.utc)
    return now.astimezone(timezone.utc)


def is_exchange_holiday(slug: str, day: date) -> bool:
    """True si `day` es feriado de cierre completo para la bolsa `slug`."""
    return day in EXCHANGE_HOLIDAYS.get(str(slug).lower(), set())


def _next_open(local: datetime, tz_name: str, open_hour: int,
               open_minute: int, slug: str) -> datetime:
    """Próxima apertura hábil en la zona local, saltando fines de semana y feriados.

    Construye cada candidato con `ZoneInfo` (no suma timedeltas a una fecha con
    tzinfo) para que los cambios de DST no desplacen la hora de apertura.
    """
    tz = ZoneInfo(tz_name)
    day = local.date()
    for _ in range(0, 400):
        if day.weekday() < 5 and not is_exchange_holiday(slug, day):
            candidate = datetime(
                day.year, day.month, day.day, open_hour, open_minute,
                tzinfo=tz,
            )
            if candidate > local:
                return candidate
        day += timedelta(days=1)
    # Fallback irracional (calendario agotado): siguiente día hábil simple.
    day = local.date() + timedelta(days=1)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return datetime(day.year, day.month, day.day, open_hour, open_minute,
                    tzinfo=tz)


def session_snapshot(now_utc: datetime | None = None) -> dict:
    """Devuelve la próxima apertura y los relojes locales de cada bolsa."""
    now = _as_utc(now_utc)
    clocks = []
    candidates = []

    for name, tz_name, open_hour, open_minute, slug in EXCHANGES:
        tz = ZoneInfo(tz_name)
        local = now.astimezone(tz)
        clocks.append((name, local.strftime("%H:%M")))

        candidate = _next_open(local, tz_name, open_hour, open_minute, slug)
        candidates.append((candidate - local, name, candidate, slug))

    _, name, opens_at, slug = min(candidates, key=lambda item: item[0])
    return {
        "name": name,
        "slug": slug,
        "opens_at": opens_at,
        "date": opens_at.date(),
        "clocks": clocks,
        "now_utc": now,
    }


def session_slug(now_utc: datetime | None = None) -> str:
    return session_snapshot(now_utc)["slug"]


def session_date(now_utc: datetime | None = None):
    return session_snapshot(now_utc)["date"]


def dated_name(prefix: str, ext: str, now_utc: datetime | None = None) -> str:
    """Ej: brief_2026-10-19_ny.html"""
    snap = session_snapshot(now_utc)
    return f"{prefix}_{snap['date']:%Y-%m-%d}_{snap['slug']}.{ext.lstrip('.')}"
