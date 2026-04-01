"""
数据加载器注册表 - Loader Registry

提供统一的加载接口，自动识别文件类型并调用对应的加载器
"""

import json
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from src.loaders import (
    HisOrdersLoader,
    BillingLoader,
    NursingLoader,
    LabLoader,
)
from src.models.event import Event


# 文件名到加载器的映射关系
FILE_TO_LOADER: Dict[str, Tuple[type, str]] = {
    "his_orders.csv": (HisOrdersLoader, "his_orders"),
    "billing.csv": (BillingLoader, "billing"),
    "nursing_records.csv": (NursingLoader, "nursing_records"),
    "lab_results.csv": (LabLoader, "lab_results"),
}

# 支持的 JSON 文件名
JSON_FILES = {"his_orders.json", "billing.json", "nursing_records.json", "lab_results.json"}


class LoaderRegistry:
    """
    数据加载器注册表

    自动扫描数据目录，根据文件名匹配合适的加载器，
    支持 CSV 和 JSON 两种格式。

    Attributes:
        data_dir: 数据目录路径
        max_workers: 最大并行加载线程数
    """

    def __init__(self, data_dir: str, max_workers: int = 4):
        """
        初始化注册表

        Args:
            data_dir: 数据目录路径
            max_workers: 最大并行加载线程数（默认4）
        """
        self.data_dir = Path(data_dir)
        if not self.data_dir.exists():
            raise FileNotFoundError(f"数据目录不存在: {data_dir}")
        self.max_workers = max_workers

    def _get_loader_for_file(self, filename: str) -> Optional[Tuple[type, str]]:
        """
        根据文件名获取对应的加载器

        Args:
            filename: 文件名（不含路径）

        Returns:
            (加载器类, 数据源名称) 元组，未找到返回 None
        """
        return FILE_TO_LOADER.get(filename)

    def _load_single_file(self, filepath: Path) -> Tuple[str, List[Event]]:
        """
        加载单个数据文件

        Args:
            filepath: 文件路径

        Returns:
            (数据源名称, 事件列表) 元组
        """
        filename = filepath.name

        # 检查是否是 JSON 文件
        if filename in JSON_FILES:
            return self._load_json_file(filepath)

        # 检查是否是已知的 CSV 文件
        loader_info = self._get_loader_for_file(filename)
        if loader_info is None:
            return (filename, [])

        loader_class, source_name = loader_info

        try:
            loader = loader_class(str(filepath))
            events = loader.load()
            return (source_name, events)
        except Exception as e:
            raise RuntimeError(f"加载文件 {filename} 失败: {e}")

    def _load_json_file(self, filepath: Path) -> Tuple[str, List[Event]]:
        """
        加载 JSON 格式数据文件

        Args:
            filepath: 文件路径

        Returns:
            (数据源名称, 事件列表) 元组
        """
        filename = filepath.name

        # 从文件名推断数据源名称和事件类型
        name_map = {
            "his_orders.json": ("his_orders", "HisOrdersLoader"),
            "billing.json": ("billing", "BillingLoader"),
            "nursing_records.json": ("nursing_records", "NursingLoader"),
            "lab_results.json": ("lab_results", "LabLoader"),
        }

        if filename not in name_map:
            return (filename, [])

        source_name, loader_name = name_map[filename]

        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)

        # JSON 文件应该是事件字典列表
        if not isinstance(data, list):
            raise ValueError(f"JSON 文件 {filename} 格式错误，应为事件列表")

        events = [Event.from_dict(item) for item in data]
        return (source_name, events)

    def discover_files(self) -> List[Path]:
        """
        扫描数据目录，发现所有支持的数据文件

        Returns:
            支持的数据文件路径列表
        """
        if not self.data_dir.exists():
            return []

        files = []
        for filename in FILE_TO_LOADER.keys():
            filepath = self.data_dir / filename
            if filepath.exists():
                files.append(filepath)

        # 扫描 JSON 文件
        for filename in JSON_FILES:
            filepath = self.data_dir / filename
            if filepath.exists():
                files.append(filepath)

        return files

    def load_all(self, data_dir: Optional[str] = None) -> Dict[str, List[Event]]:
        """
        加载所有数据源的事件

        Args:
            data_dir: 可选的数据目录路径，默认使用初始化时的目录

        Returns:
            Dict[str, List[Event]], key 为数据源名称 (his_orders/billing/nursing/lab)

        Example:
            >>> registry = LoaderRegistry("data/")
            >>> events_by_source = registry.load_all()
            >>> # 返回 {'his_orders': [...], 'billing': [...], ...}
        """
        target_dir = Path(data_dir) if data_dir else self.data_dir

        if not target_dir.exists():
            raise FileNotFoundError(f"数据目录不存在: {target_dir}")

        # 发现所有支持的文件
        files = []
        for filename in FILE_TO_LOADER.keys():
            filepath = target_dir / filename
            if filepath.exists():
                files.append(filepath)

        for filename in JSON_FILES:
            filepath = target_dir / filename
            if filepath.exists():
                files.append(filepath)

        if not files:
            return {}

        # 并行加载所有文件
        results: Dict[str, List[Event]] = {}

        if len(files) == 1:
            # 单文件场景，无需并行
            source_name, events = self._load_single_file(files[0])
            results[source_name] = events
        else:
            # 多文件并行加载
            with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
                future_to_file = {
                    executor.submit(self._load_single_file, f): f
                    for f in files
                }

                for future in as_completed(future_to_file):
                    filepath = future_to_file[future]
                    try:
                        source_name, events = future.result()
                        results[source_name] = events
                    except Exception as e:
                        raise RuntimeError(f"加载文件 {filepath.name} 失败: {e}")

        return results

    def get_stats(self, data_dir: Optional[str] = None) -> Dict[str, dict]:
        """
        获取各数据源加载统计信息

        Args:
            data_dir: 可选的数据目录路径

        Returns:
            Dict[str, dict], key 为数据源名称
        """
        target_dir = Path(data_dir) if data_dir else self.data_dir

        stats = {}
        for filename, (loader_class, source_name) in FILE_TO_LOADER.items():
            filepath = target_dir / filename
            if filepath.exists():
                try:
                    loader = loader_class(str(filepath))
                    if hasattr(loader, "get_stats"):
                        stats[source_name] = loader.get_stats()
                    else:
                        # 手动统计
                        events = loader.load()
                        stats[source_name] = {"total": len(events)}
                except Exception:
                    stats[source_name] = {"error": str(Exception)}

        return stats


def load_all(data_dir: str, max_workers: int = 4) -> Dict[str, List[Event]]:
    """
    便捷函数：加载所有数据源

    Args:
        data_dir: 数据目录路径
        max_workers: 最大并行加载线程数

    Returns:
        Dict[str, List[Event]]
    """
    registry = LoaderRegistry(data_dir, max_workers)
    return registry.load_all()
