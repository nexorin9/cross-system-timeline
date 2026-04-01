"""
跨系统事件时间轴可视化 Web 应用 - Dash Application

提供基于 Plotly Dash 的交互式可视化界面

用法:
    python -m web.app
    python -m web.app --port 8050
"""

import sys
from pathlib import Path

# 添加项目根目录到 path
sys.path.insert(0, str(Path(__file__).parent.parent))

from dash import Dash, dcc, html, dash_table, Input, Output, State, callback_context, no_update
import dash_bootstrap_components as dbc
from dash.exceptions import PreventUpdate
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from datetime import datetime

from src.loaders import LoaderRegistry
from src.engine import TimeWindowAligner, AnomalyDetector, ReportGenerator
from src.engine.anomaly import Anomaly, AnomalyType
from src.models.event import Event, EventType
from src.config import load_config


# 应用标题
APP_TITLE = "跨系统事件时间轴对齐 explorer"
VERSION = "0.1.0"


def create_app() -> Dash:
    """
    创建并配置 Dash 应用

    Returns:
        Dash: 配置好的 Dash 应用实例
    """
    app = Dash(
        __name__,
        title=APP_TITLE,
        external_stylesheets=[dbc.themes.BOOTSTRAP],
        suppress_callback_exceptions=True,
    )

    # 应用布局
    app.layout = app_layout()

    # 注册回调函数
    register_callbacks(app)

    return app


def app_layout() -> html.Div:
    """
    生成应用布局

    Returns:
        html.Div: 应用布局组件
    """
    return html.Div(
        style={
            "fontFamily": "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif",
            "padding": "20px",
            "maxWidth": "1400px",
            "margin": "0 auto",
        },
        children=[
            # 标题区域
            html.H1(
                children=[
                    html.Span("⚕️ ", style={"fontSize": "1.2em"}),
                    APP_TITLE,
                ],
                style={
                    "textAlign": "center",
                    "color": "#2196F3",
                    "borderBottom": "3px solid #2196F3",
                    "paddingBottom": "15px",
                    "marginBottom": "30px",
                },
            ),

            # 版本信息
            html.Div(
                f"v{VERSION}",
                style={
                    "textAlign": "right",
                    "color": "#999",
                    "fontSize": "12px",
                    "marginTop": "-25px",
                    "marginBottom": "20px",
                },
            ),

            # 数据上传区域
            html.Div(
                children=[
                    html.H4("📂 数据上传", style={"marginBottom": "15px"}),
                    dcc.Upload(
                        id="upload-data",
                        children=html.Div([
                            "📁 拖拽文件到此处或 ",
                            html.A("点击选择文件夹", href="#"),
                        ]),
                        style={
                            "width": "100%",
                            "height": "80px",
                            "lineHeight": "80px",
                            "borderWidth": "2px",
                            "borderStyle": "dashed",
                            "borderRadius": "10px",
                            "textAlign": "center",
                            "borderColor": "#2196F3",
                            "backgroundColor": "#f8f9fa",
                            "color": "#666",
                            "marginBottom": "20px",
                        },
                        multiple=True,
                    ),
                    html.Div(
                        id="upload-status",
                        style={"color": "#666", "fontSize": "14px", "marginBottom": "20px"},
                    ),
                ],
                style={
                    "backgroundColor": "white",
                    "borderRadius": "8px",
                    "padding": "20px",
                    "marginBottom": "20px",
                    "boxShadow": "0 2px 8px rgba(0,0,0,0.1)",
                },
            ),

            # 配置面板
            html.Div(
                children=[
                    html.H4("⚙️ 分析配置", style={"marginBottom": "15px"}),
                    dbc.Row([
                        dbc.Col([
                            html.Label("计费容忍度 (分钟)", style={"fontSize": "14px", "color": "#666"}),
                            dcc.Slider(id="billing-tolerance", min=5, max=120, step=5, value=30,
                                       marks={i: f"{i}" for i in range(5, 125, 20)}),
                        ], width=3),
                        dbc.Col([
                            html.Label("护理容忍度 (分钟)", style={"fontSize": "14px", "color": "#666"}),
                            dcc.Slider(id="nursing-tolerance", min=15, max=240, step=15, value=60,
                                       marks={i: f"{i}" for i in range(15, 255, 30)}),
                        ], width=3),
                        dbc.Col([
                            html.Label("检验容忍度 (分钟)", style={"fontSize": "14px", "color": "#666"}),
                            dcc.Slider(id="lab-tolerance", min=30, max=480, step=30, value=240,
                                       marks={i: f"{i}" for i in range(30, 510, 60)}),
                        ], width=3),
                        dbc.Col([
                            html.Button(
                                "🔍 开始分析",
                                id="run-analysis-btn",
                                n_clicks=0,
                                style={
                                    "marginTop": "25px",
                                    "backgroundColor": "#2196F3",
                                    "color": "white",
                                    "border": "none",
                                    "padding": "10px 30px",
                                    "borderRadius": "5px",
                                    "fontSize": "16px",
                                },
                            ),
                        ], width=3),
                    ]),
                    dbc.Row([
                        dbc.Col([
                            html.Label("时间范围筛选", style={"fontSize": "14px", "color": "#666", "marginTop": "10px"}),
                            dcc.DatePickerRange(
                                id="time-range-filter",
                                start_date_placeholder_text="开始日期",
                                end_date_placeholder_text="结束日期",
                                clearable=True,
                                style={"width": "100%"},
                            ),
                        ], width=4),
                        dbc.Col([
                            html.Label("患者ID筛选", style={"fontSize": "14px", "color": "#666", "marginTop": "10px"}),
                            dcc.Dropdown(
                                id="patient-filter",
                                placeholder="全部患者",
                                multi=True,
                                style={"width": "100%"},
                            ),
                        ], width=4),
                        dbc.Col([
                            html.Label("系统筛选", style={"fontSize": "14px", "color": "#666", "marginTop": "10px"}),
                            dcc.Dropdown(
                                id="system-filter",
                                options=[
                                    {"label": "全部", "value": "all"},
                                    {"label": "HIS 医嘱", "value": "his"},
                                    {"label": "计费", "value": "billing"},
                                    {"label": "护理", "value": "nursing"},
                                    {"label": "检验", "value": "lab"},
                                ],
                                value="all",
                                clearable=False,
                                style={"width": "100%"},
                            ),
                        ], width=4),
                    ]),
                ],
                style={
                    "backgroundColor": "white",
                    "borderRadius": "8px",
                    "padding": "20px",
                    "marginBottom": "20px",
                    "boxShadow": "0 2px 8px rgba(0,0,0,0.1)",
                },
            ),

            # 标签页切换
            dcc.Tabs(
                id="main-tabs",
                value="overview",
                children=[
                    # 概览标签页
                    dcc.Tab(
                        label="📊 概览",
                        value="overview",
                        children=[
                            # 数据源记录数统计
                            html.Div(
                                id="overview-source-stats",
                                children=[
                                    html.H4("📁 数据源统计", style={"marginBottom": "15px"}),
                                    dbc.Row([
                                        dbc.Col(metric_card("HIS 医嘱", "0", "🏥", "#2196F3"), width=3),
                                        dbc.Col(metric_card("计费记录", "0", "💰", "#4CAF50"), width=3),
                                        dbc.Col(metric_card("护理记录", "0", "👩‍⚕️", "#FF9800"), width=3),
                                        dbc.Col(metric_card("检验结果", "0", "🧪", "#9C27B0"), width=3),
                                    ]),
                                ],
                                style={
                                    "backgroundColor": "white",
                                    "borderRadius": "8px",
                                    "padding": "20px",
                                    "marginBottom": "20px",
                                    "marginTop": "20px",
                                    "boxShadow": "0 2px 8px rgba(0,0,0,0.1)",
                                },
                            ),

                            # 时间范围和患者统计
                            html.Div(
                                id="overview-range-stats",
                                children=[
                                    html.H4("📅 数据范围", style={"marginBottom": "15px"}),
                                    dbc.Row([
                                        dbc.Col(
                                            dbc.Card(
                                                dbc.CardBody([
                                                    html.Div("最早记录时间", style={"color": "#666", "fontSize": "14px"}),
                                                    html.Div(id="earliest-record-time", children="--", style={"fontSize": "20px", "fontWeight": "bold", "color": "#2196F3"}),
                                                ]),
                                            ),
                                            width=4,
                                        ),
                                        dbc.Col(
                                            dbc.Card(
                                                dbc.CardBody([
                                                    html.Div("最晚记录时间", style={"color": "#666", "fontSize": "14px"}),
                                                    html.Div(id="latest-record-time", children="--", style={"fontSize": "20px", "fontWeight": "bold", "color": "#F44336"}),
                                                ]),
                                            ),
                                            width=4,
                                        ),
                                        dbc.Col(
                                            dbc.Card(
                                                dbc.CardBody([
                                                    html.Div("时间跨度", style={"color": "#666", "fontSize": "14px"}),
                                                    html.Div(id="time-span", children="--", style={"fontSize": "20px", "fontWeight": "bold", "color": "#FF9800"}),
                                                ]),
                                            ),
                                            width=4,
                                        ),
                                    ]),
                                    html.Div(style={"marginBottom": "15px"}),
                                    dbc.Row([
                                        dbc.Col(
                                            dbc.Card(
                                                dbc.CardBody([
                                                    html.Div("患者数量", style={"color": "#666", "fontSize": "14px"}),
                                                    html.Div(id="total-patients", children="0", style={"fontSize": "32px", "fontWeight": "bold", "color": "#4CAF50"}),
                                                ]),
                                            ),
                                            width=4,
                                        ),
                                        dbc.Col(
                                            dbc.Card(
                                                dbc.CardBody([
                                                    html.Div("总事件数", style={"color": "#666", "fontSize": "14px"}),
                                                    html.Div(id="total-events-overview", children="0", style={"fontSize": "32px", "fontWeight": "bold", "color": "#2196F3"}),
                                                ]),
                                            ),
                                            width=4,
                                        ),
                                        dbc.Col(
                                            dbc.Card(
                                                dbc.CardBody([
                                                    html.Div("匹配对数", style={"color": "#666", "fontSize": "14px"}),
                                                    html.Div(id="matched-pairs-overview", children="0", style={"fontSize": "32px", "fontWeight": "bold", "color": "#FF9800"}),
                                                ]),
                                            ),
                                            width=4,
                                        ),
                                    ]),
                                ],
                                style={
                                    "backgroundColor": "white",
                                    "borderRadius": "8px",
                                    "padding": "20px",
                                    "marginBottom": "20px",
                                    "boxShadow": "0 2px 8px rgba(0,0,0,0.1)",
                                },
                            ),

                            # 异常比例摘要
                            html.Div(
                                id="overview-anomaly-summary",
                                children=[
                                    html.H4("⚠️ 异常比例摘要", style={"marginBottom": "15px"}),
                                    dbc.Row([
                                        dbc.Col(metric_card("异常总数", "0", "⚠️", "#F44336"), width=3),
                                        dbc.Col(metric_card("异常比例", "0%", "📈", "#FF9800"), width=3),
                                        dbc.Col(metric_card("高严重度", "0", "🔴", "#E91E63"), width=3),
                                        dbc.Col(metric_card("待处理", "0", "📋", "#607D8B"), width=3),
                                    ]),
                                    html.Div(style={"marginBottom": "15px"}),
                                    html.H5("异常类型分布", style={"marginBottom": "10px"}),
                                    dbc.Row([
                                        dbc.Col(metric_card("缺失 (GAP)", "0", "📭", "#FF9800"), width=4),
                                        dbc.Col(metric_card("矛盾 (CONTRADICTION)", "0", "⚡", "#F44336"), width=4),
                                        dbc.Col(metric_card("延迟 (DELAY)", "0", "⏰", "#2196F3"), width=4),
                                    ]),
                                ],
                                style={
                                    "backgroundColor": "white",
                                    "borderRadius": "8px",
                                    "padding": "20px",
                                    "marginBottom": "20px",
                                    "boxShadow": "0 2px 8px rgba(0,0,0,0.1)",
                                },
                            ),
                        ],
                    ),

                    # 详情标签页
                    dcc.Tab(
                        label="🔍 详情",
                        value="detail",
                        children=[
                            # 统计卡片区域
                            html.Div(
                                id="stats-cards",
                                children=[
                                    dbc.Row([
                                        dbc.Col(metric_card("总事件数", "0", "📋", "#2196F3"), width=3),
                                        dbc.Col(metric_card("患者数", "0", "👤", "#4CAF50"), width=3),
                                        dbc.Col(metric_card("匹配对数", "0", "🔗", "#FF9800"), width=3),
                                        dbc.Col(metric_card("异常数", "0", "⚠️", "#F44336"), width=3),
                                    ]),
                                ],
                                style={
                                    "backgroundColor": "white",
                                    "borderRadius": "8px",
                                    "padding": "20px",
                                    "marginBottom": "20px",
                                    "marginTop": "20px",
                                    "boxShadow": "0 2px 8px rgba(0,0,0,0.1)",
                                },
                            ),

                            # 异常类型分布
                            html.Div(
                                id="anomaly-summary",
                                children=[
                                    html.H4("📊 异常分布", style={"marginBottom": "15px"}),
                                    dbc.Row([
                                        dbc.Col(metric_card("缺失 (GAP)", "0", "📭", "#FF9800"), width=4),
                                        dbc.Col(metric_card("矛盾 (CONTRADICTION)", "0", "⚡", "#F44336"), width=4),
                                        dbc.Col(metric_card("延迟 (DELAY)", "0", "⏰", "#2196F3"), width=4),
                                    ]),
                                ],
                                style={
                                    "backgroundColor": "white",
                                    "borderRadius": "8px",
                                    "padding": "20px",
                                    "marginBottom": "20px",
                                    "boxShadow": "0 2px 8px rgba(0,0,0,0.1)",
                                },
                            ),

                            # 时间轴可视化
                            html.Div(
                                id="timeline-section",
                                children=[
                                    html.H4("📈 时间轴可视化", style={"marginBottom": "15px"}),
                                    dcc.Graph(
                                        id="timeline-chart",
                                        figure=go.Figure(),
                                        config={
                                            "displayModeBar": True,
                                            "scrollZoom": True,
                                            "responsive": True,
                                            "modeBarButtonsToRemove": ["lasso2d", "select2d"],
                                        },
                                        style={"height": "500px"},
                                    ),
                                    html.Div(
                                        id="timeline-legend",
                                        children=[
                                            html.Span("● HIS 医嘱 ", style={"color": "#2196F3", "fontWeight": "bold"}),
                                            html.Span("● 计费 ", style={"color": "#4CAF50", "fontWeight": "bold"}),
                                            html.Span("● 护理 ", style={"color": "#FF9800", "fontWeight": "bold"}),
                                            html.Span("● 检验 ", style={"color": "#9C27B0", "fontWeight": "bold"}),
                                            html.Span("  |  ", style={"color": "#ccc"}),
                                            html.Span("● 异常事件 ", style={"color": "#F44336", "fontWeight": "bold"}),
                                        ],
                                        style={"textAlign": "center", "marginTop": "10px", "fontSize": "14px"},
                                    ),
                                ],
                                style={
                                    "backgroundColor": "white",
                                    "borderRadius": "8px",
                                    "padding": "20px",
                                    "marginBottom": "20px",
                                    "boxShadow": "0 2px 8px rgba(0,0,0,0.1)",
                                },
                            ),

                            # 异常详情面板
                            html.Div(
                                id="anomaly-detail-section",
                                children=[
                                    html.H4("🔍 异常详情", style={"marginBottom": "15px"}),
                                    # 筛选控制
                                    dbc.Row([
                                        dbc.Col([
                                            html.Label("异常类型", style={"fontSize": "14px", "color": "#666"}),
                            dcc.Dropdown(
                                id="anomaly-type-filter",
                                options=[
                                    {"label": "全部类型", "value": "all"},
                                    {"label": "缺失 (GAP)", "value": "GAP"},
                                    {"label": "矛盾 (CONTRADICTION)", "value": "CONTRADICTION"},
                                    {"label": "延迟 (DELAY)", "value": "DELAY"},
                                ],
                                value="all",
                                clearable=False,
                                style={"width": "100%"},
                            ),
                        ], width=3),
                        dbc.Col([
                            html.Label("患者ID", style={"fontSize": "14px", "color": "#666"}),
                            dcc.Dropdown(
                                id="anomaly-patient-filter",
                                placeholder="全部患者",
                                multi=True,
                                style={"width": "100%"},
                            ),
                        ], width=3),
                        dbc.Col([
                            html.Label("严重度", style={"fontSize": "14px", "color": "#666"}),
                            dcc.RangeSlider(
                                id="severity-filter",
                                min=1,
                                max=10,
                                step=1,
                                value=[1, 10],
                                marks={i: str(i) for i in range(1, 11)},
                                tooltip={"placement": "bottom", "always_visible": True},
                            ),
                        ], width=4),
                        dbc.Col([
                            html.Div([
                                html.Button(
                                    "🔄 刷新",
                                    id="refresh-btn",
                                    n_clicks=0,
                                    style={
                                        "marginTop": "25px",
                                        "backgroundColor": "#607D8B",
                                        "color": "white",
                                        "border": "none",
                                        "padding": "8px 20px",
                                        "borderRadius": "5px",
                                        "fontSize": "14px",
                                        "marginRight": "10px",
                                    },
                                ),
                                html.Button(
                                    "📥 CSV",
                                    id="export-csv-btn",
                                    n_clicks=0,
                                    style={
                                        "marginTop": "25px",
                                        "backgroundColor": "#4CAF50",
                                        "color": "white",
                                        "border": "none",
                                        "padding": "8px 20px",
                                        "borderRadius": "5px",
                                        "fontSize": "14px",
                                        "marginRight": "10px",
                                    },
                                ),
                                html.Button(
                                    "📊 HTML",
                                    id="export-html-btn",
                                    n_clicks=0,
                                    style={
                                        "marginTop": "25px",
                                        "backgroundColor": "#FF9800",
                                        "color": "white",
                                        "border": "none",
                                        "padding": "8px 20px",
                                        "borderRadius": "5px",
                                        "fontSize": "14px",
                                    },
                                ),
                            ]),
                        ], width=2),
                    ]),
                    html.Div(style={"marginBottom": "15px"}),
                    # 异常详情表格
                    dash_table.DataTable(
                        id="anomaly-table",
                        columns=[
                            {"name": "类型", "id": "type_label", "type": "text"},
                            {"name": "患者ID", "id": "patient_id", "type": "text"},
                            {"name": "严重度", "id": "severity", "type": "numeric"},
                            {"name": "严重度标签", "id": "severity_label", "type": "text"},
                            {"name": "时间差(分钟)", "id": "time_diff_minutes", "type": "numeric"},
                            {"name": "系统对", "id": "system_pair", "type": "text"},
                            {"name": "描述", "id": "description", "type": "text"},
                            {"name": "主事件", "id": "primary_event_id", "type": "text"},
                            {"name": "匹配事件", "id": "matched_event_id", "type": "text"},
                        ],
                        data=[],
                        sort_action="native",
                        sort_mode="multi",
                        filter_action="native",
                        page_action="native",
                        page_size=10,
                        style_table={
                            "overflowX": "auto",
                            "maxHeight": "400px",
                        },
                        style_cell={
                            "textAlign": "left",
                            "padding": "10px",
                            "fontSize": "13px",
                        },
                        style_header={
                            "backgroundColor": "#f8f9fa",
                            "fontWeight": "bold",
                            "borderBottom": "2px solid #dee2e6",
                        },
                        style_data_conditional=[
                            {
                                "if": {"filter_query": "{type_label} = '缺失 (GAP)'"},
                                "backgroundColor": "rgba(255, 152, 0, 0.1)",
                            },
                            {
                                "if": {"filter_query": "{type_label} = '矛盾 (CONTRADICTION)'"},
                                "backgroundColor": "rgba(244, 67, 54, 0.1)",
                            },
                            {
                                "if": {"filter_query": "{type_label} = '延迟 (DELAY)'"},
                                "backgroundColor": "rgba(33, 150, 243, 0.1)",
                            },
                            {
                                "if": {"column_id": "severity", "filter_query": "{severity} >= 7"},
                                "fontWeight": "bold",
                                "color": "#F44336",
                            },
                        ],
                        tooltip_data=None,
                        tooltip_duration=None,
                    ),
                    # 导出状态
                    html.Div(
                        id="export-status",
                        style={"marginTop": "10px", "fontSize": "14px"},
                    ),
                ],
                style={
                    "backgroundColor": "white",
                    "borderRadius": "8px",
                    "padding": "20px",
                    "marginBottom": "20px",
                    "boxShadow": "0 2px 8px rgba(0,0,0,0.1)",
                },
            ),
                        ],  # closes dcc.Tab children
                    ),  # closes dcc.Tab (detail)
                ],  # closes dcc.Tabs children
            ),  # closes dcc.Tabs

            # 数据存储
            dcc.Store(id="stored-data", storage_type="memory"),
            dcc.Store(id="stored-anomalies", storage_type="memory"),
            dcc.Store(id="stored-alignment", storage_type="memory"),
            dcc.Store(id="stored-events", storage_type="memory"),
            dcc.Store(id="stored-anomalies-original", storage_type="memory"),
            dcc.Store(id="selected-anomaly", storage_type="memory"),

            # 加载状态
            dcc.Loading(
                id="loading",
                type="circle",
                children=html.Div(id="loading-output"),
                fullscreen=True,
                style={"backgroundColor": "rgba(255,255,255,0.8)"},
            ),
        ],
    )


def metric_card(label: str, value: str, icon: str, color: str) -> dbc.Card:
    """
    创建指标卡片

    Args:
        label: 指标标签
        value: 指标值
        icon: 图标
        color: 颜色

    Returns:
        dbc.Card: 指标卡片组件
    """
    return dbc.Card(
        dbc.CardBody([
            html.Div(
                children=[
                    html.Span(icon, style={"fontSize": "24px", "marginRight": "10px"}),
                    html.Span(value, style={"fontSize": "32px", "fontWeight": "bold", "color": color}),
                ],
                style={"textAlign": "center"},
            ),
            html.Div(
                label,
                style={"textAlign": "center", "color": "#666", "marginTop": "5px", "fontSize": "14px"},
            ),
        ]),
        style={"textAlign": "center", "border": "none", "boxShadow": "0 1px 4px rgba(0,0,0,0.1)"},
    )


def parse_uploaded_files(contents: list, filenames: list) -> dict:
    """
    解析上传的文件内容

    Args:
        contents: 文件内容列表
        filenames: 文件名列表

    Returns:
        dict: 解析后的数据
    """
    import base64
    import json
    import csv
    from io import StringIO

    data = {"files": [], "parsed": {}}

    for content, filename in zip(contents, filenames):
        data["files"].append(filename)

        # 解析文件类型
        if filename.endswith(".csv"):
            # 解析 CSV
            content_type, content_string = content.split(",")
            decoded = base64.b64decode(content_string).decode("utf-8")
            reader = csv.DictReader(StringIO(decoded))
            data["parsed"][filename] = list(reader)
        elif filename.endswith(".json"):
            # 解析 JSON
            content_type, content_string = content.split(",")
            decoded = base64.b64decode(content_string).decode("utf-8")
            data["parsed"][filename] = json.loads(decoded)

    return data


def parse_csv_to_events(csv_data: list, source_system: str) -> list:
    """
    将CSV数据解析为Event对象列表

    Args:
        csv_data: CSV解析后的字典列表
        source_system: 来源系统标识 (his/billing/nursing/lab)

    Returns:
        Event对象列表
    """
    from datetime import datetime, timezone

    events = []

    def parse_datetime(dt_str):
        if not dt_str or not str(dt_str).strip():
            return None
        dt_str = str(dt_str).strip()
        formats = [
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d %H:%M",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%dT%H:%M:%S.%f",
        ]
        for fmt in formats:
            try:
                dt = datetime.strptime(dt_str, fmt)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt
            except ValueError:
                continue
        try:
            dt = datetime.fromisoformat(dt_str)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except ValueError:
            pass
        return None

    for i, row in enumerate(csv_data):
        if source_system == "his":
            exec_time = parse_datetime(row.get("exec_time", ""))
            if not exec_time:
                continue
            status = str(row.get("status", "")).strip()
            if status not in ("已完成", "已执行", "完成"):
                continue
            event = Event(
                event_id=f"his_{row.get('order_id', i)}",
                patient_id=str(row.get("patient_id", "")),
                source_system="his",
                event_type=EventType.HIS_ORDER,
                timestamp=exec_time,
                metadata=dict(row),
            )
            events.append(event)

        elif source_system == "billing":
            billing_time = parse_datetime(row.get("billing_time", ""))
            if not billing_time:
                continue
            event = Event(
                event_id=f"billing_{row.get('billing_id', i)}",
                patient_id=str(row.get("patient_id", "")),
                source_system="billing",
                event_type=EventType.BILLING,
                timestamp=billing_time,
                metadata=dict(row),
            )
            events.append(event)

        elif source_system == "nursing":
            assessment_time = parse_datetime(row.get("assessment_time", ""))
            if not assessment_time:
                continue
            event = Event(
                event_id=f"nursing_{row.get('record_id', i)}",
                patient_id=str(row.get("patient_id", "")),
                source_system="nursing",
                event_type=EventType.NURSING,
                timestamp=assessment_time,
                metadata=dict(row),
            )
            events.append(event)

        elif source_system == "lab":
            report_time = parse_datetime(row.get("report_time", ""))
            if not report_time:
                continue
            event = Event(
                event_id=f"lab_{row.get('test_id', i)}",
                patient_id=str(row.get("patient_id", "")),
                source_system="lab",
                event_type=EventType.LAB,
                timestamp=report_time,
                metadata=dict(row),
            )
            events.append(event)

    return events


def render_timeline(events: list, anomalies: list, start_date=None, end_date=None,
                    patient_ids: list = None, system_filter: str = "all") -> go.Figure:
    """
    生成Plotly时间轴图表

    Args:
        events: Event对象列表
        anomalies: Anomaly对象列表
        start_date: 筛选开始日期
        end_date: 筛选结束日期
        patient_ids: 患者ID列表（None表示全部）
        system_filter: 系统筛选 (all/his/billing/nursing/lab)

    Returns:
        go.Figure: Plotly时间轴图表
    """
    # 系统颜色映射
    system_colors = {
        "his": "#2196F3",      # 蓝色
        "billing": "#4CAF50",  # 绿色
        "nursing": "#FF9800",  # 橙色
        "lab": "#9C27B0",      # 紫色
    }

    # 获取异常事件ID集合
    anomaly_event_ids = set()
    for a in anomalies:
        primary, matched = a.event_pair
        if primary:
            anomaly_event_ids.add(primary.event_id)
        if matched:
            anomaly_event_ids.add(matched.event_id)

    # 过滤事件
    filtered_events = []
    for e in events:
        # 系统筛选
        if system_filter != "all" and e.source_system != system_filter:
            continue
        # 患者筛选
        if patient_ids and e.patient_id not in patient_ids:
            continue
        # 日期筛选
        if start_date and e.timestamp < start_date:
            continue
        if end_date and e.timestamp > end_date:
            continue
        filtered_events.append(e)

    if not filtered_events:
        fig = go.Figure()
        fig.update_layout(
            title={"text": "暂无数据，请上传数据后进行分析", "x": 0.5},
            xaxis={"title": "时间"},
            yaxis={"title": "患者"},
        )
        return fig

    # 获取唯一患者ID并排序
    unique_patients = sorted(set(e.patient_id for e in filtered_events))
    patient_y = {p: i for i, p in enumerate(unique_patients)}

    # 创建图形
    fig = go.Figure()

    # 按系统分组添加事件
    for system, color in system_colors.items():
        system_events = [e for e in filtered_events if e.source_system == system]
        if not system_events:
            continue

        # 正常事件
        normal_events = [e for e in system_events if e.event_id not in anomaly_event_ids]
        # 异常事件
        anomalous_events = [e for e in system_events if e.event_id in anomaly_event_ids]

        # 添加正常事件
        if normal_events:
            fig.add_trace(go.Scatter(
                x=[e.timestamp for e in normal_events],
                y=[patient_y[e.patient_id] for e in normal_events],
                mode="markers",
                marker=dict(
                    size=12,
                    color=color,
                    symbol="circle",
                    opacity=0.8,
                ),
                name=f"{system.upper()}" if system == "his" else system.upper(),
                text=[f"{system.upper()}: {e.metadata.get('item_name', e.event_id)}<br>患者: {e.patient_id}<br>时间: {e.timestamp.strftime('%Y-%m-%d %H:%M')}"
                      for e in normal_events],
                hoverinfo="text",
                legendgroup=system,
            ))

        # 添加异常事件（红色高亮）
        if anomalous_events:
            fig.add_trace(go.Scatter(
                x=[e.timestamp for e in anomalous_events],
                y=[patient_y[e.patient_id] for e in anomalous_events],
                mode="markers",
                marker=dict(
                    size=16,
                    color="#F44336",
                    symbol="x",
                    line=dict(width=2, color="#F44336"),
                ),
                name=f"{system.upper() if system == 'his' else system.upper()} 异常",
                text=[f"⚠️ 异常事件<br>{system.upper()}: {e.metadata.get('item_name', e.event_id)}<br>患者: {e.patient_id}<br>时间: {e.timestamp.strftime('%Y-%m-%d %H:%M')}"
                      for e in anomalous_events],
                hoverinfo="text",
                legendgroup=f"{system}_anomaly",
                showlegend=True,
            ))

    # 更新布局
    fig.update_layout(
        title={
            "text": "跨系统事件时间轴",
            "x": 0.5,
            "font": {"size": 20},
        },
        xaxis={
            "title": "时间",
            "showgrid": True,
            "gridwidth": 1,
            "gridcolor": "#e0e0e0",
            "tickformat": "%m-%d<br>%H:%M",
        },
        yaxis={
            "title": "患者",
            "tickmode": "array",
            "tickvals": list(patient_y.values()),
            "ticktext": list(patient_y.keys()),
            "showgrid": True,
            "gridwidth": 1,
            "gridcolor": "#f0f0f0",
        },
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="center",
            x=0.5,
        ),
        hovermode="closest",
        plot_bgcolor="white",
        paper_bgcolor="white",
        height=max(500, len(unique_patients) * 60 + 150),
        margin=dict(l=80, r=40, t=80, b=100),
    )

    return fig


def _anomalies_to_table_format(anomalies_data: list) -> list:
    """
    将异常数据转换为表格格式

    Args:
        anomalies_data: 异常数据字典列表

    Returns:
        表格格式的异常数据列表
    """
    TYPE_LABELS = {
        "GAP": "缺失 (GAP)",
        "CONTRADICTION": "矛盾 (CONTRADICTION)",
        "DELAY": "延迟 (DELAY)",
    }
    SEVERITY_LABELS = {
        1: "极低", 2: "很低", 3: "低", 4: "较低",
        5: "中等", 6: "较高", 7: "高", 8: "很高", 9: "极高", 10: "极高"
    }

    table_data = []
    for a in anomalies_data:
        primary_dict = a.get("primary_event", {})
        matched_dict = a.get("matched_event", {})

        # 时间差处理
        time_diff = a.get("time_diff")
        if time_diff is not None:
            time_diff_minutes = int(time_diff.total_seconds() / 60) if hasattr(time_diff, 'total_seconds') else time_diff
        else:
            time_diff_minutes = None

        # 系统对
        system_pair = a.get("system_pair", [])
        system_pair_str = f"{system_pair[0]}->{system_pair[1]}" if len(system_pair) >= 2 else str(system_pair)

        # 主事件ID
        primary_id = primary_dict.get("event_id", "") if primary_dict else ""
        matched_id = matched_dict.get("event_id", "") if matched_dict else ""

        table_data.append({
            "type": a.get("type", ""),
            "type_label": TYPE_LABELS.get(a.get("type", ""), a.get("type", "")),
            "patient_id": a.get("patient_id", ""),
            "severity": a.get("severity", 1),
            "severity_label": SEVERITY_LABELS.get(a.get("severity", 1), "未知"),
            "time_diff_minutes": time_diff_minutes,
            "system_pair": system_pair_str,
            "description": a.get("description", ""),
            "primary_event_id": primary_id,
            "matched_event_id": matched_id,
            "primary_event": primary_dict,
            "matched_event": matched_dict,
        })
    return table_data


def _generate_csv_content(anomalies_data: list) -> str:
    """
    生成CSV格式的异常报告

    Args:
        anomalies_data: 原始异常数据列表

    Returns:
        CSV格式字符串
    """
    import csv
    from io import StringIO

    TYPE_LABELS = {
        "GAP": "缺失 (GAP)",
        "CONTRADICTION": "矛盾 (CONTRADICTION)",
        "DELAY": "延迟 (DELAY)",
    }
    SEVERITY_LABELS = {
        1: "极低", 2: "很低", 3: "低", 4: "较低",
        5: "中等", 6: "较高", 7: "高", 8: "很高", 9: "极高", 10: "极高"
    }

    output = StringIO()
    writer = csv.writer(output)

    # 写入表头
    writer.writerow([
        "类型", "类型标签", "患者ID", "严重度", "严重度标签",
        "时间差(分钟)", "系统对", "描述", "主事件ID", "匹配事件ID"
    ])

    # 写入数据
    for a in anomalies_data:
        primary_dict = a.get("primary_event", {})
        matched_dict = a.get("matched_event", {})

        time_diff = a.get("time_diff")
        if time_diff is not None:
            time_diff_minutes = int(time_diff.total_seconds() / 60) if hasattr(time_diff, 'total_seconds') else time_diff
        else:
            time_diff_minutes = ""

        system_pair = a.get("system_pair", [])
        system_pair_str = f"{system_pair[0]}->{system_pair[1]}" if len(system_pair) >= 2 else str(system_pair)

        writer.writerow([
            a.get("type", ""),
            TYPE_LABELS.get(a.get("type", ""), a.get("type", "")),
            a.get("patient_id", ""),
            a.get("severity", ""),
            SEVERITY_LABELS.get(a.get("severity", ""), ""),
            time_diff_minutes,
            system_pair_str,
            a.get("description", ""),
            primary_dict.get("event_id", "") if primary_dict else "",
            matched_dict.get("event_id", "") if matched_dict else "",
        ])

    return output.getvalue()


def _generate_html_content(anomalies_data: list, stats: dict = None) -> str:
    """
    生成HTML格式的异常报告

    Args:
        anomalies_data: 原始异常数据列表
        stats: 统计数据字典

    Returns:
        HTML格式字符串
    """
    TYPE_LABELS = {
        "GAP": "缺失 (GAP)",
        "CONTRADICTION": "矛盾 (CONTRADICTION)",
        "DELAY": "延迟 (DELAY)",
    }
    SEVERITY_LABELS = {
        1: "极低", 2: "很低", 3: "低", 4: "较低",
        5: "中等", 6: "较高", 7: "高", 8: "很高", 9: "极高", 10: "极高"
    }

    # 按类型统计
    gap_count = sum(1 for a in anomalies_data if a.get("type") == "GAP")
    contradiction_count = sum(1 for a in anomalies_data if a.get("type") == "CONTRADICTION")
    delay_count = sum(1 for a in anomalies_data if a.get("type") == "DELAY")

    # 生成表格行
    rows = []
    for i, a in enumerate(anomalies_data):
        primary_dict = a.get("primary_event", {})
        matched_dict = a.get("matched_event", {})

        time_diff = a.get("time_diff")
        if time_diff is not None:
            time_diff_minutes = int(time_diff.total_seconds() / 60) if hasattr(time_diff, 'total_seconds') else time_diff
        else:
            time_diff_minutes = ""

        system_pair = a.get("system_pair", [])
        system_pair_str = f"{system_pair[0]}→{system_pair[1]}" if len(system_pair) >= 2 else str(system_pair)

        type_label = TYPE_LABELS.get(a.get("type", ""), a.get("type", ""))
        severity = a.get("severity", 1)
        severity_label = SEVERITY_LABELS.get(severity, "未知")

        # 根据类型设置行颜色
        if a.get("type") == "GAP":
            row_color = "rgba(255, 152, 0, 0.1)"
        elif a.get("type") == "CONTRADICTION":
            row_color = "rgba(244, 67, 54, 0.1)"
        elif a.get("type") == "DELAY":
            row_color = "rgba(33, 150, 243, 0.1)"
        else:
            row_color = ""

        rows.append(f"""
        <tr style="background-color: {row_color};">
            <td>{type_label}</td>
            <td>{a.get('patient_id', '')}</td>
            <td style="color: {'#F44336' if severity >= 7 else 'inherit'}; font-weight: {'bold' if severity >= 7 else 'normal'}">{severity}</td>
            <td>{severity_label}</td>
            <td>{time_diff_minutes}</td>
            <td>{system_pair_str}</td>
            <td>{a.get('description', '')}</td>
            <td>{primary_dict.get('event_id', '')}</td>
            <td>{matched_dict.get('event_id', '')}</td>
        </tr>
        """)

    html_content = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>异常检测报告 - 跨系统事件时间轴对齐</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif; padding: 20px; background-color: #f5f5f5; }}
        .container {{ max-width: 1400px; margin: 0 auto; background-color: white; padding: 30px; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); }}
        h1 {{ color: #2196F3; border-bottom: 3px solid #2196F3; padding-bottom: 15px; }}
        .stats {{ display: flex; gap: 20px; margin-bottom: 30px; }}
        .stat-card {{ flex: 1; padding: 20px; border-radius: 8px; text-align: center; }}
        .stat-card.blue {{ background-color: rgba(33, 150, 243, 0.1); }}
        .stat-card.orange {{ background-color: rgba(255, 152, 0, 0.1); }}
        .stat-card.red {{ background-color: rgba(244, 67, 54, 0.1); }}
        .stat-card.purple {{ background-color: rgba(156, 39, 176, 0.1); }}
        .stat-value {{ font-size: 36px; font-weight: bold; }}
        .stat-label {{ font-size: 14px; color: #666; margin-top: 5px; }}
        table {{ width: 100%; border-collapse: collapse; margin-top: 20px; }}
        th {{ background-color: #f8f9fa; padding: 12px; text-align: left; border-bottom: 2px solid #dee2e6; font-weight: bold; }}
        td {{ padding: 10px; border-bottom: 1px solid #dee2e6; }}
        tr:hover {{ background-color: #f5f5f5; }}
        .footer {{ margin-top: 30px; text-align: center; color: #999; font-size: 12px; }}
    </style>
</head>
<body>
    <div class="container">
        <h1>⚕️ 跨系统事件时间轴对齐 - 异常检测报告</h1>
        <p>生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>

        <div class="stats">
            <div class="stat-card blue">
                <div class="stat-value">{len(anomalies_data)}</div>
                <div class="stat-label">异常总数</div>
            </div>
            <div class="stat-card orange">
                <div class="stat-value">{gap_count}</div>
                <div class="stat-label">缺失 (GAP)</div>
            </div>
            <div class="stat-card red">
                <div class="stat-value">{contradiction_count}</div>
                <div class="stat-label">矛盾 (CONTRADICTION)</div>
            </div>
            <div class="stat-card purple">
                <div class="stat-value">{delay_count}</div>
                <div class="stat-label">延迟 (DELAY)</div>
            </div>
        </div>

        <h2>异常详情</h2>
        <table>
            <thead>
                <tr>
                    <th>类型</th>
                    <th>患者ID</th>
                    <th>严重度</th>
                    <th>严重度标签</th>
                    <th>时间差(分钟)</th>
                    <th>系统对</th>
                    <th>描述</th>
                    <th>主事件ID</th>
                    <th>匹配事件ID</th>
                </tr>
            </thead>
            <tbody>
                {"".join(rows)}
            </tbody>
        </table>

        <div class="footer">
            <p>跨系统事件时间轴对齐 explorer v{VERSION} | 由 Dash + Plotly 提供支持</p>
        </div>
    </div>
</body>
</html>"""
    return html_content


def register_callbacks(app: Dash) -> None:
    """
    注册应用回调函数

    Args:
        app: Dash 应用实例
    """

    @app.callback(
        [Output("upload-status", "children"),
         Output("stored-data", "data")],
        [Input("upload-data", "contents"),
         Input("upload-data", "filename")],
        prevent_initial_call=True,
    )
    def update_upload_status(contents, filenames):
        """更新上传状态"""
        if contents is None or filenames is None:
            raise PreventUpdate

        try:
            parsed_data = parse_uploaded_files(contents, filenames)
            file_count = len(parsed_data["files"])

            status = html.Div([
                html.Span(f"✅ 已上传 {file_count} 个文件: ", style={"color": "#4CAF50"}),
                html.Span(", ".join(parsed_data["files"]), style={"color": "#666"}),
            ])

            return status, parsed_data
        except Exception as e:
            return html.Div([html.Span(f"❌ 文件解析失败: {str(e)}", style={"color": "#F44336"})]), None

    @app.callback(
        [Output("stats-cards", "children"),
         Output("anomaly-summary", "children"),
         Output("stored-anomalies", "data"),
         Output("stored-anomalies-original", "data"),
         Output("stored-alignment", "data"),
         Output("stored-events", "data"),
         Output("patient-filter", "options"),
         Output("anomaly-patient-filter", "options"),
         Output("anomaly-table", "data"),
         Output("timeline-chart", "figure"),
         Output("loading-output", "children"),
         # 概览标签页输出
         Output("overview-source-stats", "children"),
         Output("earliest-record-time", "children"),
         Output("latest-record-time", "children"),
         Output("time-span", "children"),
         Output("total-patients", "children"),
         Output("total-events-overview", "children"),
         Output("matched-pairs-overview", "children"),
         Output("overview-anomaly-summary", "children"),
         ],
        [Input("run-analysis-btn", "n_clicks")],
        [State("stored-data", "data"),
         State("billing-tolerance", "value"),
         State("nursing-tolerance", "value"),
         State("lab-tolerance", "value")],
        prevent_initial_call=True,
    )
    def run_analysis(n_clicks, stored_data, billing_tol, nursing_tol, lab_tol):
        """执行分析"""
        if n_clicks == 0 or stored_data is None:
            raise PreventUpdate

        try:
            # 构建配置
            class Args:
                billing_tolerance_minutes = billing_tol
                nursing_tolerance_minutes = nursing_tol
                lab_tolerance_minutes = lab_tol
                config = None
                verbose = False

            args = Args()
            config = load_config(args=args)

            # 从 stored_data 加载数据到事件格式
            events_by_source = {}
            parsed = stored_data.get("parsed", {})

            # 识别文件类型并加载
            for filename, records in parsed.items():
                if not records:
                    continue
                fname_lower = filename.lower()
                if "his_order" in fname_lower or "his" in fname_lower:
                    events_by_source["his"] = parse_csv_to_events(records, "his")
                elif "billing" in fname_lower:
                    events_by_source["billing"] = parse_csv_to_events(records, "billing")
                elif "nursing" in fname_lower:
                    events_by_source["nursing"] = parse_csv_to_events(records, "nursing")
                elif "lab" in fname_lower:
                    events_by_source["lab"] = parse_csv_to_events(records, "lab")

            # 收集所有事件用于时间轴
            all_events = []
            for source_events in events_by_source.values():
                all_events.extend(source_events)

            if not all_events:
                # 没有有效数据
                stats_row = dbc.Row([
                    dbc.Col(metric_card("总事件数", "0", "📋", "#2196F3"), width=3),
                    dbc.Col(metric_card("患者数", "0", "👤", "#4CAF50"), width=3),
                    dbc.Col(metric_card("匹配对数", "0", "🔗", "#FF9800"), width=3),
                    dbc.Col(metric_card("异常数", "0", "⚠️", "#F44336"), width=3),
                ])
                anomaly_row = dbc.Row([
                    dbc.Col(metric_card("缺失 (GAP)", "0", "📭", "#FF9800"), width=4),
                    dbc.Col(metric_card("矛盾 (CONTRADICTION)", "0", "⚡", "#F44336"), width=4),
                    dbc.Col(metric_card("延迟 (DELAY)", "0", "⏰", "#2196F3"), width=4),
                ])
                # 概览标签页的空状态
                overview_source_stats = dbc.Row([
                    dbc.Col(metric_card("HIS 医嘱", "0", "🏥", "#2196F3"), width=3),
                    dbc.Col(metric_card("计费记录", "0", "💰", "#4CAF50"), width=3),
                    dbc.Col(metric_card("护理记录", "0", "👩‍⚕️", "#FF9800"), width=3),
                    dbc.Col(metric_card("检验结果", "0", "🧪", "#9C27B0"), width=3),
                ])
                overview_anomaly_summary = dbc.Row([
                    dbc.Col(metric_card("异常总数", "0", "⚠️", "#F44336"), width=3),
                    dbc.Col(metric_card("异常比例", "0%", "📈", "#FF9800"), width=3),
                    dbc.Col(metric_card("高严重度", "0", "🔴", "#E91E63"), width=3),
                    dbc.Col(metric_card("待处理", "0", "📋", "#607D8B"), width=3),
                ])
                return (
                    stats_row,
                    anomaly_row,
                    [],
                    [],
                    {},
                    [],
                    [],
                    [],
                    [],
                    go.Figure(),
                    "",
                    overview_source_stats,
                    "--",
                    "--",
                    "--",
                    "0",
                    "0",
                    "0",
                    overview_anomaly_summary,
                )

            # 运行对齐引擎
            aligner = TimeWindowAligner(config)
            alignment_result = aligner.align(events_by_source)

            # 运行异常检测
            detector = AnomalyDetector(config)
            anomalies = detector.detect(alignment_result)

            # 生成统计
            total_events = len(all_events)
            unique_patients = len(set(e.patient_id for e in all_events))
            matched_pairs = len(alignment_result.matched_pairs)
            total_anomalies = len(anomalies)

            # 异常分类统计
            gap_count = sum(1 for a in anomalies if a.type == AnomalyType.GAP)
            contradiction_count = sum(1 for a in anomalies if a.type == AnomalyType.CONTRADICTION)
            delay_count = sum(1 for a in anomalies if a.type == AnomalyType.DELAY)

            stats_row = dbc.Row([
                dbc.Col(metric_card("总事件数", str(total_events), "📋", "#2196F3"), width=3),
                dbc.Col(metric_card("患者数", str(unique_patients), "👤", "#4CAF50"), width=3),
                dbc.Col(metric_card("匹配对数", str(matched_pairs), "🔗", "#FF9800"), width=3),
                dbc.Col(metric_card("异常数", str(total_anomalies), "⚠️", "#F44336"), width=3),
            ])

            anomaly_row = dbc.Row([
                dbc.Col(metric_card("缺失 (GAP)", str(gap_count), "📭", "#FF9800"), width=4),
                dbc.Col(metric_card("矛盾 (CONTRADICTION)", str(contradiction_count), "⚡", "#F44336"), width=4),
                dbc.Col(metric_card("延迟 (DELAY)", str(delay_count), "⏰", "#2196F3"), width=4),
            ])

            # 生成患者列表
            patient_options = [{"label": p, "value": p} for p in sorted(set(e.patient_id for e in all_events))]

            # 序列化异常和事件用于存储
            anomalies_data = [a.to_dict() for a in anomalies]
            events_data = [e.to_dict() for e in all_events]
            alignment_data = alignment_result.to_dict()

            # 生成异常表格式数据
            anomaly_table_data = _anomalies_to_table_format(anomalies_data)

            # 生成异常患者列表
            anomaly_patient_options = [{"label": p, "value": p} for p in sorted(set(a["patient_id"] for a in anomalies_data))]

            # 生成时间轴
            timeline_fig = render_timeline(all_events, anomalies)

            # ===== 概览标签页统计数据 =====

            # 数据源记录数统计
            his_count = len(events_by_source.get("his", []))
            billing_count = len(events_by_source.get("billing", []))
            nursing_count = len(events_by_source.get("nursing", []))
            lab_count = len(events_by_source.get("lab", []))

            overview_source_stats = dbc.Row([
                dbc.Col(metric_card("HIS 医嘱", str(his_count), "🏥", "#2196F3"), width=3),
                dbc.Col(metric_card("计费记录", str(billing_count), "💰", "#4CAF50"), width=3),
                dbc.Col(metric_card("护理记录", str(nursing_count), "👩‍⚕️", "#FF9800"), width=3),
                dbc.Col(metric_card("检验结果", str(lab_count), "🧪", "#9C27B0"), width=3),
            ])

            # 时间范围统计
            if all_events:
                timestamps = [e.timestamp for e in all_events]
                earliest = min(timestamps)
                latest = max(timestamps)
                time_span_delta = latest - earliest

                # 计算时间跨度
                total_minutes = int(time_span_delta.total_seconds() / 60)
                if total_minutes < 60:
                    time_span_str = f"{total_minutes} 分钟"
                elif total_minutes < 1440:
                    hours = total_minutes // 60
                    mins = total_minutes % 60
                    time_span_str = f"{hours} 小时 {mins} 分钟" if mins > 0 else f"{hours} 小时"
                else:
                    days = total_minutes // 1440
                    hours = (total_minutes % 1440) // 60
                    time_span_str = f"{days} 天 {hours} 小时" if hours > 0 else f"{days} 天"

                earliest_str = earliest.strftime("%Y-%m-%d %H:%M")
                latest_str = latest.strftime("%Y-%m-%d %H:%M")
            else:
                earliest_str = "--"
                latest_str = "--"
                time_span_str = "--"

            # 异常比例统计
            anomaly_ratio = (total_anomalies / total_events * 100) if total_events > 0 else 0
            high_severity_count = sum(1 for a in anomalies if a.severity >= 7)
            pending_count = total_anomalies  # 待处理 = 总异常数

            overview_anomaly_summary = dbc.Row([
                dbc.Col(metric_card("异常总数", str(total_anomalies), "⚠️", "#F44336"), width=3),
                dbc.Col(metric_card("异常比例", f"{anomaly_ratio:.1f}%", "📈", "#FF9800"), width=3),
                dbc.Col(metric_card("高严重度", str(high_severity_count), "🔴", "#E91E63"), width=3),
                dbc.Col(metric_card("待处理", str(pending_count), "📋", "#607D8B"), width=3),
            ])

            # 概览标签页的异常类型分布（复用已计算的 gap_count 等）
            overview_anomaly_type_row = dbc.Row([
                dbc.Col(metric_card("缺失 (GAP)", str(gap_count), "📭", "#FF9800"), width=4),
                dbc.Col(metric_card("矛盾 (CONTRADICTION)", str(contradiction_count), "⚡", "#F44336"), width=4),
                dbc.Col(metric_card("延迟 (DELAY)", str(delay_count), "⏰", "#2196F3"), width=4),
            ])

            # 构建完整的概览异常摘要（包含类型分布）
            overview_anomaly_summary_full = html.Div(children=[
                dbc.Row([
                    dbc.Col(metric_card("异常总数", str(total_anomalies), "⚠️", "#F44336"), width=3),
                    dbc.Col(metric_card("异常比例", f"{anomaly_ratio:.1f}%", "📈", "#FF9800"), width=3),
                    dbc.Col(metric_card("高严重度", str(high_severity_count), "🔴", "#E91E63"), width=3),
                    dbc.Col(metric_card("待处理", str(pending_count), "📋", "#607D8B"), width=3),
                ]),
                html.Div(style={"marginBottom": "15px"}),
                html.H5("异常类型分布", style={"marginBottom": "10px"}),
                overview_anomaly_type_row,
            ])

            return (
                stats_row,
                anomaly_row,
                anomalies_data,
                anomalies_data,  # stored-anomalies-original
                alignment_data,
                events_data,
                patient_options,
                anomaly_patient_options,
                anomaly_table_data,
                timeline_fig,
                "",
                overview_source_stats,
                earliest_str,
                latest_str,
                time_span_str,
                str(unique_patients),
                str(total_events),
                str(matched_pairs),
                overview_anomaly_summary_full,
            )
        except Exception as e:
            import traceback
            return (
                html.Div(f"分析失败: {str(e)}"),
                html.Div(),
                [],
                [],
                {},
                [],
                [],
                [],
                [],
                go.Figure(),
                "",
                dbc.Row([
                    dbc.Col(metric_card("HIS 医嘱", "0", "🏥", "#2196F3"), width=3),
                    dbc.Col(metric_card("计费记录", "0", "💰", "#4CAF50"), width=3),
                    dbc.Col(metric_card("护理记录", "0", "👩‍⚕️", "#FF9800"), width=3),
                    dbc.Col(metric_card("检验结果", "0", "🧪", "#9C27B0"), width=3),
                ]),
                "--",
                "--",
                "--",
                "0",
                "0",
                "0",
                dbc.Row([
                    dbc.Col(metric_card("异常总数", "0", "⚠️", "#F44336"), width=3),
                    dbc.Col(metric_card("异常比例", "0%", "📈", "#FF9800"), width=3),
                    dbc.Col(metric_card("高严重度", "0", "🔴", "#E91E63"), width=3),
                    dbc.Col(metric_card("待处理", "0", "📋", "#607D8B"), width=3),
                ]),
            )

    @app.callback(
        Output("timeline-chart", "figure"),
        [Input("time-range-filter", "start_date"),
         Input("time-range-filter", "end_date"),
         Input("patient-filter", "value"),
         Input("system-filter", "value"),
         Input("run-analysis-btn", "n_clicks")],
        [State("stored-events", "data"),
         State("stored-anomalies", "data")],
    )
    def update_timeline(start_date, end_date, patient_ids, system_filter, n_clicks, events_data, anomalies_data):
        """根据筛选条件更新时间轴"""
        if events_data is None or not events_data:
            return go.Figure()

        try:
            # 重建 Event 和 Anomaly 对象
            from src.engine.anomaly import Anomaly, AnomalyType
            from datetime import datetime, timezone

            events = []
            for e_dict in events_data:
                ts = e_dict.get("timestamp")
                if isinstance(ts, str):
                    ts = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                event_type = EventType(e_dict.get("event_type", "his_order"))
                event = Event(
                    event_id=e_dict["event_id"],
                    patient_id=e_dict["patient_id"],
                    source_system=e_dict["source_system"],
                    event_type=event_type,
                    timestamp=ts,
                    metadata=e_dict.get("metadata", {}),
                )
                events.append(event)

            anomalies = []
            if anomalies_data:
                for a_dict in anomalies_data:
                    primary_dict = a_dict.get("primary_event")
                    matched_dict = a_dict.get("matched_event")

                    primary = None
                    matched = None

                    if primary_dict:
                        ts = primary_dict.get("timestamp")
                        if isinstance(ts, str):
                            ts = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                        primary = Event(
                            event_id=primary_dict["event_id"],
                            patient_id=primary_dict["patient_id"],
                            source_system=primary_dict["source_system"],
                            event_type=EventType(primary_dict.get("event_type", "his_order")),
                            timestamp=ts,
                            metadata=primary_dict.get("metadata", {}),
                        )

                    if matched_dict:
                        ts = matched_dict.get("timestamp")
                        if isinstance(ts, str):
                            ts = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                        matched = Event(
                            event_id=matched_dict["event_id"],
                            patient_id=matched_dict["patient_id"],
                            source_system=matched_dict["source_system"],
                            event_type=EventType(matched_dict.get("event_type", "his_order")),
                            timestamp=ts,
                            metadata=matched_dict.get("metadata", {}),
                        )

                    anomaly = Anomaly(
                        type=AnomalyType(a_dict["type"]),
                        patient_id=a_dict["patient_id"],
                        event_pair=(primary, matched),
                        time_diff=a_dict.get("time_diff"),
                        severity=a_dict.get("severity", 1),
                        description=a_dict.get("description", ""),
                        system_pair=tuple(a_dict.get("system_pair", [])),
                    )
                    anomalies.append(anomaly)

            # 转换日期
            start_dt = None
            end_dt = None
            if start_date:
                start_dt = datetime.fromisoformat(start_date)
            if end_date:
                end_dt = datetime.fromisoformat(end_date)

            # 患者筛选
            selected_patients = patient_ids if patient_ids else None

            return render_timeline(events, anomalies, start_dt, end_dt, selected_patients, system_filter)

        except Exception as e:
            return go.Figure()

    @app.callback(
        [Output("anomaly-table", "data"),
         Output("stored-anomalies", "data"),
         Output("anomaly-patient-filter", "value")],
        [Input("anomaly-type-filter", "value"),
         Input("anomaly-patient-filter", "value"),
         Input("severity-filter", "value"),
         Input("patient-filter", "value"),
         Input("stored-anomalies-original", "data")],
        prevent_initial_call=False,
    )
    def filter_anomaly_table(anomaly_type, anomaly_patient_ids, severity_range, config_patient_filter, original_data):
        """根据筛选条件过滤异常表格（支持配置面板和异常面板的联合过滤）"""
        if original_data is None or not original_data:
            return [], [], anomaly_patient_ids or []

        # 确定最终的患者筛选条件
        # 优先使用异常面板的患者筛选，其次使用配置面板的患者筛选
        effective_patient_filter = anomaly_patient_ids if anomaly_patient_ids else config_patient_filter

        # 如果有筛选条件，应用过滤
        filtered = []
        for a in original_data:
            # 类型筛选
            if anomaly_type != "all" and a.get("type") != anomaly_type:
                continue

            # 患者筛选（支持来自配置面板或异常面板的筛选）
            if effective_patient_filter and a.get("patient_id") not in effective_patient_filter:
                continue

            # 严重度筛选
            severity = a.get("severity", 1)
            if severity < severity_range[0] or severity > severity_range[1]:
                continue

            filtered.append(a)

        # 转换为表格格式
        table_data = _anomalies_to_table_format(filtered)
        return table_data, filtered, anomaly_patient_ids or []

    @app.callback(
        [Output("selected-anomaly", "data"),
         Output("export-status", "children")],
        [Input("anomaly-table", "active_cell")],
        [State("anomaly-table", "data"),
         State("stored-anomalies", "data")],
        prevent_initial_call=True,
    )
    def select_anomaly_row(active_cell, table_data, original_data):
        """点击异常表格行时选择异常"""
        if active_cell is None:
            return None, ""

        try:
            row_idx = active_cell.get("row")
            if row_idx is None or row_idx >= len(table_data):
                return None, ""

            selected = table_data[row_idx]
            return selected, ""
        except Exception as e:
            return None, f"选择失败: {str(e)}"

    @app.callback(
        Output("export-status", "children"),
        [Input("export-csv-btn", "n_clicks")],
        [State("stored-anomalies", "data")],
        prevent_initial_call=True,
    )
    def export_csv(n_clicks, anomalies_data):
        """导出CSV报告"""
        if n_clicks == 0 or anomalies_data is None or not anomalies_data:
            return ""

        try:
            csv_content = _generate_csv_content(anomalies_data)

            # 创建下载
            from dash import dcc, html
            return html.Div([
                html.A(
                    "📥 点击下载 CSV 报告",
                    id="csv-download-link",
                    download="anomaly_report.csv",
                    href=f"data:text/csv;base64,{__import__('base64').b64encode(csv_content.encode('utf-8')).decode()}",
                    target="_blank",
                    style={"color": "#4CAF50", "fontSize": "14px", "marginTop": "10px", "display": "inline-block"},
                ),
            ])
        except Exception as e:
            return html.Span(f"❌ CSV导出失败: {str(e)}", style={"color": "#F44336"})

    @app.callback(
        Output("export-status", "children", allow_duplicate=True),
        [Input("export-html-btn", "n_clicks")],
        [State("stored-anomalies", "data")],
        prevent_initial_call=True,
    )
    def export_html(n_clicks, anomalies_data):
        """导出HTML报告"""
        if n_clicks == 0 or anomalies_data is None or not anomalies_data:
            return ""

        try:
            html_content = _generate_html_content(anomalies_data)

            # 创建下载
            from dash import html
            return html.Div([
                html.A(
                    "📊 点击下载 HTML 报告",
                    id="html-download-link",
                    download="anomaly_report.html",
                    href=f"data:text/html;base64,{__import__('base64').b64encode(html_content.encode('utf-8')).decode()}",
                    target="_blank",
                    style={"color": "#FF9800", "fontSize": "14px", "marginTop": "10px", "display": "inline-block"},
                ),
            ])
        except Exception as e:
            return html.Span(f"❌ HTML导出失败: {str(e)}", style={"color": "#F44336"})

    @app.callback(
        [Output("run-analysis-btn", "n_clicks"),
         Output("anomaly-type-filter", "value"),
         Output("anomaly-patient-filter", "value"),
         Output("severity-filter", "value"),
         Output("export-status", "children", allow_duplicate=True)],
        [Input("refresh-btn", "n_clicks")],
        prevent_initial_call=True,
    )
    def refresh_analysis(n_clicks):
        """刷新分析"""
        if n_clicks == 0:
            raise PreventUpdate

        # 重置筛选条件并触发重新分析
        return 1, "all", [], [1, 10], ""


def main():
    """主入口"""
    import argparse

    parser = argparse.ArgumentParser(description="跨系统事件时间轴可视化 Web 应用")
    parser.add_argument("--port", type=int, default=8050, help="服务端口")
    parser.add_argument("--debug", action="store_true", help="调试模式")

    args = parser.parse_args()

    app = create_app()
    app.run(debug=args.debug, port=args.port)


if __name__ == "__main__":
    main()
