"""
数据加载器模块 - Data Loaders

提供从各种数据源（HIS、计费、护理、检验）加载数据的统一接口
"""

from src.loaders.his_orders import HisOrdersLoader
from src.loaders.billing import BillingLoader
from src.loaders.nursing import NursingLoader
from src.loaders.lab import LabLoader
from src.loaders.registry import LoaderRegistry, load_all

__all__ = [
    "HisOrdersLoader",
    "BillingLoader",
    "NursingLoader",
    "LabLoader",
    "LoaderRegistry",
    "load_all",
]