from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.jobs import run_all

app = Celery("collectflow", broker=get_settings().redis_url)
app.conf.update(
    task_ignore_result=True,
    timezone="Asia/Kolkata",
    beat_schedule={"hourly-maintenance": {"task": "maintenance", "schedule": crontab(minute=5)}},
)


@app.task(name="maintenance")
def maintenance() -> None:
    with SessionLocal() as db:
        run_all(db)
