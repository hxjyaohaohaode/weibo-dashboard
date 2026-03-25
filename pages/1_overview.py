"""📊 数据总览 — 默认首页"""
import streamlit as st
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from utils.db import (
    get_connection, get_stats, get_posts_df, get_time_series,
    get_interaction_series, get_geo_data, get_account_ranking,
    get_all_post_contents, get_comments_df,
    load_config
)
from utils.charts import (
    kpi_card_html, timeline_chart, geo_bar_chart, sentiment_pie,
    COLOR_PRIMARY, COLOR_SEQUENCE
)
from utils.wordcloud_util import extract_keywords, generate_wordcloud_image

import plotly.graph_objects as go
import pandas as pd
from datetime import datetime

# ==================== 全局筛选（顶部栏）====================
st.markdown("### 📊 数据总览")

config = load_config()
db_path = config.get("db_path", "weibo_ai_data/progress.db")
conn = get_connection(db_path)

if conn is None:
    st.error("⚠️ 未找到数据库文件。请先运行爬虫采集数据，或在「⚙️ 数据管理与配置」中设置数据库路径。")
    st.stop()

# 全局筛选栏
with st.container():
    col1, col2, col3, col4, col5 = st.columns([2, 2, 2, 2, 1])
    with col1:
        time_range = st.selectbox("时间范围", ["近7天", "近3天", "今日", "近30天", "全部"], index=0)
    with col2:
        account_group = st.multiselect("账号分组", ["蓝V认证", "普通用户", "重点监测"], default=[])
    with col3:
        post_type = st.multiselect("微博类型", ["原创", "转发", "带图", "带视频"], default=[])
    with col4:
        interaction_threshold = st.selectbox("互动阈值", ["无筛选", "点赞≥100", "转发≥50", "评论≥20"])
    with col5:
        st.markdown("<br>", unsafe_allow_html=True)
        if st.button("🔄 刷新"):
            st.cache_data.clear()
            st.rerun()

st.markdown("---")

# ==================== KPI 卡片 ====================
stats = get_stats(conn)
if not stats:
    st.warning("暂无数据，请先运行爬虫采集。")
    st.stop()

total_interactions = stats.get("total_likes", 0) + stats.get("total_reposts", 0) + stats.get("total_comment_counts", 0)

col1, col2, col3, col4 = st.columns(4)
with col1:
    st.markdown(kpi_card_html("总爬取微博数", stats.get("posts", 0), icon="📝"), unsafe_allow_html=True)
with col2:
    st.markdown(kpi_card_html("总互动量", total_interactions, icon="💬"), unsafe_allow_html=True)
with col3:
    st.markdown(kpi_card_html("覆盖监测账号数", stats.get("users", 0), icon="👤"), unsafe_allow_html=True)
with col4:
    st.markdown(kpi_card_html("累计有效评论数", stats.get("comments", 0), icon="🗣️"), unsafe_allow_html=True)

st.markdown("<div style='height:24px'></div>", unsafe_allow_html=True)

# ==================== 第二行：趋势图 + 地域分布 ====================
col_left, col_right = st.columns([6, 4])

with col_left:
    # 时间趋势主图
    ts_df = get_time_series(conn)
    int_df = get_interaction_series(conn)
    if not ts_df.empty:
        merged = ts_df.copy()
        if not int_df.empty:
            merged = merged.merge(int_df, on="date", how="left")
        fig = timeline_chart(merged, "📈 微博发布量与互动趋势")
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": True})
    else:
        st.info("暂无时间序列数据")

with col_right:
    # 地域分布
    geo_df = get_geo_data(conn)
    if not geo_df.empty:
        fig = geo_bar_chart(geo_df, top_n=12)
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("暂无地域分布数据")

st.markdown("<div style='height:24px'></div>", unsafe_allow_html=True)

# ==================== 第三行：TOP10 + 词云 + 情感 ====================
col1, col2, col3 = st.columns(3)

with col1:
    st.markdown("#### 🏆 账号互动 TOP10")
    ranking = get_account_ranking(conn, limit=10)
    if not ranking.empty:
        display = ranking[["昵称", "粉丝数", "总互动量"]].copy()
        display.index = range(1, len(display) + 1)
        st.dataframe(
            display,
            use_container_width=True,
            height=340,
            column_config={
                "粉丝数": st.column_config.NumberColumn(format="%d"),
                "总互动量": st.column_config.NumberColumn(format="%d"),
            }
        )
    else:
        st.info("暂无排行数据")

with col2:
    st.markdown("#### 🔤 正文高频关键词")
    contents = get_all_post_contents(conn, limit=3000)
    if contents:
        keywords = extract_keywords(contents, top_n=80)
        img = generate_wordcloud_image(keywords, width=600, height=300)
        if img:
            st.image(img, use_container_width=True)
        else:
            st.info("词云生成需要中文字体支持")
    else:
        st.info("暂无帖子内容数据")

with col3:
    st.markdown("#### 💬 评论情感分布")
    comments_df = get_comments_df(conn, limit=3000)
    if not comments_df.empty:
        # 简单情感分析（基于关键词）
        positive_kw = ["好", "棒", "赞", "支持", "喜欢", "厉害", "优秀", "感谢", "厉害", "强", "👍", "❤️", "666"]
        negative_kw = ["差", "烂", "垃圾", "失望", "骗", "假", "水", "无聊", "讨厌", "恶心"]
        pos = sum(1 for t in comments_df["评论内容"].astype(str) if any(k in t for k in positive_kw))
        neg = sum(1 for t in comments_df["评论内容"].astype(str) if any(k in t for k in negative_kw))
        neu = len(comments_df) - pos - neg
        fig = sentiment_pie(pos, neu, neg)
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("暂无评论数据")
