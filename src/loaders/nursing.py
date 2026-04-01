"""
护理记录数据加载器 - Nursing Records Loader

从护理记录 CSV 文件加载数据，转换为标准事件列表
"""

import csv
from datetime import datetime, timezone
from typing import List, Optional
from pathlib import Path

from src.models.event import Event, EventType, to_event


class NursingLoader:
    """
    护理记录数据加载器

    读取护理记录 CSV 文件，将每条记录转换为标准 Event 格式。
    护理评估时间 (assessment_time) 作为事件时间戳。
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
        """加载护理记录数据"""
        file_path = Path(filepath) if filepath else self.filepath

        if not file_path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")

        events: List[Event] = []

        with open(file_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)

            for row in reader:
                assessment_time_str = row.get("assessment_time", "").strip()
                assessment_time = self._parse_datetime(assessment_time_str)

                if assessment_time is None:
                    continue

                record_id = row.get("record_id", "").strip()
                event_id = f"nursing_{record_id}"

                metadata = {
                    "record_id": record_id,
                    "record_type": row.get("record_type", "").strip(),
                    "assessment_time": assessment_time_str,
                    "measure": row.get("measure", "").strip(),
                    "vital_signs": row.get("vital_signs", "").strip(),
                    "nurse_id": row.get("nurse_id", "").strip(),
                }

                event = to_event(
                    source_system="nursing",
                    event_type=EventType.NURSING,
                    event_id=event_id,
                    patient_id=row.get("patient_id", "").strip(),
                    timestamp=assessment_time,
                    **metadata
                )

                events.append(event)

        events.sort(key=lambda e: e.timestamp)
        return events

    def get_stats(self, filepath: Optional[str] = None) -> dict:
        """
        获取加载统计信息

        Args:
            filepath: 可选的 CSV 文件路径

        Returns:
            统计信息字典
        """
        file_path = Path(filepath) if filepath else self.filepath

        total = 0
        parse_errors = 0

        with open(file_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)

            for row in reader:
                total += 1
                if self._parse_datetime(row.get("assessment_time", "")) is None:
                    parse_errors += 1

        return {
            "total": total,
            "parse_errors": parse_errors,
        }