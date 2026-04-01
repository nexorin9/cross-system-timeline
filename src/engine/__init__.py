"""
对齐引擎模块 - Alignment Engine Module

提供跨系统事件时间窗口对齐功能
"""

from src.engine.aligner import (
    AlignmentResult,
    MatchedPair,
    TimeWindowAligner,
)
from src.engine.anomaly import (
    Anomaly,
    AnomalyDetector,
    AnomalyType,
)
from src.engine.report import (
    ReportConfig,
    ReportGenerator,
)

__all__ = [
    "AlignmentResult",
    "MatchedPair",
    "TimeWindowAligner",
    "Anomaly",
    "AnomalyDetector",
    "AnomalyType",
    "ReportConfig",
    "ReportGenerator",
]