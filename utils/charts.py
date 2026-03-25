"""
图表工具模块 — Plotly 图表生成
"""
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pandas as pd
import numpy as np

# 配色方案
COLOR_PRIMARY = "#165DFF"
COLOR_SECONDARY = "#4080FF"
COLOR_SUCCESS = "#00B42A"
COLOR_WARNING = "#FF7D00"
COLOR_DANGER = "#F53F3F"
COLOR_GRAY = "#86909C"
COLOR_BG = "#F7F8FA"

COLOR_SEQUENCE = ["#165DFF", "#00B42A", "#FF7D00", "#F53F3F", "#722ED1", "#0FC6C2", "#F7BA1E", "#7A8BAE"]


def apply_layout(fig, title="", height=400):
    """统一布局样式"""
    fig.update_layout(
        title=dict(text=title, font=dict(size=16, color="#1D2129"), x=0.02) if title else None,
        height=height,
        margin=dict(l=40, r=20, t=50 if title else 20, b=40),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Arial, sans-serif", size=12, color="#4E5969"),
        legend=dict(
            orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1,
            font=dict(size=11)
        ),
        hoverlabel=dict(
            bgcolor="white", font_size=12,
            bordercolor="#E5E6EB"
        ),
    )
    fig.update_xaxes(
        gridcolor="#F2F3F5", zeroline=False,
        linecolor="#E5E6EB", ticks="outside"
    )
    fig.update_yaxes(
        gridcolor="#F2F3F5", zeroline=False,
        linecolor="#E5E6EB"
    )
    return fig


def kpi_card_html(label, value, change=None, icon="📊"):
    """生成 KPI 卡片 HTML"""
    change_html = ""
    if change is not None:
        color = COLOR_SUCCESS if change >= 0 else COLOR_DANGER
        arrow = "↑" if change >= 0 else "↓"
        change_html = f'<span style="color:{color};font-size:13px;font-weight:600;">{arrow} {abs(change):.1f}%</span>'
    return f"""
    <div style="
        background:#fff;border-radius:8px;padding:20px 24px;
        box-shadow:0 1px 2px rgba(0,0,0,0.06);border:1px solid #F2F3F5;
        height:100%;
    ">
        <div style="color:#86909C;font-size:13px;margin-bottom:8px;">{icon} {label}</div>
        <div style="font-size:28px;font-weight:700;color:#1D2129;line-height:1.2;">
            {value:,.0f}
        </div>
        <div style="margin-top:8px;">{change_html}</div>
    </div>
    """


def timeline_chart(df: pd.DataFrame, title="微博发布时间趋势"):
    """时间趋势折线图（双Y轴）"""
    if df.empty:
        return go.Figure()
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(
        go.Scatter(x=df["date"], y=df["post_count"], name="发布量",
                   fill="tozeroy", line=dict(color=COLOR_PRIMARY, width=2),
                   fillcolor="rgba(22,93,255,0.1)"),
        secondary_y=False,
    )
    if "likes" in df.columns:
        total = df["likes"] + df.get("reposts", 0) + df.get("comment_count", 0)
        fig.add_trace(
            go.Scatter(x=df["date"], y=total, name="总互动量",
                       line=dict(color=COLOR_WARNING, width=2, dash="dot")),
            secondary_y=True,
        )
    fig.update_yaxes(title_text="发布量", secondary_y=False, title_font=dict(color=COLOR_PRIMARY))
    fig.update_yaxes(title_text="总互动量", secondary_y=True, title_font=dict(color=COLOR_WARNING))
    fig.update_xaxes(title_text="日期")
    return apply_layout(fig, title, height=400)


def geo_heatmap(df: pd.DataFrame):
    """中国省级热力地图"""
    if df.empty:
        return go.Figure()
    # 标准化省份名称
    name_map = {}
    for p in df["province"]:
        clean = p.replace("省", "").replace("市", "").replace("自治区", "").replace("壮族", "").replace("回族", "").replace("维吾尔", "")
        name_map[p] = clean
    df["province_clean"] = df["province"].map(name_map)
    fig = px.choropleth(
        df, locations="province_clean", locationmode="geojson-id",
        color="count", color_continuous_scale=["#E8F3FF", "#165DFF"],
        hover_name="province",
        hover_data={"count": True, "province_clean": False},
    )
    fig.update_geos(
        visible=False,
        scope="asia",
        center=dict(lon=104, lat=35),
        projection_scale=4,
        showcoastlines=False,
        showland=False,
    )
    fig.update_layout(
        geo=dict(bgcolor="rgba(0,0,0,0)"),
    )
    return apply_layout(fig, "微博地域分布", height=450)


def geo_bar_chart(df: pd.DataFrame, top_n: int = 15):
    """地域分布柱状图（备用，兼容性更好）"""
    if df.empty:
        return go.Figure()
    df_top = df.head(top_n).iloc[::-1]
    fig = go.Figure(go.Bar(
        x=df_top["count"], y=df_top["province"],
        orientation="h",
        marker=dict(
            color=df_top["count"],
            colorscale=["#E8F3FF", "#165DFF"],
            line=dict(width=0)
        ),
        text=df_top["count"],
        textposition="outside",
        hovertemplate="%{y}: %{x} 条<extra></extra>"
    ))
    return apply_layout(fig, f"TOP{top_n} 地域分布", height=400)


def account_radar(user_data: dict):
    """单账号雷达图"""
    categories = ["粉丝数", "平均点赞", "平均转发", "平均评论", "互动率", "发博频率"]
    values = [
        user_data.get("followers_norm", 0),
        user_data.get("avg_likes_norm", 0),
        user_data.get("avg_reposts_norm", 0),
        user_data.get("avg_comments_norm", 0),
        user_data.get("interaction_rate_norm", 0),
        user_data.get("post_freq_norm", 0),
    ]
    fig = go.Figure()
    fig.add_trace(go.Scatterpolar(
        r=values + [values[0]],
        theta=categories + [categories[0]],
        fill="toself",
        fillcolor="rgba(22,93,255,0.15)",
        line=dict(color=COLOR_PRIMARY, width=2),
        name=user_data.get("name", "账号")
    ))
    fig.update_layout(
        polar=dict(
            radialaxis=dict(visible=True, range=[0, 1], gridcolor="#F2F3F5"),
            angularaxis=dict(gridcolor="#F2F3F5"),
            bgcolor="rgba(0,0,0,0)"
        ),
    )
    return apply_layout(fig, "账号能力雷达图", height=380)


def sentiment_pie(positive=0, neutral=0, negative=0):
    """评论情感分布饼图"""
    fig = go.Figure(go.Pie(
        labels=["正面", "中性", "负面"],
        values=[positive, neutral, negative],
        marker=dict(colors=[COLOR_SUCCESS, COLOR_GRAY, COLOR_DANGER]),
        hole=0.45,
        textinfo="percent+label",
        textfont=dict(size=12),
        hovertemplate="%{label}: %{value}条 (%{percent})<extra></extra>"
    ))
    fig.update_layout(
        annotations=[dict(text="情感", x=0.5, y=0.5, font_size=14, showarrow=False, font_color="#4E5969")]
    )
    return apply_layout(fig, "评论情感分布", height=320)


def interaction_bar(df: pd.DataFrame):
    """互动数据对比柱状图"""
    if df.empty:
        return go.Figure()
    fig = go.Figure()
    for col, color, name in [("总点赞", COLOR_DANGER, "点赞"), ("总转发", COLOR_PRIMARY, "转发"), ("总评论", COLOR_SUCCESS, "评论")]:
        if col in df.columns:
            fig.add_trace(go.Bar(
                x=df["昵称"], y=df[col], name=name,
                marker_color=color
            ))
    fig.update_layout(barmode="group")
    return apply_layout(fig, "账号互动数据对比", height=380)
