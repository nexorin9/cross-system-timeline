"""
计费记录数据加载器 - Billing Loader

从计费记录 CSV 文件加载数据，转换为标准事件列表
"""

import csv
from datetime import datetime, timezone
from typing import List, Optional
from pathlib import Path

from src.models.event import Event, EventType, to_event


class BillingLoader:
    """
    计费记录数据加载器

    读取计费记录 CSV 文件，将每条记录转换为标准 Event 格式。
    计费时间 (billing_time) 作为事件时间戳。
    """

    def __init__(self, filepath: str):
        self.filepath = Path(filepath)
        if not self.filepath.exists():
            raise FileNotFoundError(f"文件不存在: {filepath}")

    def _parse_datetime(self, dt_str: str) -> Optional[datetime]:
        """解析日期时间字符串"""
        if not dt_str or not dt_str.strip():
            return None

        dt_str = dt_str.strip()

        formats = [
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d %H:%M",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%dT%H:%M:%S.%f",
        ]

        for fmt in formats:
            try:
                dt = datetime.strptime(dt_str, fmt)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt
            except ValueError:
                continue

        try:
            dt = datetime.fromisoformat(dt_str)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except ValueError:
            pass

        return None

    def load(self, filepath: Optional[str] = None) -> List[Event]:
        """加载计费记录数据"""
        file_path = Path(filepath) if filepath else self.filepath

        if not file_path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")

        events: List[Event] = []

        with open(file_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)

            for row in reader:
                billing_time_str = row.get("billing_time", "").strip()
                billing_time = self._parse_datetime(billing_time_str)

                if billing_time is None:
                    continue

                billing_id = row.get("billing_id", "").strip()
                event_id = f"billing_{billing_id}"

                patient_id = row.get("patient_id", "").strip()

                metadata = {
                    "billing_id": billing_id,
                    "item_code": (row.get("item_code") or "").strip(),
                    "item_name": (row.get("item_name") or "").strip(),
                    "billing_time": billing_time_str,
                    "quantity": (row.get("quantity") or "").strip(),
                    "amount": (row.get("amount") or "").strip(),
                    "order_id": (row.get("order_id") or "").strip(),
                }

                event = to_event(
                    source_system="billing",
                    event_type=EventType.BILLING,
                    event_id=event_id,
                    patient_id=patient_id,
                    timestamp=billing_time,
                    **metadata
                )

                events.append(event)

        events.sort(key=lambda e: e.timestamp)
        return events