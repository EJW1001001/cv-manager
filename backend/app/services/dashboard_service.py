"""Dashboard aggregates, computed in Python from the full application list.

The dataset is one person's job search (tens to hundreds of rows), so loading every row
is simpler than per-KPI SQL and keeps PostgreSQL/SQLite behaviour identical.
"""

from collections import Counter
from typing import Any

from Database.queries import GET_ALL_APPLICATIONS


def get_dashboard_overview(db) -> dict[str, Any]:
    """Return the payload for ``DashboardOverview``.

    Applications without ``date_sent`` are excluded from the per-month chart only. The
    average response time uses applications that have both ``date_sent`` and
    ``date_closed``.
    """
    applications = db.fetch_all(GET_ALL_APPLICATIONS)

    months = {}
    for app in applications:
        date_sent = app.get("date_sent")
        if date_sent:
            key = (date_sent.year, date_sent.month)
            entry = months.setdefault(key, [date_sent.strftime("%b %Y"), 0])
            entry[1] += 1
    applications_per_month = [
        {"month": months[key][0], "count": months[key][1]} for key in sorted(months.keys())
    ]

    status_counts = Counter(app.get("status") or "Unknown" for app in applications)
    status_breakdown = [{"status": status, "count": count} for status, count in status_counts.items()]

    top_by_ats = sorted(
        applications,
        key=lambda app: (app.get("ats_score") or 0, app.get("interest_level") or 0),
        reverse=True,
    )[:5]
    top_by_keyword = sorted(
        applications, key=lambda app: app.get("keyword_match") or 0, reverse=True
    )[:5]

    pipeline = [
        {
            "id": app["id"],
            "company": app.get("company") or "",
            "ats_score": app.get("ats_score") or 0,
            "keyword_match": app.get("keyword_match") or 0,
            "interest_level": app.get("interest_level") or 0,
        }
        for app in applications
    ]

    return {
        "kpis": {
            "total_applications": len(applications),
            "avg_ats_score": _average(applications, "ats_score"),
            "avg_keyword_match": _average(applications, "keyword_match"),
            "avg_response_days": _average_response_days(applications),
        },
        "trends": {
            "applications_per_month": applications_per_month,
            "status_breakdown": status_breakdown,
        },
        "top_opportunities": {
            "by_ats": [_opportunity(app) for app in top_by_ats],
            "by_keyword_match": [_opportunity(app) for app in top_by_keyword],
        },
        "pipeline": pipeline,
    }


def _opportunity(app: dict[str, Any]) -> dict[str, Any]:
    return {
        "company": app.get("company") or "Unknown",
        "ats_score": app.get("ats_score") or 0,
        "keyword_match": app.get("keyword_match") or 0,
    }


def _average(applications: list[dict[str, Any]], field: str) -> float:
    """Mean of non-NULL values, rounded to one decimal; ``0.0`` when there are none."""
    values = [app.get(field) for app in applications if app.get(field) is not None]
    if not values:
        return 0.0
    return round(sum(values) / len(values), 1)


def _average_response_days(applications: list[dict[str, Any]]) -> float:
    values = []
    for app in applications:
        date_sent = app.get("date_sent")
        date_closed = app.get("date_closed")
        if date_sent and date_closed:
            values.append((date_closed - date_sent).days)
    if not values:
        return 0.0
    return round(sum(values) / len(values), 1)
