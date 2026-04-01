# Cross System Timeline - 跨系统事件时间轴对齐 Explorer

## 项目介绍

跨系统事件时间轴对齐 Explorer - 读取 HIS 医嘱、计费、护理记录、检验结果等多源数据，按时间窗口对齐，生成统一时间轴视图，自动标出可疑断点（时间矛盾、数据缺失），输出差异报告。提供 CLI 和 Web 可视化界面。

## 功能特性

- **多数据源加载**：支持 HIS 医嘱、计费记录、护理记录、检验结果等多种医院业务系统数据
- **智能时间对齐**：基于可配置时间窗口的多源事件对齐算法
- **异常检测**：自动识别断点（GAP）、矛盾（CONTRADICTION）、延迟（DELAY）三类异常
- **可视化时间轴**：Plotly 交互式时间轴图表，按患者分row，不同系统颜色区分
- **差异报告导出**：支持 Text、JSON、CSV、HTML 多种格式输出
- **Web 可视化界面**：Dash 构建的交互式 Web 应用，支持数据上传、筛选、导出

## 技术栈

- Python 3.10+
- pandas - 数据处理
- plotly - 时间轴可视化
- dash - Web 应用框架
- pyarrow - 高效数据格式
- python-dateutil - 日期时间处理
- pytest - 单元测试

## 目录结构

```
cross-system-timeline/
├── src/
│   ├── config.py          # 配置管理
│   ├── models/             # 数据模型
│   │   └── event.py       # 统一事件模型
│   ├── loaders/            # 数据加载器
│   │   ├── his_orders.py  # HIS 医嘱加载
│   │   ├── billing.py     # 计费记录加载
│   │   ├── nursing.py     # 护理记录加载
│   │   ├── lab.py         # 检验结果加载
│   │   └── registry.py    # 加载器注册表
│   └── engine/             # 核心引擎
│       ├── aligner.py      # 时间对齐引擎
│       ├── anomaly.py      # 异常检测
│       └── report.py       # 报告生成
├── cli/
│   └── main.py             # CLI 入口
├── web/
│   └── app.py              # Web 可视化应用
├── data/                   # 示例数据
├── tests/                  # 测试用例
├── config.example.yaml     # 配置示例
├── requirements.txt
└── README.md
```

## 安装

```bash
pip install -r requirements.txt
```

## 使用方法

### CLI 模式

```bash
# 基本使用
python -m cli.main --data-dir ./data --output ./report.html --format html

# 指定配置文件
python -m cli.main --data-dir ./data --config ./config.yaml --format json

# 详细输出
python -m cli.main --data-dir ./data --verbose
```

### Web 模式

```bash
python -m web.app
# 访问 http://127.0.0.1:8050
```

## 数据格式

### HIS 医嘱 (his_orders.csv)

| 字段 | 说明 |
|------|------|
| patient_id | 患者ID |
| order_id | 医嘱号 |
| order_type | 医嘱类型 |
| item_name | 药品/检查项目名称 |
| dept | 开嘱科室 |
| open_time | 开嘱时间 |
| exec_time | 执行时间 |
| status | 状态 |

### 计费记录 (billing.csv)

| 字段 | 说明 |
|------|------|
| patient_id | 患者ID |
| billing_id | 收费项目ID |
| item_code | 项目代码 |
| item_name | 项目名称 |
| billing_time | 计费时间 |
| quantity | 数量 |
| amount | 金额 |
| order_id | 关联医嘱号 |

### 护理记录 (nursing_records.csv)

| 字段 | 说明 |
|------|------|
| patient_id | 患者ID |
| record_id | 记录ID |
| record_type | 记录类型 |
| assessment_time | 评估时间 |
| measure | 护理措施 |
| vital_signs | 生命体征 |
| nurse_id | 护士ID |

### 检验结果 (lab_results.csv)

| 字段 | 说明 |
|------|------|
| patient_id | 患者ID |
| test_id | 检验ID |
| test_item | 检验项目 |
| specimen_type | 标本类型 |
| collect_time | 采样时间 |
| report_time | 报告时间 |
| result_value | 结果值 |
| ref_range | 参考范围 |
| abnormal_flag | 异常标志 |

## 示例输出

### CLI 文本输出

```
$ python -m cli.main --data-dir ./data --format text --verbose

跨系统事件时间轴对齐 Explorer v0.1.0
==================================================
加载数据源: his_orders.csv, billing.csv, nursing_records.csv, lab_results.csv
数据加载完成: 236 个事件, 22 个患者

开始对齐分析...
对齐完成: 195 个匹配对, 41 个未匹配事件

异常检测结果:
  - GAP (数据缺失): 14
  - CONTRADICTION (时间矛盾): 22
  - DELAY (延迟): 0

总计: 36 个异常 (高严重度: 22)
```

### CLI HTML 报告

HTML 报告包含：
- 统计概览卡片（总事件数、患者数、匹配对数、异常数）
- 异常类型分布图（GAP/CONTRADICTION/DELAY）
- 异常详情表格（可按类型、严重度、患者筛选）
- 颜色编码：严重度 1-3（绿色）、4-6（黄色）、7-10（红色）

### Web 界面预览

Web 界面（Dash + Plotly）包含：
- **概览标签页**：数据源统计、时间范围、患者数量、异常比例
- **详情标签页**：交互式时间轴、异常筛选表格、导出功能

时间轴可视化特征：
- 按患者 ID 分行
- 不同系统颜色区分：HIS（蓝色）、计费（绿色）、护理（橙色）、检验（紫色）
- 异常事件用红色 X 标记
- 支持缩放、悬停显示详情、按患者/时间范围筛选

## 配置说明

编辑 `config.yaml` 或通过 CLI 参数覆盖：

| 参数 | 说明 | 默认值 |
|------|------|--------|
| billing_tolerance_minutes | 计费时间窗口容忍度 | 30 分钟 |
| nursing_tolerance_minutes | 护理记录时间窗口容忍度 | 60 分钟 |
| lab_tolerance_minutes | 检验结果时间窗口容忍度 | 240 分钟 |

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
