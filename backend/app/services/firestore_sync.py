from __future__ import annotations

from datetime import date, datetime
from enum import Enum

from sqlalchemy.inspection import inspect


def model_to_firestore_doc(obj) -> dict:
    result = {}
    try:
        state = inspect(obj)
        columns = state.mapper.column_attrs
    except Exception:
        columns = []
    for column in columns:
        key = column.key
        value = getattr(obj, key, None)
        if isinstance(value, (date, datetime)):
            value = value.isoformat()
        elif isinstance(value, Enum):
            value = value.value
        result[key] = value
    return result

