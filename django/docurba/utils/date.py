from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from django.utils import timezone


def end_of_day(value: date, tz=ZoneInfo | None) -> datetime:
    return datetime.combine(
        value, time.max, tzinfo=tz or timezone.get_default_timezone()
    )
