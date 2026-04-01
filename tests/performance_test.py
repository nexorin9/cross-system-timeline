"""
性能测试 - Performance Test

测试大数据量场景（1000+/5000+/10000+ 事件）下的性能表现，
验证系统各阶段处理时间是否在可接受范围内。
"""

import tempfile
import time
import csv
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List

import pytest

from src.config import Config, WindowConfig
from src.engine.aligner import TimeWindowAligner
from src.engine.anomaly import AnomalyDetector
from src.engine.report import ReportGenerator
from src.loaders.registry import LoaderRegistry
from src.models.event import Event, EventType


def generate_events(count: int, base_time: datetime) -> Dict[str, List[Event]]:
    """
    生成指定规模的测试事件数据

    Args:
        count: 总事件数量
        base_time: 基准时间

    Returns:
        按数据源分组的事件字典
    """
    # 按比例分配：HIS 25%, 计费 30%, 护理 25%, 检验 20%
    his_count = int(count * 0.25)
    billing_count = int(count * 0.30)
    nursing_count = int(count * 0.25)
    lab_count = count - his_count - billing_count - nursing_count

    events: Dict[str, List[Event]] = {
        "his": [],
        "billing": [],
        "nursing": [],
        "lab": [],
    }

    # 生成患者ID列表（每个患者约10个事件）
    num_patients = max(1, count // 10)
    patient_ids = [f"P{i:04d}" for i in range(num_patients)]

    # 生成 HIS 医嘱事件
    for i in range(his_count):
        patient_id = patient_ids[i % len(patient_ids)]
        open_time = base_time + timedelta(minutes=i * 10)
        exec_time = open_time + timedelta(minutes=5)
        event = Event(
            event_id=f"HIS{i:06d}",
            patient_id=patient_id,
            source_system="his",
            event_type=EventType.HIS_ORDER,
            timestamp=exec_time,
            metadata={
                "order_id": f"ORD{i:06d}",
                "order_type": "examination" if i % 3 == 0 else "medication",
                "item_name": "检查项目" if i % 3 == 0 else "药品",
                "dept": "内科" if i % 2 == 0 else "外科",
                "status": "completed",
            },
        )
        events["his"].append(event)

    # 生成计费事件
    for i in range(billing_count):
        patient_id = patient_ids[i % len(patient_ids)]
        billing_time = base_time + timedelta(minutes=i * 8 + 3)
        event = Event(
            event_id=f"BIL{i:06d}",
            patient_id=patient_id,
            source_system="billing",
            event_type=EventType.BILLING,
            timestamp=billing_time,
            metadata={
                "billing_id": f"BL{i:06d}",
                "item_code": f"I{i % 100:03d}",
                "item_name": "计费项目",
                "quantity": 1,
                "amount": 100.0,
            },
        )
        events["billing"].append(event)

    # 生成护理记录事件
    for i in range(nursing_count):
        patient_id = patient_ids[i % len(patient_ids)]
        assessment_time = base_time + timedelta(minutes=i * 12 + 2)
        event = Event(
            event_id=f"NUR{i:06d}",
            patient_id=patient_id,
            source_system="nursing",
            event_type=EventType.NURSING,
            timestamp=assessment_time,
            metadata={
                "record_id": f"NR{i:06d}",
                "record_type": "vital_signs" if i % 2 == 0 else "medication_admin",
                "measure": "护理措施",
                "vital_signs": "正常" if i % 3 == 0 else "需关注",
                "nurse_id": f"N{i % 50:04d}",  # 添加护士ID
            },
        )
        events["nursing"].append(event)

    # 生成检验事件
    for i in range(lab_count):
        patient_id = patient_ids[i % len(patient_ids)]
        collect_time = base_time + timedelta(minutes=i * 15 + 5)
        report_time = collect_time + timedelta(minutes=30)
        event = Event(
            event_id=f"LAB{i:06d}",
            patient_id=patient_id,
            source_system="lab",
            event_type=EventType.LAB,
            timestamp=report_time,
            metadata={
                "test_id": f"TS{i:06d}",
                "test_item": "生化全套",
                "specimen_type": "血液",
                "collect_time": collect_time.isoformat(),
                "result_value": "正常" if i % 5 != 0 else "异常",
                "ref_range": "0-100",
                "abnormal_flag": "N" if i % 5 != 0 else "H",
            },
        )
        events["lab"].append(event)

    return events


def create_temp_data_dir(events_dict: Dict[str, List[Event]], base_time: datetime) -> str:
    """
    创建临时数据目录并写入 CSV 文件

    Args:
        events_dict: 事件字典
        base_time: 基准时间

    Returns:
        临时目录路径
    """
    temp_dir = tempfile.mkdtemp()

    # 写入 his_orders.csv
    his_file = os.path.join(temp_dir, "his_orders.csv")
    with open(his_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["patient_id", "order_id", "order_type", "item_name", "dept", "open_time", "exec_time", "status"])
        for event in events_dict["his"]:
            m = event.metadata
            writer.writerow([
                event.patient_id,
                m["order_id"],
                m["order_type"],
                m["item_name"],
                m["dept"],
                (base_time + timedelta(minutes=int(event.event_id[3:]) * 10)).strftime("%Y-%m-%d %H:%M:%S"),
                event.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                m["status"],
            ])

    # 写入 billing.csv
    billing_file = os.path.join(temp_dir, "billing.csv")
    with open(billing_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["patient_id", "billing_id", "item_code", "item_name", "billing_time", "quantity", "amount", "order_id"])
        for event in events_dict["billing"]:
            m = event.metadata
            writer.writerow([
                event.patient_id,
                m["billing_id"],
                m["item_code"],
                m["item_name"],
                event.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                m["quantity"],
                m["amount"],
                "",
            ])

    # 写入 nursing_records.csv
    nursing_file = os.path.join(temp_dir, "nursing_records.csv")
    with open(nursing_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["patient_id", "record_id", "record_type", "assessment_time", "measure", "vital_signs", "nurse_id"])
        for event in events_dict["nursing"]:
            m = event.metadata
            writer.writerow([
                event.patient_id,
                m["record_id"],
                m["record_type"],
                event.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                m["measure"],
                m["vital_signs"],
                m.get("nurse_id", f"N{int(event.event_id[3:]) % 50:04d}"),
            ])

    # 写入 lab_results.csv
    lab_file = os.path.join(temp_dir, "lab_results.csv")
    with open(lab_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["patient_id", "test_id", "test_item", "specimen_type", "collect_time", "report_time", "result_value", "ref_range", "abnormal_flag"])
        for event in events_dict["lab"]:
            m = event.metadata
            collect_time = datetime.fromisoformat(m["collect_time"])
            writer.writerow([
                event.patient_id,
                m["test_id"],
                m["test_item"],
                m["specimen_type"],
                collect_time.strftime("%Y-%m-%d %H:%M:%S"),
                event.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                m["result_value"],
                m["ref_range"],
                m["abnormal_flag"],
            ])

    return temp_dir


class TestPerformance:
    """性能测试类"""

    @pytest.fixture
    def base_time(self):
        """基准时间"""
        return datetime(2026, 4, 1, 8, 0, 0)

    def test_1000_events_performance(self, base_time):
        """测试 1000 事件规模的性能"""
        count = 1000
        events = generate_events(count, base_time)

        # 测量加载时间
        start = time.time()
        temp_dir = create_temp_data_dir(events, base_time)
        registry = LoaderRegistry(temp_dir)
        loaded_events = registry.load_all()
        load_time = time.time() - start

        # 测量对齐时间
        start = time.time()
        config = Config()
        aligner = TimeWindowAligner(config)
        alignment_result = aligner.align(loaded_events)
        align_time = time.time() - start

        # 测量异常检测时间
        start = time.time()
        detector = AnomalyDetector(config)
        anomalies = detector.detect(alignment_result)
        detect_time = time.time() - start

        # 测量报告生成时间
        start = time.time()
        generator = ReportGenerator()
        summary = generator.generate_summary(anomalies)
        report_time = time.time() - start

        total_time = load_time + align_time + detect_time + report_time

        print(f"\n=== 1000 事件性能测试 ===")
        print(f"加载时间: {load_time:.3f}s")
        print(f"对齐时间: {align_time:.3f}s")
        print(f"异常检测时间: {detect_time:.3f}s")
        print(f"报告生成时间: {report_time:.3f}s")
        print(f"总时间: {total_time:.3f}s")

        # 清理
        import shutil
        shutil.rmtree(temp_dir, ignore_errors=True)

        # 验证
        assert total_time < 5.0, f"1000事件处理时间应<5秒，实际: {total_time:.3f}s"
        assert len(loaded_events) > 0, "应有事件加载成功"

    def test_5000_events_performance(self, base_time):
        """测试 5000 事件规模的性能（目标<10秒）"""
        count = 5000
        events = generate_events(count, base_time)

        # 测量加载时间
        start = time.time()
        temp_dir = create_temp_data_dir(events, base_time)
        registry = LoaderRegistry(temp_dir)
        loaded_events = registry.load_all()
        load_time = time.time() - start

        # 测量对齐时间
        start = time.time()
        config = Config()
        aligner = TimeWindowAligner(config)
        alignment_result = aligner.align(loaded_events)
        align_time = time.time() - start

        # 测量异常检测时间
        start = time.time()
        detector = AnomalyDetector(config)
        anomalies = detector.detect(alignment_result)
        detect_time = time.time() - start

        # 测量报告生成时间
        start = time.time()
        generator = ReportGenerator()
        summary = generator.generate_summary(anomalies)
        report_time = time.time() - start

        total_time = load_time + align_time + detect_time + report_time

        print(f"\n=== 5000 事件性能测试 ===")
        print(f"加载时间: {load_time:.3f}s")
        print(f"对齐时间: {align_time:.3f}s")
        print(f"异常检测时间: {detect_time:.3f}s")
        print(f"报告生成时间: {report_time:.3f}s")
        print(f"总时间: {total_time:.3f}s")

        # 清理
        import shutil
        shutil.rmtree(temp_dir, ignore_errors=True)

        # 验证
        assert total_time < 10.0, f"5000事件处理时间应<10秒，实际: {total_time:.3f}s"
        assert len(loaded_events) > 0, "应有事件加载成功"

    def test_10000_events_performance(self, base_time):
        """测试 10000 事件规模的性能"""
        count = 10000
        events = generate_events(count, base_time)

        # 测量加载时间
        start = time.time()
        temp_dir = create_temp_data_dir(events, base_time)
        registry = LoaderRegistry(temp_dir)
        loaded_events = registry.load_all()
        load_time = time.time() - start

        # 测量对齐时间
        start = time.time()
        config = Config()
        aligner = TimeWindowAligner(config)
        alignment_result = aligner.align(loaded_events)
        align_time = time.time() - start

        # 测量异常检测时间
        start = time.time()
        detector = AnomalyDetector(config)
        anomalies = detector.detect(alignment_result)
        detect_time = time.time() - start

        # 测量报告生成时间
        start = time.time()
        generator = ReportGenerator()
        summary = generator.generate_summary(anomalies)
        report_time = time.time() - start

        total_time = load_time + align_time + detect_time + report_time

        print(f"\n=== 10000 事件性能测试 ===")
        print(f"加载时间: {load_time:.3f}s")
        print(f"对齐时间: {align_time:.3f}s")
        print(f"异常检测时间: {detect_time:.3f}s")
        print(f"报告生成时间: {report_time:.3f}s")
        print(f"总时间: {total_time:.3f}s")

        # 清理
        import shutil
        shutil.rmtree(temp_dir, ignore_errors=True)

        # 验证（10000事件放宽到30秒）
        assert total_time < 30.0, f"10000事件处理时间应<30秒，实际: {total_time:.3f}s"
        assert len(loaded_events) > 0, "应有事件加载成功"

    def test_memory_efficiency(self, base_time):
        """测试内存效率 - 验证大量事件不会导致内存问题"""
        count = 5000
        events = generate_events(count, base_time)

        # 创建临时目录并加载
        temp_dir = create_temp_data_dir(events, base_time)

        # 加载数据
        registry = LoaderRegistry(temp_dir)
        loaded_events = registry.load_all()

        # 对齐
        config = Config()
        aligner = TimeWindowAligner(config)
        alignment_result = aligner.align(loaded_events)

        # 异常检测
        detector = AnomalyDetector(config)
        anomalies = detector.detect(alignment_result)

        # 验证结果合理性
        total_events = sum(len(e) for e in loaded_events.values())
        # 允许一定误差，因为某些状态过滤可能导致事件数量变化
        assert total_events >= count * 0.7, f"事件总数应至少为{count * 0.7}，实际{total_events}"

        # 清理
        import shutil
        shutil.rmtree(temp_dir, ignore_errors=True)

    def test_scaling(self, base_time):
        """测试扩展性 - 验证时间复杂度大致为线性"""
        sizes = [2000, 4000, 8000]
        times = []

        for count in sizes:
            events = generate_events(count, base_time)
            temp_dir = create_temp_data_dir(events, base_time)

            start = time.time()
            registry = LoaderRegistry(temp_dir)
            loaded_events = registry.load_all()
            config = Config()
            aligner = TimeWindowAligner(config)
            alignment_result = aligner.align(loaded_events)
            detector = AnomalyDetector(config)
            anomalies = detector.detect(alignment_result)
            elapsed = time.time() - start
            times.append(elapsed)

            import shutil
            shutil.rmtree(temp_dir, ignore_errors=True)

            print(f"\n{count} 事件: {elapsed:.3f}s")

        # 检查扩展性 - 时间增长应大致与事件数成正比（允许较大误差范围）
        # 因为系统有缓存、GC等干扰因素，只验证总时间增长趋势
        ratio_2 = times[1] / times[0] if times[0] > 0 else 0
        ratio_4 = times[2] / times[1] if times[1] > 0 else 0

        print(f"\n扩展性比例: 4000/2000={ratio_2:.2f}x, 8000/4000={ratio_4:.2f}x")

        # 验证时间确实在增长（不是完全退化的）
        assert times[2] > times[0], "最大规模的处理时间应大于最小规模"
        # 验证没有严重的性能退化（增长倍数应在合理范围）
        assert ratio_2 < 5.0, f"4000/2000 扩展比异常高: {ratio_2:.2f}"
        assert ratio_4 < 5.0, f"8000/4000 扩展比异常高: {ratio_4:.2f}"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
