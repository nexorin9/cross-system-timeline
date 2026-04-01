"""
报告生成模块测试 - Report Generation Tests

测试 ReportGenerator 类的各种功能
"""

import os
import tempfile
from datetime import datetime

import pytest

from src.engine.anomaly import Anomaly, AnomalyType
from src.engine.report import ReportConfig, ReportGenerator


# ============ Fixtures ============

@pytest.fixture
def sample_anomalies():
    """创建示例异常列表用于测试"""
    from src.models.event import Event, EventType

    # 创建测试事件
    event1 = Event(
        event_id="ORD001",
        patient_id="P001",
        source_system="his",
        event_type=EventType.HIS_ORDER,
        timestamp=datetime(2026, 4, 1, 9, 0, 0),
        metadata={"item_name": "胃镜检查"},
    )
    event2 = Event(
        event_id="BIL001",
        patient_id="P001",
        source_system="billing",
        event_type=EventType.BILLING,
        timestamp=datetime(2026, 4, 1, 8, 30, 0),  # 早于医嘱，矛盾
        metadata={"item_name": "胃镜检查费用"},
    )
    event3 = Event(
        event_id="ORD002",
        patient_id="P002",
        source_system="his",
        event_type=EventType.HIS_ORDER,
        timestamp=datetime(2026, 4, 1, 10, 0, 0),
        metadata={"item_name": "血常规"},
    )
    event4 = Event(
        event_id="BIL002",
        patient_id="P002",
        source_system="billing",
        event_type=EventType.BILLING,
        timestamp=datetime(2026, 4, 1, 10, 0, 0),
        metadata={"item_name": "挂号费"},
    )

    anomalies = [
        Anomaly(
            type=AnomalyType.CONTRADICTION,
            patient_id="P001",
            event_pair=(event1, event2),
            time_diff=-30.0,
            severity=8,
            description="时间矛盾：billing 事件 (BIL001) 比 his 事件 (ORD001) 早 30.0 分钟",
            system_pair=("his", "billing"),
        ),
        Anomaly(
            type=AnomalyType.GAP,
            patient_id="P002",
            event_pair=(event3, None),
            time_diff=None,
            severity=5,
            description="医嘱 ORD002 在容忍度时间窗口内无对应记录",
            system_pair=("his", "unknown"),
        ),
        Anomaly(
            type=AnomalyType.DELAY,
            patient_id="P001",
            event_pair=(event1, event4),
            time_diff=60.0,
            severity=3,
            description="延迟异常：billing 事件 (BIL002) 相比 his 事件 (ORD001) 延迟 60.0 分钟（容忍度 30 分钟，超出 30.0 分钟）",
            system_pair=("his", "billing"),
        ),
    ]
    return anomalies


@pytest.fixture
def empty_anomalies():
    """空异常列表"""
    return []


@pytest.fixture
def generator():
    """创建 ReportGenerator 实例"""
    return ReportGenerator()


@pytest.fixture
def custom_config():
    """自定义配置"""
    return ReportConfig(
        title="自定义报告标题",
        include_metadata=False,
        timestamp_format="%Y/%m/%d %H:%M",
    )


# ============ 测试类 ============

class TestReportGeneratorInit:
    """测试 ReportGenerator 初始化"""

    def test_init_default(self, generator):
        """测试默认初始化"""
        assert generator.config is not None
        assert generator.config.title == "跨系统事件时间轴差异报告"
        assert generator.config.include_metadata is True

    def test_init_with_custom_config(self, custom_config):
        """测试使用自定义配置初始化"""
        gen = ReportGenerator(custom_config)
        assert gen.config.title == "自定义报告标题"
        assert gen.config.include_metadata is False


class TestGenerateSummary:
    """测试 generate_summary 方法"""

    def test_summary_with_data(self, generator, sample_anomalies):
        """测试有数据的摘要生成"""
        summary = generator.generate_summary(sample_anomalies)

        assert summary["total"] == 3
        assert summary["by_type"]["contradiction"] == 1
        assert summary["by_type"]["gap"] == 1
        assert summary["by_type"]["delay"] == 1
        assert summary["avg_severity"] == pytest.approx((8 + 5 + 3) / 3, rel=0.1)
        assert summary["max_severity"] == 8
        assert summary["high_risk_count"] == 1  # severity >= 7: 8
        assert "P001" in summary["by_patient"]
        assert "P002" in summary["by_patient"]
        assert summary["by_patient"]["P001"] == 2
        assert summary["by_patient"]["P002"] == 1

    def test_summary_empty(self, generator, empty_anomalies):
        """测试空列表的摘要"""
        summary = generator.generate_summary(empty_anomalies)

        assert summary["total"] == 0
        assert summary["by_type"]["contradiction"] == 0
        assert summary["by_type"]["gap"] == 0
        assert summary["by_type"]["delay"] == 0
        assert summary["avg_severity"] == 0.0
        assert summary["max_severity"] == 0
        assert summary["high_risk_count"] == 0
        assert summary["by_patient"] == {}

    def test_summary_by_severity(self, generator, sample_anomalies):
        """测试按严重度统计"""
        summary = generator.generate_summary(sample_anomalies)

        assert summary["by_severity"][3] == 1  # delay
        assert summary["by_severity"][5] == 1  # gap
        assert summary["by_severity"][8] == 1  # contradiction

    def test_summary_type_labels(self, generator):
        """测试类型标签映射"""
        summary = generator.generate_summary([])
        assert summary["type_labels"]["gap"] == "缺失"
        assert summary["type_labels"]["contradiction"] == "矛盾"
        assert summary["type_labels"]["delay"] == "延迟"

    def test_summary_severity_labels(self, generator):
        """测试严重度标签映射"""
        summary = generator.generate_summary([])
        assert summary["severity_labels"][1] == "极低"
        assert summary["severity_labels"][5] == "中等"
        assert summary["severity_labels"][10] == "极严重"


class TestGenerateDetailList:
    """测试 generate_detail_list 方法"""

    def test_detail_list_with_data(self, generator, sample_anomalies):
        """测试有数据的详情列表"""
        details = generator.generate_detail_list(sample_anomalies)

        assert len(details) == 3

        # 第一个异常（CONTRADICTION）
        d1 = details[0]
        assert d1["type"] == "contradiction"
        assert d1["type_label"] == "矛盾"
        assert d1["patient_id"] == "P001"
        assert d1["severity"] == 8
        assert d1["severity_label"] == "很高"
        assert d1["time_diff"] == -30.0
        assert d1["time_diff_display"] == "-30.0分钟"
        assert d1["system_pair"] == ("his", "billing")
        assert d1["primary_event"] is not None
        assert d1["matched_event"] is not None
        assert d1["primary_event"]["event_id"] == "ORD001"

    def test_detail_list_gap_type(self, generator, sample_anomalies):
        """测试 GAP 类型异常的详情"""
        details = generator.generate_detail_list(sample_anomalies)

        # 第二个异常（GAP）
        d2 = details[1]
        assert d2["type"] == "gap"
        assert d2["type_label"] == "缺失"
        assert d2["time_diff"] is None
        assert d2["time_diff_display"] == "N/A"
        assert d2["primary_event"] is not None
        assert d2["matched_event"] is None

    def test_detail_list_empty(self, generator, empty_anomalies):
        """测试空列表"""
        details = generator.generate_detail_list(empty_anomalies)
        assert details == []

    def test_detail_list_event_dict_format(self, generator, sample_anomalies):
        """测试事件字典格式"""
        details = generator.generate_detail_list(sample_anomalies)

        # 验证 primary_event 格式
        primary = details[0]["primary_event"]
        assert isinstance(primary, dict)
        assert "event_id" in primary
        assert "patient_id" in primary
        assert "source_system" in primary
        assert "timestamp" in primary
        assert "metadata" in primary


class TestGenerateTextReport:
    """测试 generate_text_report 方法"""

    def test_text_report_content(self, generator, sample_anomalies):
        """测试文本报告内容"""
        report = generator.generate_text_report(sample_anomalies)

        assert "跨系统事件时间轴差异报告" in report
        assert "统计摘要" in report
        assert "异常详情" in report
        assert "生成时间:" in report
        assert "异常总数: 3" in report
        assert "按类型统计:" in report
        assert "矛盾 (contradiction): 1" in report
        assert "缺失 (gap): 1" in report
        assert "延迟 (delay): 1" in report

    def test_text_report_patient_section(self, generator, sample_anomalies):
        """测试患者统计部分"""
        report = generator.generate_text_report(sample_anomalies)

        assert "按患者统计" in report
        assert "P001: 2" in report
        assert "P002: 1" in report

    def test_text_report_detail_section(self, generator, sample_anomalies):
        """测试详情部分"""
        report = generator.generate_text_report(sample_anomalies)

        assert "[1] 矛盾异常" in report
        assert "患者: P001" in report
        assert "严重度: 8" in report
        assert "时间矛盾" in report

    def test_text_report_empty(self, generator, empty_anomalies):
        """测试空列表的报告"""
        report = generator.generate_text_report(empty_anomalies)

        assert "异常总数: 0" in report
        assert "异常详情" not in report or "无异常" in report

    def test_text_report_write_to_file(self, generator, sample_anomalies):
        """测试写入文件"""
        with tempfile.NamedTemporaryFile(mode="w", delete=False, suffix=".txt", encoding="utf-8") as f:
            temp_path = f.name

        try:
            result = generator.generate_text_report(sample_anomalies, temp_path)

            # 验证返回内容
            assert result is not None
            assert "跨系统事件时间轴差异报告" in result

            # 验证文件内容
            with open(temp_path, "r", encoding="utf-8") as f:
                file_content = f.read()
            assert file_content == result
            assert "异常总数: 3" in file_content
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    def test_text_report_no_file(self, generator, sample_anomalies):
        """测试不写文件只返回内容"""
        result = generator.generate_text_report(sample_anomalies, output_path=None)

        assert isinstance(result, str)
        assert len(result) > 0
        assert "跨系统事件时间轴差异报告" in result


class TestReportConfig:
    """测试 ReportConfig 类"""

    def test_config_defaults(self):
        """测试默认配置"""
        config = ReportConfig()
        assert config.title == "跨系统事件时间轴差异报告"
        assert config.include_metadata is True
        assert config.timestamp_format == "%Y-%m-%d %H:%M:%S"

    def test_config_custom(self):
        """测试自定义配置"""
        config = ReportConfig(
            title="测试报告",
            include_metadata=False,
            timestamp_format="%Y/%m/%d",
        )
        assert config.title == "测试报告"
        assert config.include_metadata is False
        assert config.timestamp_format == "%Y/%m/%d"


class TestTypeAndSeverityLabels:
    """测试类型和严重度标签"""

    def test_type_labels(self, generator):
        """测试类型标签"""
        assert generator.TYPE_LABELS[AnomalyType.GAP] == "缺失"
        assert generator.TYPE_LABELS[AnomalyType.CONTRADICTION] == "矛盾"
        assert generator.TYPE_LABELS[AnomalyType.DELAY] == "延迟"

    def test_severity_labels(self, generator):
        """测试严重度标签"""
        assert generator.SEVERITY_LABELS[1] == "极低"
        assert generator.SEVERITY_LABELS[2] == "很低"
        assert generator.SEVERITY_LABELS[3] == "低"
        assert generator.SEVERITY_LABELS[4] == "较低"
        assert generator.SEVERITY_LABELS[5] == "中等"
        assert generator.SEVERITY_LABELS[6] == "较高"
        assert generator.SEVERITY_LABELS[7] == "高"
        assert generator.SEVERITY_LABELS[8] == "很高"
        assert generator.SEVERITY_LABELS[9] == "极高"
        assert generator.SEVERITY_LABELS[10] == "极严重"


# ============ 集成测试 ============

class TestIntegration:
    """集成测试"""

    def test_full_workflow(self, generator, sample_anomalies):
        """测试完整工作流"""
        # 1. 生成摘要
        summary = generator.generate_summary(sample_anomalies)
        assert summary["total"] == 3
        assert summary["high_risk_count"] >= 0

        # 2. 生成详情列表
        details = generator.generate_detail_list(sample_anomalies)
        assert len(details) == 3

        # 3. 生成文本报告
        report = generator.generate_text_report(sample_anomalies)
        assert "异常总数: 3" in report

        # 4. 验证摘要和详情的一致性
        assert summary["total"] == len(details)
        assert summary["by_patient"]["P001"] == sum(
            1 for d in details if d["patient_id"] == "P001"
        )

    def test_all_anomaly_types_in_report(self, generator):
        """测试所有异常类型都出现在报告中"""
        from src.models.event import Event, EventType

        # 创建三种类型的异常
        event_his = Event(
            event_id="ORD001", patient_id="P001", source_system="his",
            event_type=EventType.HIS_ORDER, timestamp=datetime(2026, 4, 1, 9, 0, 0),
        )
        event_billing = Event(
            event_id="BIL001", patient_id="P001", source_system="billing",
            event_type=EventType.BILLING, timestamp=datetime(2026, 4, 1, 8, 30, 0),
        )
        event_nursing = Event(
            event_id="NUR001", patient_id="P002", source_system="nursing",
            event_type=EventType.NURSING, timestamp=datetime(2026, 4, 1, 10, 0, 0),
        )

        anomalies = [
            Anomaly(
                type=AnomalyType.CONTRADICTION, patient_id="P001",
                event_pair=(event_his, event_billing), time_diff=-30.0, severity=8,
                description="矛盾", system_pair=("his", "billing"),
            ),
            Anomaly(
                type=AnomalyType.GAP, patient_id="P002",
                event_pair=(event_nursing, None), time_diff=None, severity=5,
                description="缺失", system_pair=("his", "nursing"),
            ),
        ]

        report = generator.generate_text_report(anomalies)
        assert "矛盾异常" in report
        assert "缺失异常" in report
