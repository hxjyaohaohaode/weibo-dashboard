"""
微博学术研究数据可视化看板 — 主入口
=====================================
PC端优先，学术协作适配
"""
import streamlit as st
import sys
import os

# 将项目根目录加入路径
sys.path.insert(0, os.path.dirname(__file__))

st.set_page_config(
    page_title="微博学术研究数据看板",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ==================== 全局 CSS ====================
st.markdown("""
<style>
/* 全局字体 */
@import url('https://fonts.googleapis.com/css2?family=Noto+Sans+SC:wght@300;400;500;700&display=swap');
html, body, [class*="css"] {
    font-family: 'Noto Sans SC', 'Arial', sans-serif;
}
/* 侧边栏样式 */
[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #0F1B3D 0%, #162453 100%);
    min-width: 260px;
}
[data-testid="stSidebar"] .stMarkdown p,
[data-testid="stSidebar"] .stMarkdown li,
[data-testid="stSidebar"] .stMarkdown h1,
[data-testid="stSidebar"] .stMarkdown h2,
[data-testid="stSidebar"] .stMarkdown h3 {
    color: #C9D1E4 !important;
}
/* 侧边栏导航 */
[data-testid="stSidebar"] a {
    color: #8A9CC0 !important;
    text-decoration: none !important;
    padding: 8px 16px !important;
    border-radius: 6px !important;
    display: block !important;
    margin: 2px 0 !important;
    transition: all 0.2s !important;
}
[data-testid="stSidebar"] a:hover {
    background: rgba(22,93,255,0.15) !important;
    color: #fff !important;
}
/* 隐藏 Streamlit 默认菜单 */
#MainMenu {visibility: hidden;}
header {visibility: hidden;}
footer {visibility: hidden;}
/* 卡片悬浮效果 */
[data-testid="stMetric"] {
    background: #fff;
    border-radius: 8px;
    padding: 16px 20px;
    box-shadow: 0 1px 3px rgba(0,0,0,0.06);
    border: 1px solid #F2F3F5;
    transition: box-shadow 0.2s;
}
[data-testid="stMetric"]:hover {
    box-shadow: 0 4px 12px rgba(0,0,0,0.1);
}
/* Tab 样式 */
[data-testid="stTabs"] button {
    font-size: 14px;
    font-weight: 500;
}
/* Toast 提示 */
.stAlert {
    border-radius: 8px;
}
/* 按钮样式 */
.stButton button {
    border-radius: 6px;
    font-weight: 500;
    transition: all 0.2s;
}
/* 数据表格 */
.dataframe {
    border-radius: 8px !important;
    overflow: hidden;
}
</style>
""", unsafe_allow_html=True)

# ==================== 页面路由 ====================
pages = [
    st.Page("pages/1_overview.py", title="📊 数据总览", icon="📊", default=True),
    st.Page("pages/2_trends.py", title="📈 时间趋势分析", icon="📈"),
    st.Page("pages/3_geo.py", title="🗺️ 地域分布分析", icon="🗺️"),
    st.Page("pages/4_accounts.py", title="👤 账号数据统计", icon="👤"),
    st.Page("pages/5_content.py", title="📝 内容与互动分析", icon="📝"),
    st.Page("pages/6_keywords.py", title="🔤 关键词与词云", icon="🔤"),
    st.Page("pages/7_config.py", title="⚙️ 数据管理与配置", icon="⚙️"),
]

pg = st.navigation(pages)

# ==================== 侧边栏 ====================
with st.sidebar:
    st.markdown("---")
    st.markdown("""
    <div style="text-align:center;padding:8px 0;">
        <div style="font-size:15px;font-weight:700;color:#fff;">📊 微博学术研究</div>
        <div style="font-size:13px;color:#8A9CC0;margin-top:4px;">数据可视化看板 V1.0</div>
    </div>
    """, unsafe_allow_html=True)
    st.markdown("---")
    st.markdown("""
    <div style="font-size:12px;color:#5C6B8A;text-align:center;padding:8px 0;">
        <div>角色权限：管理员</div>
        <div style="margin-top:12px;">
            <a href="#" style="color:#8A9CC0;text-decoration:none;">📖 帮助文档</a>
        </div>
    </div>
    """, unsafe_allow_html=True)

# ==================== 底部状态栏 ====================
st.markdown("""
<div style="
    position:fixed;bottom:0;left:0;right:0;
    background:#fff;border-top:1px solid #E5E6EB;
    padding:6px 24px;font-size:12px;color:#86909C;
    display:flex;justify-content:space-between;z-index:999;
">
    <span>🟢 数据状态：正常</span>
    <span>⚠️ 仅供学术研究使用，请勿用于商业用途</span>
</div>
""", unsafe_allow_html=True)

pg.run()
