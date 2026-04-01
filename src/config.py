"""
配置管理模块 - Configuration Management Module

支持 YAML 配置文件和命令行参数覆盖
"""

import os
import yaml
import argparse
from dataclasses import dataclass, field
from typing import Optional
from pathlib import Path


@dataclass
class WindowConfig:
    """时间窗口配置 - 定义各系统间事件对齐的容忍度"""
    billing_tolerance_minutes: int = 30
    nursing_tolerance_minutes: int = 60
    lab_tolerance_minutes: int = 240
    # 日志级别
    log_level: str = "INFO"


@dataclass
class Config:
    """全局配置"""
    window: WindowConfig = field(default_factory=WindowConfig)

    @classmethod
    def from_yaml(cls, yaml_path: str) -> "Config":
        """从 YAML 文件加载配置"""
        if not os.path.exists(yaml_path):
            raise FileNotFoundError(f"配置文件不存在: {yaml_path}")

        with open(yaml_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)

        if data is None:
            data = {}

        window_data = data.get("window", {})

        window_config = WindowConfig(
            billing_tolerance_minutes=window_data.get("billing_tolerance_minutes", 30),
            nursing_tolerance_minutes=window_data.get("nursing_tolerance_minutes", 60),
            lab_tolerance_minutes=window_data.get("lab_tolerance_minutes", 240),
            log_level=window_data.get("log_level", "INFO"),
        )

        return cls(window=window_config)

    @classmethod
    def from_args(cls, args: argparse.Namespace) -> "Config":
        """从命令行参数创建配置"""
        window_config = WindowConfig()

        if hasattr(args, "billing_tolerance") and args.billing_tolerance is not None:
            window_config.billing_tolerance_minutes = args.billing_tolerance

        if hasattr(args, "nursing_tolerance") and args.nursing_tolerance is not None:
            window_config.nursing_tolerance_minutes = args.nursing_tolerance

        if hasattr(args, "lab_tolerance") and args.lab_tolerance is not None:
            window_config.lab_tolerance_minutes = args.lab_tolerance

        if hasattr(args, "log_level") and args.log_level is not None:
            window_config.log_level = args.log_level

        return cls(window=window_config)


def load_config(
    config_path: Optional[str] = None,
    args: Optional[argparse.Namespace] = None,
) -> Config:
    """
    加载配置，优先级：命令行参数 > YAML配置 > 默认值

    Args:
        config_path: YAML配置文件路径
        args: 命令行参数对象

    Returns:
        Config: 合并后的配置对象
    """
    # 1. 加载默认配置
    config = Config()

    # 2. 如果有YAML配置文件，加载并覆盖默认配置
    if config_path and os.path.exists(config_path):
        yaml_config = Config.from_yaml(config_path)
        config = merge_config(config, yaml_config)

    # 3. 如果有命令行参数，进一步覆盖
    if args is not None:
        args_config = Config.from_args(args)
        config = merge_config(config, args_config)

    return config


def merge_config(base: Config, override: Config) -> Config:
    """合并两个配置，以override的值为主"""
    return Config(
        window=WindowConfig(
            billing_tolerance_minutes=override.window.billing_tolerance_minutes,
            nursing_tolerance_minutes=override.window.nursing_tolerance_minutes,
            lab_tolerance_minutes=override.window.lab_tolerance_minutes,
            log_level=override.window.log_level,
        )
    )


def add_config_args(parser: argparse.ArgumentParser) -> None:
    """为命令行添加配置参数"""
    group = parser.add_argument_group("窗口容忍度配置", "各系统事件对齐的时间窗口容忍度（分钟）")
    group.add_argument(
        "--billing-tolerance",
        type=int,
        default=None,
        help="计费时间窗口容忍度（分钟），默认: 30",
    )
    group.add_argument(
        "--nursing-tolerance",
        type=int,
        default=None,
        help="护理记录时间窗口容忍度（分钟），默认: 60",
    )
    group.add_argument(
        "--lab-tolerance",
        type=int,
        default=None,
        help="检验结果时间窗口容忍度（分钟），默认: 240",
    )


def create_example_config_yaml() -> str:
    """生成示例配置YAML内容"""
    return """# Cross System Timeline 配置文件
# 各系统事件对齐的时间窗口容忍度（分钟）

window:
  # 计费时间窗口容忍度 - 医嘱执行后计费的正常延迟范围
  billing_tolerance_minutes: 30

  # 护理记录时间窗口容忍度 - 医嘱执行后护理记录的正常延迟范围
  nursing_tolerance_minutes: 60

  # 检验结果时间窗口容忍度 - 采样到报告返回的正常延迟范围
  lab_tolerance_minutes: 240

  # 日志级别: DEBUG, INFO, WARNING, ERROR
  log_level: INFO
"""
