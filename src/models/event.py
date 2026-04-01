"""
事件数据模型 - Unified Event Model

定义跨系统事件的标准格式，所有数据源（HIS、计费、护理、检验）最终都转换为标准事件格式
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, Optional


class EventType(Enum):
    """事件类型枚举 - 对应各数据源系统"""
    HIS_ORDER = "his_order"      # HIS 医嘱
    BILLING = "billing"         # 计费记录
    NURSING = "nursing"         # 护理记录
    LAB = "lab"                 # 检验结果


@dataclass
class Event:
    """
    统一事件模型 - Standard Event Format

    所有数据源（医嘱、计费、护理、检验）最终都转换为标准事件格式，
    便于后续按患者ID和时间窗口进行跨系统对齐分析。

    Attributes:
        event_id: 事件唯一标识符
        patient_id: 患者ID
        source_system: 事件来源系统 (his/billing/nursing/lab)
        event_type: 事件类型枚举
        timestamp: 事件发生时间
        metadata: 事件附加元数据（包含原始记录的完整信息）
    """
    event_id: str
    patient_id: str
    source_system: str
    event_type: EventType
    timestamp: datetime
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """
        将事件转换为字典格式

        Returns:
            Dict containing all event fields (timestamp as ISO format string)
        """
        return {
            "event_id": self.event_id,
            "patient_id": self.patient_id,
            "source_system": self.source_system,
            "event_type": self.event_type.value,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Event":
        """
        从字典创建事件对象

        Args:
            data: 包含事件数据的字典

        Returns:
            Event 实例
        """
        timestamp = data.get("timestamp")
        if isinstance(timestamp, str):
            timestamp = datetime.fromisoformat(timestamp)

        event_type = data.get("event_type")
        if isinstance(event_type, str):
            event_type = EventType(event_type)

        return cls(
            event_id=data["event_id"],
            patient_id=data["patient_id"],
            source_system=data["source_system"],
            event_type=event_type,
            timestamp=timestamp,
            metadata=data.get("metadata", {}),
        )

    def __repr__(self) -> str:
        return (
            f"Event(event_id={self.event_id!r}, patient_id={self.patient_id!r}, "
            f"source_system={self.source_system!r}, event_type={self.event_type.value}, "
            f"timestamp={self.timestamp.isoformat() if self.timestamp else None})"
        )


def to_event(
    source_system: str,
    event_type: EventType,
    event_id: str,
    patient_id: str,
    timestamp: datetime,
    **kwargs
) -> Event:
    """
    创建标准事件的便捷工厂函数

    Args:
        source_system: 事件来源系统 (his/billing/nursing/lab)
        event_type: 事件类型枚举
        event_id: 事件唯一标识符
        patient_id: 患者ID
        timestamp: 事件发生时间
        **kwargs: 额外的元数据字段

    Returns:
        Event 实例

    Example:
        >>> from datetime import datetime
        >>> event = to_event(
        ...     source_system="his",
        ...     event_type=EventType.HIS_ORDER,
        ...     event_id="ORD001",
        ...     patient_id="P001",
        ...     timestamp=datetime(2026, 4, 1, 9, 0, 0),
        ...     order_type="检查",
        ...     item_name="胃镜"
        ... )
    """
    return Event(
        event_id=event_id,
        patient_id=patient_id,
        source_system=source_system,
        event_type=event_type,
        timestamp=timestamp,
        metadata=kwargs,
    )