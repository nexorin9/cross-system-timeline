"""
集成测试 - Integration Tests

验证完整数据流：加载4个数据源 → 对齐引擎 → 异常检测 → 报告生成

测试场景：
1. 全量数据测试（使用 data/ 目录下的示例数据）
2. 空数据边界测试
3. 单患者数据测试
4. 多患者数据测试
5. CLI --format html 输出测试
"""

import json
import os
import tempfile
from pathlib import Path
from datetime import datetime, timedelta

import pytest

from src.config import Config, WindowConfig
from src.engine import TimeWindowAligner, AnomalyDetector, ReportGenerator
from src.engine.anomaly import AnomalyType
from src.loaders import LoaderRegistry


# 测试数据路径
DATA_DIR = Path(__file__).parent.parent / "data"


class TestIntegrationFullData:
    """全量数据集成测试"""

    def test_load_all_data_sources(self):
        """测试加载所有4个数据源"""
        registry = LoaderRegistry(str(DATA_DIR))
        events_by_source = registry.load_all()

        # 验证4个数据源都加载成功
        assert "his_orders" in events_by_source, "HIS医嘱数据未加载"
        assert "billing" in events_by_source, "计费记录未加载"
        assert "nursing_records" in events_by_source, "护理记录未加载"
        assert "lab_results" in events_by_source, "检验结果未加载"

        # 验证每个数据源都有事件
        assert len(events_by_source["his_orders"]) > 0, "HIS医嘱数据为空"
        assert len(events_by_source["billing"]) > 0, "计费记录为空"
        assert len(events_by_source["nursing_records"]) > 0, "护理记录为空"
        assert len(events_by_source["lab_results"]) > 0, "检验结果为空"

    def test_full_pipeline(self):
        """测试完整流程：加载 → 对齐 → 异常检测 → 报告生成"""
        # Step 1: 加载数据
        registry = LoaderRegistry(str(DATA_DIR))
        events_by_source = registry.load_all()

        # Step 2: 对齐引擎
        config = Config()
        aligner = TimeWindowAligner(config)
        alignment_result = aligner.align(events_by_source)

        assert alignment_result is not None, "对齐结果不应为None"
        assert alignment_result.total_patients > 0, "应有患者数据"

        # Step 3: 异常检测
        detector = AnomalyDetector(config)
        anomalies = detector.detect(alignment_result)

        assert isinstance(anomalies, list), "异常列表应为list类型"

        # Step 4: 报告生成
        generator = ReportGenerator()
        summary = generator.generate_summary(anomalies)
        details = generator.generate_detail_list(anomalies)

        assert "total" in summary, "摘要应包含total字段"
        assert summary["total"] == len(anomalies), "摘要总数应与异常列表长度一致"
        assert len(details) == len(anomalies), "详情列表应与异常列表长度一致"

    def test_anomaly_types_present(self):
        """验证输出包含预期的异常类型"""
        registry = LoaderRegistry(str(DATA_DIR))
        events_by_source = registry.load_all()

        config = Config()
        aligner = TimeWindowAligner(config)
        alignment_result = aligner.align(events_by_source)

        detector = AnomalyDetector(config)
        anomalies = detector.detect(alignment_result)

        # 统计各类型异常数量
        type_counts = {t.value: 0 for t in AnomalyType}
        for a in anomalies:
            type_counts[a.type.value] += 1

        # 验证至少有GAP或CONTRADICTION类型异常（根据示例数据设计）
        total_anomalies = sum(type_counts.values())
        assert total_anomalies > 0, "应根据示例数据检测到异常"

        # 打印异常类型分布（用于调试）
        print(f"\n异常类型分布: {type_counts}")

    def test_anomaly_severity_order(self):
        """验证异常按严重度降序排列"""
        registry = LoaderRegistry(str(DATA_DIR))
        events_by_source = registry.load_all()

        config = Config()
        aligner = TimeWindowAligner(config)
        alignment_result = aligner.align(events_by_source)

        detector = AnomalyDetector(config)
        anomalies = detector.detect(alignment_result)

        # 验证严重度降序
        for i in range(len(anomalies) - 1):
            assert anomalies[i].severity >= anomalies[i + 1].severity, \
                f"异常应按严重度降序排列: {anomalies[i].severity} < {anomalies[i + 1].severity}"


class TestIntegrationEmptyData:
    """空数据边界测试"""

    def test_empty_data_directory(self):
        """测试空数据目录"""
        with tempfile.TemporaryDirectory() as tmpdir:
            registry = LoaderRegistry(tmpdir)
            events_by_source = registry.load_all()

            assert events_by_source == {}, "空目录应返回空字典"

    def test_empty_events_dict(self):
        """测试空事件字典"""
        config = Config()
        aligner = TimeWindowAligner(config)
        alignment_result = aligner.align({})

        assert alignment_result.total_patients == 0, "空数据的患者数应为0"

        detector = AnomalyDetector(config)
        anomalies = detector.detect(alignment_result)

        assert anomalies == [], "空数据应返回空异常列表"

    def test_empty_anomaly_report(self):
        """测试空异常的报告生成"""
        generator = ReportGenerator()
        summary = generator.generate_summary([])

        assert summary["total"] == 0, "空异常的总数应为0"
        assert summary["avg_severity"] == 0.0, "空异常的平均严重度应为0"
        assert all(v == 0 for v in summary["by_type"].values()), "各类型计数应为0"


class TestIntegrationSinglePatient:
    """单患者数据测试"""

    def test_single_patient_pipeline(self):
        """测试单患者数据流"""
        from src.models.event import Event, EventType
        from datetime import datetime

        # 构造单患者数据
        base_time = datetime(2026, 4, 1, 10, 0, 0)

        events_by_source = {
            "his": [
                Event(
                    event_id="ORD001",
                    patient_id="P001",
                    source_system="his",
                    event_type=EventType.HIS_ORDER,
                    timestamp=base_time,
                    metadata={"item_name": "血常规"}
                ),
            ],
            "billing": [
                Event(
                    event_id="BIL001",
                    patient_id="P001",
                    source_system="billing",
                    event_type=EventType.BILLING,
                    timestamp=base_time + timedelta(minutes=10),
                    metadata={"item_name": "血常规检查费"}
                ),
            ],
        }

        config = Config()
        aligner = TimeWindowAligner(config)
        alignment_result = aligner.align(events_by_source)

        assert alignment_result.total_patients == 1, "患者数应为1"
        assert len(alignment_result.matched_pairs) > 0, "应有匹配对"

        detector = AnomalyDetector(config)
        anomalies = detector.detect(alignment_result)

        # 单患者正常数据不应有异常
        contradiction_anomalies = [a for a in anomalies if a.type == AnomalyType.CONTRADICTION]
        assert len(contradiction_anomalies) == 0, "正常时间顺序不应有矛盾异常"

    def test_single_patient_with_contradiction(self):
        """测试单患者矛盾检测"""
        from src.models.event import Event, EventType
        from datetime import datetime

        base_time = datetime(2026, 4, 1, 10, 0, 0)

        events_by_source = {
            "his": [
                Event(
                    event_id="ORD001",
                    patient_id="P001",
                    source_system="his",
                    event_type=EventType.HIS_ORDER,
                    timestamp=base_time,
                    metadata={"item_name": "胃镜检查"}
                ),
            ],
            "billing": [
                Event(
                    event_id="BIL001",
                    patient_id="P001",
                    source_system="billing",
                    event_type=EventType.BILLING,
                    timestamp=base_time - timedelta(minutes=10),  # 早于医嘱时间
                    metadata={"item_name": "胃镜检查费"}
                ),
            ],
        }

        config = Config()
        aligner = TimeWindowAligner(config)
        alignment_result = aligner.align(events_by_source)

        detector = AnomalyDetector(config)
        anomalies = detector.detect(alignment_result)

        # 应该有矛盾异常
        contradiction_anomalies = [a for a in anomalies if a.type == AnomalyType.CONTRADICTION]
        assert len(contradiction_anomalies) > 0, "应检测到矛盾异常"
        assert contradiction_anomalies[0].severity >= 7, "矛盾异常严重度应>=7"


class TestIntegrationMultiPatient:
    """多患者数据测试"""

    def test_multiple_patients(self):
        """测试多患者数据对齐"""
        from src.models.event import Event, EventType
        from datetime import datetime

        base_time = datetime(2026, 4, 1, 10, 0, 0)

        # 构造多患者数据
        events_by_source = {
            "his": [
                Event(
                    event_id="ORD001",
                    patient_id="P001",
                    source_system="his",
                    event_type=EventType.HIS_ORDER,
                    timestamp=base_time,
                    metadata={}
                ),
                Event(
                    event_id="ORD002",
                    patient_id="P002",
                    source_system="his",
                    event_type=EventType.HIS_ORDER,
                    timestamp=base_time + timedelta(hours=1),
                    metadata={}
                ),
                Event(
                    event_id="ORD003",
                    patient_id="P003",
                    source_system="his",
                    event_type=EventType.HIS_ORDER,
                    timestamp=base_time + timedelta(hours=2),
                    metadata={}
                ),
            ],
            "billing": [
                Event(
                    event_id="BIL001",
                    patient_id="P001",
                    source_system="billing",
                    event_type=EventType.BILLING,
                    timestamp=base_time + timedelta(minutes=5),
                    metadata={}
                ),
                # P002 没有计费记录 - 应该产生GAP
                Event(
                    event_id="BIL003",
                    patient_id="P003",
                    source_system="billing",
                    event_type=EventType.BILLING,
                    timestamp=base_time + timedelta(hours=2, minutes=10),
                    metadata={}
                ),
            ],
        }

        config = Config()
        aligner = TimeWindowAligner(config)
        alignment_result = aligner.align(events_by_source)

        assert alignment_result.total_patients == 3, "应有3个患者"

        detector = AnomalyDetector(config)
        anomalies = detector.detect(alignment_result)

        # 应该有GAP异常
        gap_anomalies = [a for a in anomalies if a.type == AnomalyType.GAP]
        assert len(gap_anomalies) > 0, "应检测到GAP异常"

    def test_patient_isolation(self):
        """测试患者之间的事件隔离（不应跨患者匹配）"""
        from src.models.event import Event, EventType
        from datetime import datetime

        base_time = datetime(2026, 4, 1, 10, 0, 0)

        events_by_source = {
            "his": [
                Event(
                    event_id="ORD_P1",
                    patient_id="P001",
                    source_system="his",
                    event_type=EventType.HIS_ORDER,
                    timestamp=base_time,
                    metadata={}
                ),
                Event(
                    event_id="ORD_P2",
                    patient_id="P002",
                    source_system="his",
                    event_type=EventType.HIS_ORDER,
                    timestamp=base_time + timedelta(hours=1),
                    metadata={}
                ),
            ],
            "billing": [
                # P001的计费在错误的时间（P002应该的时间）
                Event(
                    event_id="BIL_P1",
                    patient_id="P001",
                    source_system="billing",
                    event_type=EventType.BILLING,
                    timestamp=base_time + timedelta(hours=1),  # 和P002的医嘱时间一致
                    metadata={}
                ),
            ],
        }

        config = Config()
        aligner = TimeWindowAligner(config)
        alignment_result = aligner.align(events_by_source)

        # P001的billing在+60min，而P001的HIS在+0min，时间差60分钟 > 容忍度30分钟，所以P001不应该有匹配
        p1_pairs = [p for p in alignment_result.matched_pairs
                    if p.primary_event.patient_id == "P001"]
        assert len(p1_pairs) == 0, "P001不应有匹配对（时间差60分钟超过容忍度30分钟）"

        # P002没有计费记录，应该产生GAP异常
        detector = AnomalyDetector(config)
        anomalies = detector.detect(alignment_result)
        gap_anomalies = [a for a in anomalies if a.type == AnomalyType.GAP and a.patient_id == "P002"]
        assert len(gap_anomalies) > 0, "P002没有计费应产生GAP异常"


class TestIntegrationCLIOutput:
    """CLI 输出格式测试"""

    def test_html_output_generation(self):
        """测试 HTML 报告生成"""
        registry = LoaderRegistry(str(DATA_DIR))
        events_by_source = registry.load_all()

        config = Config()
        aligner = TimeWindowAligner(config)
        alignment_result = aligner.align(events_by_source)

        detector = AnomalyDetector(config)
        anomalies = detector.detect(alignment_result)

        # 生成HTML内容（模拟CLI的output_html函数）
        from io import StringIO
        import html

        lines = []
        lines.append("<!DOCTYPE html>")
        lines.append("<html><head><meta charset='utf-8'><title>差异报告</title>")
        lines.append("<style>")
        lines.append("body { font-family: Arial, sans-serif; margin: 20px; }")
        lines.append("table { border-collapse: collapse; width: 100%; }")
        lines.append("th, td { border: 1px solid #ddd; padding: 8px; text-align: left; }")
        lines.append("th { background-color: #4CAF50; color: white; }")
        lines.append("</style></head><body>")
        lines.append("<h1>跨系统事件时间轴差异报告</h1>")

        # 统计摘要
        generator = ReportGenerator()
        summary = generator.generate_summary(anomalies)

        lines.append(f"<p>异常总数: {summary['total']}</p>")
        lines.append(f"<p>高风险异常 (严重度≥7): {summary['high_risk_count']}</p>")
        lines.append(f"<p>平均严重度: {summary['avg_severity']}</p>")

        # 异常详情表格
        lines.append("<h2>异常详情</h2>")
        lines.append("<table>")
        lines.append("<tr><th>类型</th><th>患者</th><th>严重度</th><th>描述</th></tr>")

        for a in anomalies[:10]:  # 只显示前10条
            primary, matched = a.event_pair
            desc = html.escape(a.description)
            lines.append(f"<tr><td>{a.type.value}</td><td>{a.patient_id}</td>"
                         f"<td>{a.severity}</td><td>{desc}</td></tr>")

        lines.append("</table>")
        lines.append("</body></html>")

        html_content = "\n".join(lines)

        # 验证HTML结构
        assert "<!DOCTYPE html>" in html_content
        assert "<html>" in html_content
        assert "差异报告" in html_content
        assert "<table>" in html_content
        assert str(summary["total"]) in html_content

    def test_csv_output_generation(self):
        """测试 CSV 报告生成"""
        registry = LoaderRegistry(str(DATA_DIR))
        events_by_source = registry.load_all()

        config = Config()
        aligner = TimeWindowAligner(config)
        alignment_result = aligner.align(events_by_source)

        detector = AnomalyDetector(config)
        anomalies = detector.detect(alignment_result)

        # 生成CSV内容（模拟CLI的output_csv函数）
        from io import StringIO
        import csv

        output = StringIO()
        writer = csv.writer(output)

        # 写入表头
        writer.writerow([
            "type", "type_label", "patient_id", "severity", "severity_label",
            "time_diff_minutes", "description", "system_pair",
            "primary_event_id", "primary_event_time",
            "matched_event_id", "matched_event_time"
        ])

        # 写入数据
        for a in anomalies:
            primary, matched = a.event_pair
            writer.writerow([
                a.type.value,
                a.type.value,  # label
                a.patient_id,
                a.severity,
                a.severity,
                a.time_diff if a.time_diff else "",
                a.description,
                f"{a.system_pair[0]}->{a.system_pair[1]}",
                primary.event_id if primary else "",
                primary.timestamp.isoformat() if primary and primary.timestamp else "",
                matched.event_id if matched else "",
                matched.timestamp.isoformat() if matched and matched.timestamp else "",
            ])

        csv_content = output.getvalue()

        # 验证CSV结构
        lines = csv_content.strip().split("\n")
        assert len(lines) > 1, "CSV应有数据行"
        assert "type,type_label,patient_id" in lines[0], "CSV表头应包含type等字段"

    def test_json_output_generation(self):
        """测试 JSON 报告生成"""
        registry = LoaderRegistry(str(DATA_DIR))
        events_by_source = registry.load_all()

        config = Config()
        aligner = TimeWindowAligner(config)
        alignment_result = aligner.align(events_by_source)

        detector = AnomalyDetector(config)
        anomalies = detector.detect(alignment_result)

        generator = ReportGenerator()
        summary = generator.generate_summary(anomalies)
        details = generator.generate_detail_list(anomalies)

        json_output = {
            "summary": summary,
            "anomalies": details,
        }

        json_str = json.dumps(json_output, ensure_ascii=False, indent=2)

        # 验证JSON结构
        parsed = json.loads(json_str)
        assert "summary" in parsed
        assert "anomalies" in parsed
        assert parsed["summary"]["total"] == len(parsed["anomalies"])


class TestIntegrationEdgeCases:
    """边界情况测试"""

    def test_contradiction_at_boundary(self):
        """测试恰好在容忍度边界的矛盾"""
        from src.models.event import Event, EventType
        from datetime import datetime

        base_time = datetime(2026, 4, 1, 10, 0, 0)

        events_by_source = {
            "his": [
                Event(
                    event_id="ORD001",
                    patient_id="P001",
                    source_system="his",
                    event_type=EventType.HIS_ORDER,
                    timestamp=base_time,
                    metadata={}
                ),
            ],
            "billing": [
                Event(
                    event_id="BIL001",
                    patient_id="P001",
                    source_system="billing",
                    event_type=EventType.BILLING,
                    timestamp=base_time - timedelta(minutes=1),  # 恰好-1分钟
                    metadata={}
                ),
            ],
        }

        config = Config()
        aligner = TimeWindowAligner(config)
        alignment_result = aligner.align(events_by_source)

        detector = AnomalyDetector(config)
        anomalies = detector.detect(alignment_result)

        # -1分钟仍然是负数，应该被检测为CONTRADICTION
        contradiction_anomalies = [a for a in anomalies if a.type == AnomalyType.CONTRADICTION]
        assert len(contradiction_anomalies) > 0, "负时间差应被检测为矛盾"

    def test_mixed_anomaly_types(self):
        """测试混合异常类型"""
        from src.models.event import Event, EventType
        from datetime import datetime

        base_time = datetime(2026, 4, 1, 10, 0, 0)

        # 构造包含多种异常的数据：
        # - ORD001 (0min) -> BIL001 (5min): 正常匹配
        # - ORD002 (60min): 无计费记录，产生GAP
        # - ORD003 (120min) -> BIL003 (90min): 矛盾（billing早30分钟）
        events_by_source = {
            "his": [
                # 正常医嘱
                Event(event_id="ORD001", patient_id="P001", source_system="his",
                      event_type=EventType.HIS_ORDER, timestamp=base_time, metadata={}),
                # 将产生GAP的医嘱（无对应计费）
                Event(event_id="ORD002", patient_id="P001", source_system="his",
                      event_type=EventType.HIS_ORDER, timestamp=base_time + timedelta(hours=1), metadata={}),
                # 将产生矛盾的医嘱
                Event(event_id="ORD003", patient_id="P001", source_system="his",
                      event_type=EventType.HIS_ORDER, timestamp=base_time + timedelta(hours=2), metadata={}),
            ],
            "billing": [
                # 正常匹配 (+5min)
                Event(event_id="BIL001", patient_id="P001", source_system="billing",
                      event_type=EventType.BILLING, timestamp=base_time + timedelta(minutes=5), metadata={}),
                # 无对应HIS医嘱（被跳过）
                Event(event_id="BIL002", patient_id="P001", source_system="billing",
                      event_type=EventType.BILLING, timestamp=base_time + timedelta(minutes=50), metadata={}),
                # 矛盾匹配：billing在90min（His在120min），早30分钟
                Event(event_id="BIL003", patient_id="P001", source_system="billing",
                      event_type=EventType.BILLING, timestamp=base_time + timedelta(minutes=90),
                      metadata={}),
            ],
        }

        config = Config()
        aligner = TimeWindowAligner(config)
        alignment_result = aligner.align(events_by_source)

        detector = AnomalyDetector(config)
        anomalies = detector.detect(alignment_result)

        # 验证存在多种异常类型
        anomaly_types = set(a.type for a in anomalies)
        assert len(anomaly_types) >= 2, "应检测到至少2种异常类型"

        # 验证有GAP异常
        gap_anomalies = [a for a in anomalies if a.type == AnomalyType.GAP]
        assert len(gap_anomalies) > 0, "应有GAP异常"

        # 验证有CONTRADICTION异常
        contradiction_anomalies = [a for a in anomalies if a.type == AnomalyType.CONTRADICTION]
        assert len(contradiction_anomalies) > 0, "应有CONTRADICTION异常"

    def test_tolerance_affects_matching(self):
        """测试容忍度配置影响匹配结果"""
        from src.models.event import Event, EventType
        from datetime import datetime

        base_time = datetime(2026, 4, 1, 10, 0, 0)

        events_by_source = {
            "his": [
                Event(event_id="ORD001", patient_id="P001", source_system="his",
                      event_type=EventType.HIS_ORDER, timestamp=base_time, metadata={}),
            ],
            "billing": [
                # 45分钟后的计费 - 默认30分钟容忍度无法匹配，但60分钟可以
                Event(event_id="BIL001", patient_id="P001", source_system="billing",
                      event_type=EventType.BILLING, timestamp=base_time + timedelta(minutes=45), metadata={}),
            ],
        }

        # 默认30分钟容忍度
        config_30 = Config(WindowConfig(billing_tolerance_minutes=30))
        aligner_30 = TimeWindowAligner(config_30)
        result_30 = aligner_30.align(events_by_source)

        # 60分钟容忍度
        config_60 = Config(WindowConfig(billing_tolerance_minutes=60))
        aligner_60 = TimeWindowAligner(config_60)
        result_60 = aligner_60.align(events_by_source)

        # 60分钟配置应该匹配到更多对
        assert len(result_60.matched_pairs) >= len(result_30.matched_pairs), \
            "更大的容忍度应该匹配更多事件"
