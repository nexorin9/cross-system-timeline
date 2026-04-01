"""
数据加载器注册表单元测试

测试 LoaderRegistry 类的各项功能
"""

import csv
import json
import os
import tempfile
import pytest
from pathlib import Path
from datetime import datetime, timezone

import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.loaders.registry import (
    LoaderRegistry,
    FILE_TO_LOADER,
    load_all,
)
from src.models.event import Event, EventType


class TestLoaderRegistry:
    """LoaderRegistry 测试类"""

    @pytest.fixture
    def data_dir(self):
        """创建临时数据目录，包含所有测试数据文件"""
        tmpdir = tempfile.mkdtemp()

        # 创建 his_orders.csv
        his_content = """patient_id,order_id,order_type,item_name,dept,open_time,exec_time,status
P001,ORD001,检查,胃镜,消化内科,2026-04-01 08:00:00,2026-04-01 09:00:00,已完成
P002,ORD002,检查,肠镜,消化内科,2026-04-01 09:00:00,2026-04-01 10:00:00,已完成"""
        with open(os.path.join(tmpdir, "his_orders.csv"), "w", encoding="utf-8") as f:
            f.write(his_content)

        # 创建 billing.csv
        billing_content = """patient_id,billing_id,item_code,item_name,billing_time,quantity,amount,order_id
P001,BIL001,001,胃镜检查,2026-04-01 09:05:00,1,350.00,ORD001
P002,BIL002,002,肠镜检查,2026-04-01 10:05:00,1,400.00,ORD002"""
        with open(os.path.join(tmpdir, "billing.csv"), "w", encoding="utf-8") as f:
            f.write(billing_content)

        # 创建 nursing_records.csv
        nursing_content = """patient_id,record_id,record_type,assessment_time,measure,vital_signs,nurse_id
P001,N001,vital_signs,2026-04-01 08:30:00,体温测量,T 36.5℃,N001
P002,N002,vital_signs,2026-04-01 09:30:00,血压测量,120/80mmHg,N002"""
        with open(os.path.join(tmpdir, "nursing_records.csv"), "w", encoding="utf-8") as f:
            f.write(nursing_content)

        # 创建 lab_results.csv
        lab_content = """patient_id,test_id,test_item,specimen_type,collect_time,report_time,result_value,ref_range,abnormal_flag
P001,L001,血常规,血液,2026-04-01 08:00:00,2026-04-01 09:30:00,正常,N,N"""
        with open(os.path.join(tmpdir, "lab_results.csv"), "w", encoding="utf-8") as f:
            f.write(lab_content)

        yield tmpdir

        # 清理
        for f in os.listdir(tmpdir):
            os.unlink(os.path.join(tmpdir, f))
        os.rmdir(tmpdir)

    @pytest.fixture
    def registry(self, data_dir):
        """创建注册表实例"""
        return LoaderRegistry(data_dir)

    def test_registry_init_valid_dir(self, data_dir):
        """测试注册表初始化（有效目录）"""
        registry = LoaderRegistry(data_dir)
        assert registry.data_dir == Path(data_dir)

    def test_registry_init_invalid_dir(self):
        """测试注册表初始化（无效目录）"""
        with pytest.raises(FileNotFoundError):
            LoaderRegistry("/nonexistent/directory/")

    def test_get_loader_for_file(self):
        """测试文件名到加载器的映射"""
        assert FILE_TO_LOADER["his_orders.csv"] == (HisOrdersLoader, "his_orders")
        assert FILE_TO_LOADER["billing.csv"] == (BillingLoader, "billing")
        assert FILE_TO_LOADER["nursing_records.csv"] == (NursingLoader, "nursing_records")
        assert FILE_TO_LOADER["lab_results.csv"] == (LabLoader, "lab_results")

    def test_discover_files(self, registry):
        """测试文件发现功能"""
        files = registry.discover_files()
        filenames = [f.name for f in files]

        assert "his_orders.csv" in filenames
        assert "billing.csv" in filenames
        assert "nursing_records.csv" in filenames
        assert "lab_results.csv" in filenames

    def test_load_all_returns_dict(self, registry):
        """测试 load_all 返回字典"""
        result = registry.load_all()
        assert isinstance(result, dict)

    def test_load_all_keys(self, registry):
        """测试 load_all 返回正确的数据源键"""
        result = registry.load_all()

        assert "his_orders" in result
        assert "billing" in result
        assert "nursing_records" in result
        assert "lab_results" in result

    def test_load_all_returns_events(self, registry):
        """测试 load_all 返回事件列表"""
        result = registry.load_all()

        for source_name, events in result.items():
            assert isinstance(events, list)
            for event in events:
                assert isinstance(event, Event)

    def test_load_all_event_types(self, registry):
        """测试各数据源事件类型正确"""
        result = registry.load_all()

        assert all(e.event_type == EventType.HIS_ORDER for e in result["his_orders"])
        assert all(e.event_type == EventType.BILLING for e in result["billing"])
        assert all(e.event_type == EventType.NURSING for e in result["nursing_records"])
        assert all(e.event_type == EventType.LAB for e in result["lab_results"])

    def test_load_all_with_data_dir_param(self, data_dir):
        """测试 load_all 支持 data_dir 参数"""
        registry = LoaderRegistry(data_dir)
        result = registry.load_all(data_dir)

        assert isinstance(result, dict)
        assert len(result) > 0

    def test_get_stats(self, registry):
        """测试获取统计信息"""
        stats = registry.get_stats()

        assert isinstance(stats, dict)
        assert "his_orders" in stats
        assert "billing" in stats

        # 验证统计信息包含 total 字段
        for source_stats in stats.values():
            if "error" not in source_stats:
                assert "total" in source_stats

    def test_load_all_parallel(self, data_dir):
        """测试并行加载功能"""
        registry = LoaderRegistry(data_dir, max_workers=2)
        result = registry.load_all()

        assert len(result) == 4

    def test_load_all_empty_dir(self):
        """测试空目录场景"""
        tmpdir = tempfile.mkdtemp()
        try:
            registry = LoaderRegistry(tmpdir)
            result = registry.load_all()
            assert result == {}
        finally:
            os.rmdir(tmpdir)


class TestLoadAllFunction:
    """load_all 便捷函数测试"""

    def test_load_all_function(self):
        """测试 load_all 便捷函数"""
        # 创建临时目录
        tmpdir = tempfile.mkdtemp()

        his_content = """patient_id,order_id,order_type,item_name,dept,open_time,exec_time,status
P001,ORD001,检查,胃镜,消化内科,2026-04-01 08:00:00,2026-04-01 09:00:00,已完成"""
        with open(os.path.join(tmpdir, "his_orders.csv"), "w", encoding="utf-8") as f:
            f.write(his_content)

        try:
            result = load_all(tmpdir)
            assert isinstance(result, dict)
            assert "his_orders" in result
            assert len(result["his_orders"]) == 1
        finally:
            os.unlink(os.path.join(tmpdir, "his_orders.csv"))
            os.rmdir(tmpdir)


class TestJSONLoader:
    """JSON 格式加载测试"""

    @pytest.fixture
    def json_data_dir(self):
        """创建包含 JSON 文件的临时目录"""
        tmpdir = tempfile.mkdtemp()

        # 创建 JSON 格式的 his_orders.json
        events = [
            {
                "event_id": "his_json_001",
                "patient_id": "P001",
                "source_system": "his",
                "event_type": "his_order",
                "timestamp": "2026-04-01T09:00:00+00:00",
                "metadata": {"order_type": "检查"}
            }
        ]
        with open(os.path.join(tmpdir, "his_orders.json"), "w", encoding="utf-8") as f:
            json.dump(events, f)

        yield tmpdir

        os.unlink(os.path.join(tmpdir, "his_orders.json"))
        os.rmdir(tmpdir)

    def test_load_json_file(self, json_data_dir):
        """测试加载 JSON 文件"""
        registry = LoaderRegistry(json_data_dir)
        result = registry.load_all()

        assert "his_orders" in result
        assert len(result["his_orders"]) == 1
        assert result["his_orders"][0].event_id == "his_json_001"


class TestPartialData:
    """部分数据加载测试"""

    @pytest.fixture
    def partial_data_dir(self):
        """创建只有部分数据文件的目录"""
        tmpdir = tempfile.mkdtemp()

        # 只创建 his_orders.csv
        his_content = """patient_id,order_id,order_type,item_name,dept,open_time,exec_time,status
P001,ORD001,检查,胃镜,消化内科,2026-04-01 08:00:00,2026-04-01 09:00:00,已完成"""
        with open(os.path.join(tmpdir, "his_orders.csv"), "w", encoding="utf-8") as f:
            f.write(his_content)

        yield tmpdir

        os.unlink(os.path.join(tmpdir, "his_orders.csv"))
        os.rmdir(tmpdir)

    def test_load_partial_data(self, partial_data_dir):
        """测试加载部分数据"""
        registry = LoaderRegistry(partial_data_dir)
        result = registry.load_all()

        assert "his_orders" in result
        assert len(result["his_orders"]) == 1
        # 其他数据源不应存在
        assert "billing" not in result or len(result.get("billing", [])) == 0


# 导入测试所需的类
from src.loaders.his_orders import HisOrdersLoader
from src.loaders.billing import BillingLoader
from src.loaders.nursing import NursingLoader
from src.loaders.lab import LabLoader
