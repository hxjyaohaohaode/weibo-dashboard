"""🗺️ 地域分布分析"""
import streamlit as st
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from utils.db import get_connection, get_geo_data, get_posts_df, get_account_ranking, load_config
from utils.charts import apply_layout, geo_bar_chart, COLOR_PRIMARY
import plotly.express as px
import plotly.graph_objects as go
import pandas as pd

st.markdown("### 🗺️ 地域分布分析")

config = load_config()
db_path = config.get("db_path", "weibo_ai_data/progress.db")
conn = get_connection(db_path)

if conn is None:
    st.error("⚠️ 未找到数据库文件。")
    st.stop()

# ==================== 页面级筛选 ====================
col1, col2, col3 = st.columns(3)
with col1:
    metric = st.selectbox("统计指标", ["发布量", "点赞量", "评论量"], index=0)
with col2:
    view_mode = st.selectbox("视图模式", ["热力柱状图", "散点图"], index=0)
with col3:
    dimension = st.selectbox("维度", ["省级", "市级"], index=0)

st.markdown("---")

geo_df = get_geo_data(conn)
posts_df = get_posts_df(conn, limit=20000)

col_map, col_detail = st.columns([7, 3])

# ==================== 左侧：地图/图表 ====================
with col_map:
    if not geo_df.empty:
        if view_mode == "散点图":
            fig = go.Figure(go.Scatter(
                x=list(range(len(geo_df.head(30)))),
                y=geo_df.head(30)["count"],
                mode="markers+text",
                marker=dict(
                    size=geo_df.head(30)["count"] / geo_df.head(30)["count"].max() * 50 + 10,
                    color=geo_df.head(30)["count"],
                    colorscale=["#E8F3FF", "#165DFF"],
                    showscale=True,
                ),
                text=geo_df.head(30)["province"],
                textposition="top center",
                textfont=dict(size=10),
            ))
            fig = apply_layout(fig, f"📈 地域{metric}分布", height=450)
        else:
            fig = geo_bar_chart(geo_df, top_n=20)
            fig.update_layout(title=dict(text=f"📈 地域{metric}分布 TOP20", font=dict(size=16)))
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("暂无地域数据")

# ==================== 右侧：明细区 ====================
with col_detail:
    st.markdown("#### 🏆 地域 TOP20")
    if not geo_df.empty:
        display = geo_df.head(20).copy()
        display.index = range(1, len(display) + 1)
        display.columns = ["省份", "微博数"]
        st.dataframe(display, use_container_width=True, height=300)

    st.markdown("---")
    st.markdown("#### 👤 相关账号")
    if not posts_df.empty and "IP属地" in posts_df.columns:
        selected_province = st.selectbox("选择省份查看账号", geo_df["province"].unique() if not geo_df.empty else [])
        if selected_province:
            province_posts = posts_df[posts_df["IP属地"] == selected_province]
            if not province_posts.empty:
                account_counts = province_posts.groupby("账号昵称").size().reset_index(name="发帖数")
                account_counts = account_counts.sort_values("发帖数", ascending=False).head(10)
                st.dataframe(account_counts, use_container_width=True, height=200)

    st.markdown("---")
    csv = geo_df.to_csv(index=False).encode("utf-8-sig")
    st.download_button("📥 导出地域统计数据", csv, "地域分布.csv", "text/csv")
