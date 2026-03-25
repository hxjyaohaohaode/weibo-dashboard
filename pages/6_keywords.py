"""🔤 关键词与词云分析"""
import streamlit as st
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from utils.db import get_connection, get_all_post_contents, get_all_comment_contents, get_posts_df, load_config
from utils.wordcloud_util import extract_keywords, generate_wordcloud_image, keywords_to_table, STOP_WORDS
from utils.charts import apply_layout, COLOR_PRIMARY
import plotly.graph_objects as go
import pandas as pd
import io

st.markdown("### 🔤 关键词与词云分析")

config = load_config()
db_path = config.get("db_path", "weibo_ai_data/progress.db")
conn = get_connection(db_path)

if conn is None:
    st.error("⚠️ 未找到数据库文件。")
    st.stop()

# ==================== 词云配置区 ====================
with st.container():
    col1, col2, col3, col4, col5 = st.columns([2, 1, 2, 2, 2])
    with col1:
        source = st.selectbox("词源选择", ["微博正文", "评论区", "全部"])
    with col2:
        top_n = st.slider("词数上限", 20, 200, 100)
    with col3:
        custom_stop = st.text_input("自定义停用词（逗号分隔）", key="stop_words")
    with col4:
        colormap = st.selectbox("配色方案", ["Blues", "Reds", "Greens", "Purples", "Oranges", "viridis", "plasma"])
    with col5:
        st.markdown("<br>", unsafe_allow_html=True)
        generate = st.button("🎨 生成词云", type="primary", use_container_width=True)

st.markdown("---")

# 处理停用词
extra_stop = set()
if custom_stop:
    extra_stop = set(w.strip() for w in custom_stop.split(",") if w.strip())
all_stop = STOP_WORDS | extra_stop

# ==================== 获取数据 ====================
post_contents = get_all_post_contents(conn, limit=5000) if source in ["微博正文", "全部"] else []
comment_contents = get_all_comment_contents(conn, limit=5000) if source in ["评论区", "全部"] else []

# ==================== 双列词云 ====================
col1, col2 = st.columns(2)

with col1:
    st.markdown("#### 📝 微博正文关键词云")
    if post_contents:
        post_kw = extract_keywords(post_contents, top_n=top_n, stop_words=all_stop)
        if generate or post_kw:
            img = generate_wordcloud_image(post_kw, width=700, height=400)
            if img:
                st.image(img, use_container_width=True)
                # 词云图片导出
                buf = io.BytesIO()
                img.save(buf, format="PNG")
                st.download_button("📥 导出正文词云图", buf.getvalue(), "正文词云.png", "image/png", key="export_post_wc")
            else:
                st.info("词云生成需要中文字体支持")
    else:
        st.info("暂无正文数据")

with col2:
    st.markdown("#### 💬 评论区关键词云")
    if comment_contents:
        comment_kw = extract_keywords(comment_contents, top_n=top_n, stop_words=all_stop)
        if generate or comment_kw:
            img = generate_wordcloud_image(comment_kw, width=700, height=400)
            if img:
                st.image(img, use_container_width=True)
                buf = io.BytesIO()
                img.save(buf, format="PNG")
                st.download_button("📥 导出评论词云图", buf.getvalue(), "评论词云.png", "image/png", key="export_comment_wc")
            else:
                st.info("词云生成需要中文字体支持")
    else:
        st.info("暂无评论数据")

st.markdown("---")

# ==================== 关键词点击 → 包含该词的微博 ====================
st.markdown("#### 🔍 关键词溯源")
kw_search = st.text_input("输入关键词，查看包含该词的微博", key="kw_search")
if kw_search:
    posts_df = get_posts_df(conn, limit=10000)
    if not posts_df.empty:
        matched = posts_df[posts_df["内容"].astype(str).str.contains(kw_search, na=False)]
        st.markdown(f"找到 **{len(matched)}** 条包含「{kw_search}」的微博")
        st.dataframe(
            matched[["发布时间", "账号昵称", "内容", "点赞数", "转发数", "评论数"]].head(50),
            use_container_width=True,
            column_config={
                "内容": st.column_config.TextColumn(max_chars=100),
                "点赞数": st.column_config.NumberColumn(format="%d"),
            }
        )

st.markdown("---")

# ==================== 关键词权重明细表 ====================
st.markdown("#### 📊 关键词权重明细")

all_contents = post_contents + comment_contents
if all_contents:
    all_kw = extract_keywords(all_contents, top_n=200, stop_words=all_stop)
    table_data = keywords_to_table(all_kw)
    if table_data:
        kw_df = pd.DataFrame(table_data)
        st.dataframe(kw_df, use_container_width=True, height=400)

        csv = kw_df.to_csv(index=False).encode("utf-8-sig")
        st.download_button("📥 导出关键词权重 CSV", csv, "关键词权重.csv", "text/csv")
else:
    st.info("暂无数据")
