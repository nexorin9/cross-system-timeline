"""
HIS 医嘱数据加载器 - HIS Orders Loader

从 HIS 医嘱 CSV 文件加载数据，转换为标准事件列表
"""

import csv
from datetime import datetime, timezone
from typing import List, Optional
from pathlib import Path

from src.models.event import Event, EventType


class HisOrdersLoader:
    """
    HIS 医嘱数据加载器

    读取 HIS 医嘱 CSV 文件，将每条记录转换为标准 Event 格式。
    医嘱的执行时间 (exec_time) 作为事件时间戳。

    Attributes:
        filepath: CSV 文件路径
    """

    def __init__(self, filepath: str):
        """
        初始化加载器

        Args:
            filepath: HIS 医嘱 CSV 文件路径
        """
        self.filepath = Path(filepath)
        if not self.filepath.exists():
            raise FileNotFoundError(f"文件不存在: {filepath}")

    def _parse_datetime(self, dt_str: str) -> Optional[datetime]:
        """
        解析日期时间字符串

        支持多种格式:
        - %Y-%m-%d %H:%M:%S (标准格式)
        - %Y-%m-%d %H:%M (无秒)
        - ISO 格式

        Args:
            dt_str: 日期时间字符串

        Returns:
            datetime 对象 (带 UTC 时区)，解析失败返回 None
        """
        if not dt_str or not dt_str.strip():
            return None

        dt_str = dt_str.strip()

        # 尝试标准格式
        formats = [
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d %H:%M",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%dT%H:%M:%S.%f",
            "%Y-%m-%dT%H:%M:%S%z",
        ]

        for fmt in formats:
            try:
                dt = datetime.strptime(dt_str, fmt)
                # 统一转换为 UTC 时区
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt
            except ValueError:
                continue

        # 尝试 ISO 格式解析
        try:
            dt = datetime.fromisoformat(dt_str)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except ValueError:
            pass

        return None

    def _is_completed(self, status: str) -> bool:
        """
        判断医嘱是否已完成

        Args:
            status: 状态字符串

        Returns:
            是否已完成
        """
        if not status:
            return False
        return status.strip() in ("已完成", "已执行", "完成")

    def load(self, filepath: Optional[str] = None) -> List[Event]:
        """
        加载 HIS 医嘱数据

        读取 CSV 文件，只加载状态为"已完成"的医嘱记录，
        将每条记录转换为标准 Event 格式。

        Args:
            filepath: 可选的 CSV 文件路径，默认使用初始化时的路径

        Returns:
            Event 列表，按执行时间排序

        Raises:
            FileNotFoundError: 文件不存在
            ValueError: CSV 格式错误
        """
        file_path = Path(filepath) if filepath else self.filepath

        if not file_path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")

        events: List[Event] = []
        skipped_count = 0
        error_count = 0

        with open(file_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)

            for row in reader:
                # 状态筛选：只加载已完成的医嘱
                status = row.get("status", "").strip()
                if not self._is_completed(status):
                    skipped_count += 1
                    continue

                # 解析执行时间作为事件时间戳
                exec_time_str = row.get("exec_time", "").strip()
                exec_time = self._parse_datetime(exec_time_str)

                if exec_time is None:
                    error_count += 1
                    continue

                # 创建事件 ID
                order_id = row.get("order_id", "").strip()
                event_id = f"his_{order_id}"

                # 创建元数据，保留原始记录的所有字段
                patient_id = row.get("patient_id", "").strip()
                metadata = {
                    "patient_id": patient_id,
                    "order_id": order_id,
                    "order_type": row.get("order_type", "").strip(),
                    "item_name": row.get("item_name", "").strip(),
                    "dept": row.get("dept", "").strip(),
                    "open_time": row.get("open_time", "").strip(),
                    "exec_time": exec_time_str,
                    "status": status,
                }

                # 直接创建 Event 对象，保留 patient_id 在 metadata 中
                event = Event(
                    event_id=event_id,
                    patient_id=patient_id,
                    source_system="his",
                    event_type=EventType.HIS_ORDER,
                    timestamp=exec_time,
                    metadata=metadata
                )

                events.append(event)

        # 按时间排序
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
        completed = 0
        skipped = 0
        errors = 0

        with open(file_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)

            for row in reader:
                total += 1
                if self._is_completed(row.get("status", "")):
                    completed += 1
                else:
                    skipped += 1

                if self._parse_datetime(row.get("exec_time", "")) is None:
                    errors += 1

        return {
            "total": total,
            "completed": completed,
            "skipped": skipped,
            "parse_errors": errors,
        }