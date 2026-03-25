"""📈 时间趋势分析"""
import streamlit as st
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from utils.db import get_connection, get_posts_df, get_time_series, get_interaction_series, load_config
from utils.charts import apply_layout, COLOR_PRIMARY, COLOR_SUCCESS, COLOR_WARNING, COLOR_DANGER
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pandas as pd

st.markdown("### 📈 时间趋势分析")

config = load_config()
db_path = config.get("db_path", "weibo_ai_data/progress.db")
conn = get_connection(db_path)

if conn is None:
    st.error("⚠️ 未找到数据库文件。")
    st.stop()

# ==================== 页面级筛选 ====================
col1, col2, col3, col4 = st.columns(4)
with col1:
    granularity = st.selectbox("统计粒度", ["天", "小时", "周", "月"], index=0)
with col2:
    metrics = st.multiselect("统计指标", ["发布量", "点赞量", "转发量", "评论量"], default=["发布量", "点赞量"])
with col3:
    compare = st.selectbox("对比周期", ["无对比", "环比", "同比"])
with col4:
    date_range = st.date_input("自定义时间范围", value=[], key="trend_date")

st.markdown("---")

# ==================== 主趋势图 ====================
posts_df = get_posts_df(conn, limit=20000)

if posts_df.empty:
    st.warning("暂无数据。")
    st.stop()

# 按粒度聚合
if "发布时间" in posts_df.columns and not posts_df["发布时间"].isna().all():
    df = posts_df.dropna(subset=["发布时间"]).copy()
    if granularity == "小时":
        df["period"] = df["发布时间"].dt.floor("h")
    elif granularity == "周":
        df["period"] = df["发布时间"].dt.to_period("W").apply(lambda x: x.start_time)
    elif granularity == "月":
        df["period"] = df["发布时间"].dt.to_period("M").apply(lambda x: x.start_time)
    else:
        df["period"] = df["发布时间"].dt.date

    agg = df.groupby("period").agg(
        发布量=("mid", "count"),
        点赞量=("点赞数", "sum"),
        转发量=("转发数", "sum"),
        评论量=("评论数", "sum"),
    ).reset_index()
    agg["总互动量"] = agg["点赞量"] + agg["转发量"] + agg["评论量"]

    fig = make_subplots(specs=[[{"secondary_y": True}]])
    colors = {"发布量": COLOR_PRIMARY, "点赞量": COLOR_DANGER, "转发量": COLOR_WARNING, "评论量": COLOR_SUCCESS}
    for m in metrics:
        fig.add_trace(
            go.Scatter(x=agg["period"], y=agg[m], name=m,
                       line=dict(color=colors.get(m, COLOR_PRIMARY), width=2),
                       fill="tozeroy" if m == "发布量" else None,
                       fillcolor=f"rgba(22,93,255,0.08)" if m == "发布量" else None),
            secondary_y=(m != "发布量"),
        )

    # 异常峰值标注
    if "发布量" in metrics and len(agg) > 3:
        mean_val = agg["发布量"].mean()
        std_val = agg["发布量"].std()
        peaks = agg[agg["发布量"] > mean_val + 2 * std_val]
        if not peaks.empty:
            fig.add_trace(go.Scatter(
                x=peaks["period"], y=peaks["发布量"],
                mode="markers+text", name="异常峰值",
                marker=dict(color=COLOR_DANGER, size=10, symbol="diamond"),
                text=[f"峰值: {v}" for v in peaks["发布量"]],
                textposition="top center",
                textfont=dict(color=COLOR_DANGER, size=11),
            ), secondary_y=False)

    fig.update_yaxes(title_text="发布量", secondary_y=False)
    fig.update_yaxes(title_text="互动量", secondary_y=True)
    fig = apply_layout(fig, f"📈 微博数据趋势（按{granularity}统计）", height=480)
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": True})
else:
    st.info("帖子时间数据不可用")

st.markdown("---")

# ==================== 微博明细表格 ====================
st.markdown("#### 📋 微博明细")

search = st.text_input("🔍 搜索微博内容", key="trend_search")
filtered = posts_df.copy()
if search:
    filtered = filtered[filtered["内容"].astype(str).str.contains(search, na=False)]

st.dataframe(
    filtered[["发布时间", "账号昵称", "内容", "点赞数", "转发数", "评论数"]].head(200),
    use_container_width=True,
    height=400,
    column_config={
        "内容": st.column_config.TextColumn(width="large", max_chars=100),
        "点赞数": st.column_config.NumberColumn(format="%d"),
        "转发数": st.column_config.NumberColumn(format="%d"),
        "评论数": st.column_config.NumberColumn(format="%d"),
    }
)

# 导出按钮
csv = filtered.to_csv(index=False).encode("utf-8-sig")
st.download_button("📥 导出当前表格数据 (CSV)", csv, "微博数据.csv", "text/csv", key="trend_export")
