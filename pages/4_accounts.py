"""👤 账号数据统计"""
import streamlit as st
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from utils.db import get_connection, get_users_df, get_posts_df, load_config
from utils.charts import (
    apply_layout, interaction_bar, account_radar,
    COLOR_PRIMARY, COLOR_SEQUENCE
)
import plotly.graph_objects as go
import plotly.express as px
import pandas as pd
import numpy as np

st.markdown("### 👤 账号数据统计")

config = load_config()
db_path = config.get("db_path", "weibo_ai_data/progress.db")
conn = get_connection(db_path)

if conn is None:
    st.error("⚠️ 未找到数据库文件。")
    st.stop()

users_df = get_users_df(conn)
posts_df = get_posts_df(conn, limit=20000)

if users_df.empty:
    st.warning("暂无用户数据。")
    st.stop()

# ==================== 筛选区 ====================
col1, col2, col3 = st.columns(3)
with col1:
    selected_users = st.multiselect(
        "选择账号（多选对比）",
        options=users_df["昵称"].tolist(),
        default=users_df["昵称"].head(3).tolist() if len(users_df) >= 3 else users_df["昵称"].tolist()
    )
with col2:
    group_filter = st.selectbox("账号分组", ["全部", "AI账号", "非AI账号", "待验证"])
with col3:
    follower_range = st.slider("粉丝量级", 0, 1000000, (0, 1000000), step=1000)

# 筛选
filtered = users_df.copy()
if selected_users:
    filtered = filtered[filtered["昵称"].isin(selected_users)]
if group_filter == "AI账号":
    filtered = filtered[filtered["is_ai"] == 1]
elif group_filter == "非AI账号":
    filtered = filtered[filtered["is_ai"] == 0]
elif group_filter == "待验证":
    filtered = filtered[filtered["ai_verified"] == 0]
filtered = filtered[(filtered["粉丝数"] >= follower_range[0]) & (filtered["粉丝数"] <= follower_range[1])]

st.markdown("---")

# ==================== 上半区：雷达图 + 对比表 ====================
col_radar, col_table = st.columns(2)

with col_radar:
    st.markdown("#### 📊 多账号能力雷达图")
    if not filtered.empty and not posts_df.empty:
        fig = go.Figure()
        categories = ["粉丝数", "平均点赞", "平均转发", "平均评论", "互动率", "发博频率"]
        for idx, (_, user) in enumerate(filtered.head(5).iterrows()):
            uid = user["uid"]
            user_posts = posts_df[posts_df["uid"] == uid]
            n_posts = len(user_posts)
            avg_likes = user_posts["点赞数"].mean() if n_posts > 0 else 0
            avg_reposts = user_posts["转发数"].mean() if n_posts > 0 else 0
            avg_comments = user_posts["评论数"].mean() if n_posts > 0 else 0
            followers = user["粉丝数"]

            # 标准化到 0-1
            max_vals = {
                "followers": max(filtered["粉丝数"].max(), 1),
                "likes": max(posts_df["点赞数"].max(), 1),
                "reposts": max(posts_df["转发数"].max(), 1),
                "comments": max(posts_df["评论数"].max(), 1),
            }
            values = [
                min(followers / max_vals["followers"], 1),
                min(avg_likes / max_vals["likes"], 1),
                min(avg_reposts / max_vals["reposts"], 1),
                min(avg_comments / max_vals["comments"], 1),
                min((avg_likes + avg_reposts + avg_comments) / max(followers, 1) * 100, 1),
                min(n_posts / 100, 1),
            ]
            color = COLOR_SEQUENCE[idx % len(COLOR_SEQUENCE)]
            fig.add_trace(go.Scatterpolar(
                r=values + [values[0]],
                theta=categories + [categories[0]],
                fill="toself",
                fillcolor=f"{color}20",
                line=dict(color=color, width=2),
                name=user["昵称"] or f"用户{uid[:6]}",
            ))
        fig.update_layout(
            polar=dict(
                radialaxis=dict(visible=True, range=[0, 1], gridcolor="#F2F3F5"),
                angularaxis=dict(gridcolor="#F2F3F5"),
                bgcolor="rgba(0,0,0,0)"
            ),
            showlegend=True,
        )
        fig = apply_layout(fig, "", height=420)
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("选择账号以查看雷达图")

with col_table:
    st.markdown("#### 📋 账号指标对比")
    if not filtered.empty and not posts_df.empty:
        table_data = []
        for _, user in filtered.iterrows():
            uid = user["uid"]
            user_posts = posts_df[posts_df["uid"] == uid]
            n = len(user_posts)
            total_engagement = user_posts["点赞数"].sum() + user_posts["转发数"].sum() + user_posts["评论数"].sum()
            table_data.append({
                "昵称": user["昵称"],
                "粉丝数": user["粉丝数"],
                "发帖数": n,
                "平均点赞": round(user_posts["点赞数"].mean(), 1) if n else 0,
                "平均转发": round(user_posts["转发数"].mean(), 1) if n else 0,
                "平均评论": round(user_posts["评论数"].mean(), 1) if n else 0,
                "总互动量": int(total_engagement),
                "AI置信度": f"{user['ai_confidence']:.0%}" if user.get("ai_confidence") else "-",
            })
        table_df = pd.DataFrame(table_data)
        st.dataframe(table_df, use_container_width=True, height=420)
    else:
        st.info("暂无对比数据")

st.markdown("---")

# ==================== 下半区：单账号详情 ====================
st.markdown("#### 🔍 单账号详情面板")
selected_detail = st.selectbox("选择查看账号详情", filtered["昵称"].tolist() if not filtered.empty else [])

if selected_detail:
    user_row = filtered[filtered["昵称"] == selected_detail].iloc[0]
    uid = user_row["uid"]
    user_posts = posts_df[posts_df["uid"] == uid]

    # 基础信息卡片
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.metric("粉丝数", f"{user_row['粉丝数']:,}")
    with c2:
        st.metric("发帖数", len(user_posts))
    with c3:
        total_int = int(user_posts["点赞数"].sum() + user_posts["转发数"].sum() + user_posts["评论数"].sum()) if not user_posts.empty else 0
        st.metric("总互动量", f"{total_int:,}")
    with c4:
        st.metric("AI置信度", f"{user_row['ai_confidence']:.0%}" if user_row.get("ai_confidence") else "未验证")

    # 发帖时间趋势
    if not user_posts.empty and "发布时间" in user_posts.columns:
        time_df = user_posts.dropna(subset=["发布时间"]).copy()
        if not time_df.empty:
            time_df["date"] = time_df["发布时间"].dt.date
            daily = time_df.groupby("date").size().reset_index(name="发帖数")
            fig = px.bar(daily, x="date", y="发帖数", color_discrete_sequence=[COLOR_PRIMARY])
            fig = apply_layout(fig, "📅 发帖时间趋势", height=280)
            st.plotly_chart(fig, use_container_width=True)

    # 互动 TOP10 微博
    if not user_posts.empty:
        st.markdown("##### 🔥 互动 TOP10 微博")
        top_posts = user_posts.copy()
        top_posts["总互动"] = top_posts["点赞数"] + top_posts["转发数"] + top_posts["评论数"]
        top_posts = top_posts.nlargest(10, "总互动")
        st.dataframe(
            top_posts[["发布时间", "内容", "点赞数", "转发数", "评论数"]].reset_index(drop=True),
            use_container_width=True,
            column_config={"内容": st.column_config.TextColumn(max_chars=80)}
        )
