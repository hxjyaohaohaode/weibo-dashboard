"""📝 内容与互动分析"""
import streamlit as st
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from utils.db import get_connection, get_posts_df, get_comments_df, load_config
from utils.charts import sentiment_pie, apply_layout, COLOR_PRIMARY, COLOR_SUCCESS, COLOR_DANGER, COLOR_GRAY
from utils.wordcloud_util import extract_keywords, generate_wordcloud_image
import plotly.graph_objects as go
import pandas as pd

st.markdown("### 📝 内容与互动分析")

config = load_config()
db_path = config.get("db_path", "weibo_ai_data/progress.db")
conn = get_connection(db_path)

if conn is None:
    st.error("⚠️ 未找到数据库文件。")
    st.stop()

posts_df = get_posts_df(conn, limit=10000)

if posts_df.empty:
    st.warning("暂无数据。")
    st.stop()

# ==================== 左右布局 ====================
col_left, col_right = st.columns([4, 6])

# ==================== 左侧：微博列表 ====================
with col_left:
    st.markdown("#### 📋 微博列表")
    search = st.text_input("🔍 搜索", key="content_search")
    filtered = posts_df.copy()
    if search:
        filtered = filtered[filtered["内容"].astype(str).str.contains(search, na=False)]

    # 筛选
    type_filter = st.selectbox("微博类型", ["全部", "原创", "转发"], key="content_type")
    sort_by = st.selectbox("排序方式", ["最新发布", "最多点赞", "最多转发", "最多评论"], key="content_sort")

    if sort_by == "最多点赞":
        filtered = filtered.sort_values("点赞数", ascending=False)
    elif sort_by == "最多转发":
        filtered = filtered.sort_values("转发数", ascending=False)
    elif sort_by == "最多评论":
        filtered = filtered.sort_values("评论数", ascending=False)
    else:
        filtered = filtered.sort_values("发布时间", ascending=False)

    # 微博列表（可点击选择）
    st.markdown("<div style='max-height:600px;overflow-y:auto;'>", unsafe_allow_html=True)
    for idx, row in filtered.head(50).iterrows():
        content_preview = str(row.get("内容", ""))[:60] + ("..." if len(str(row.get("内容", ""))) > 60 else "")
        likes = int(row.get("点赞数", 0))
        reposts = int(row.get("转发数", 0))
        comments = int(row.get("评论数", 0))

        if st.button(
            f"📌 {content_preview}\n❤️{likes} 🔄{reposts} 💬{comments}",
            key=f"post_{row['mid']}",
            use_container_width=True
        ):
            st.session_state["selected_mid"] = row["mid"]
    st.markdown("</div>", unsafe_allow_html=True)

    # 批量导出
    csv = filtered.to_csv(index=False).encode("utf-8-sig")
    st.download_button("📥 批量导出微博数据", csv, "微博内容.csv", "text/csv", key="content_export")

# ==================== 右侧：互动分析 ====================
with col_right:
    selected_mid = st.session_state.get("selected_mid")

    if selected_mid:
        post = posts_df[posts_df["mid"] == selected_mid]
        if not post.empty:
            post = post.iloc[0]

            # 微博原文
            st.markdown("#### 📄 微博原文")
            st.markdown(f"""
            <div style="background:#fff;border-radius:8px;padding:20px;border:1px solid #E5E6EB;">
                <div style="font-size:13px;color:#86909C;margin-bottom:8px;">
                    @{post.get('账号昵称', '未知')} · {post.get('发布时间', '')} · {post.get('来源设备', '')}
                </div>
                <div style="font-size:15px;line-height:1.8;color:#1D2129;">
                    {post.get('内容', '无内容')}
                </div>
                <div style="margin-top:12px;font-size:14px;color:#4E5969;">
                    ❤️ {int(post.get('点赞数', 0))} &nbsp;
                    🔄 {int(post.get('转发数', 0))} &nbsp;
                    💬 {int(post.get('评论数', 0))}
                </div>
            </div>
            """, unsafe_allow_html=True)

            # 评论情感分布
            comments = get_comments_df(conn, mid=selected_mid, limit=500)
            if not comments.empty:
                st.markdown("#### 💬 评论情感分布")
                positive_kw = ["好", "棒", "赞", "支持", "喜欢", "厉害", "优秀", "感谢", "强", "👍", "❤️", "666"]
                negative_kw = ["差", "烂", "垃圾", "失望", "骗", "假", "无聊", "讨厌", "恶心"]
                pos = sum(1 for t in comments["评论内容"].astype(str) if any(k in t for k in positive_kw))
                neg = sum(1 for t in comments["评论内容"].astype(str) if any(k in t for k in negative_kw))
                neu = len(comments) - pos - neg
                fig = sentiment_pie(pos, neu, neg)
                st.plotly_chart(fig, use_container_width=True)

                # 标签页切换
                tab1, tab2 = st.tabs(["💬 评论关键词云", "📋 评论明细表格"])

                with tab1:
                    keywords = extract_keywords(comments["评论内容"].tolist(), top_n=60)
                    img = generate_wordcloud_image(keywords, width=700, height=300)
                    if img:
                        st.image(img, use_container_width=True)
                    else:
                        st.info("词云生成需要中文字体支持")

                with tab2:
                    sort_options = st.selectbox("排序方式", ["默认", "按点赞数", "按时间"], key="comment_sort")
                    display_comments = comments.copy()
                    if sort_options == "按点赞数":
                        display_comments = display_comments.sort_values("点赞数", ascending=False)
                    st.dataframe(
                        display_comments[["评论者", "评论内容", "点赞数", "评论时间"]].head(100),
                        use_container_width=True,
                        height=350,
                        column_config={
                            "评论内容": st.column_config.TextColumn(max_chars=80),
                            "点赞数": st.column_config.NumberColumn(format="%d"),
                        }
                    )

                # 导出
                csv_comments = comments.to_csv(index=False).encode("utf-8-sig")
                st.download_button("📥 导出该微博评论报告", csv_comments, f"评论_{selected_mid}.csv", "text/csv")
            else:
                st.info("该微博暂无评论数据")
        else:
            st.info("未找到该微博")
    else:
        st.info("👈 从左侧选择一条微博查看互动分析")

        # 默认展示全局互动概览
        st.markdown("#### 📊 全局互动概览")
        top = posts_df.nlargest(10, "点赞数")
        fig = go.Figure(go.Bar(
            x=[str(x)[:20] + "..." for x in top["内容"]],
            y=top["点赞数"],
            marker_color=COLOR_PRIMARY,
            name="点赞数"
        ))
        fig = apply_layout(fig, "点赞 TOP10 微博", height=350)
        st.plotly_chart(fig, use_container_width=True)
