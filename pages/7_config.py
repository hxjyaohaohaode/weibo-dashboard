"""⚙️ 数据管理与爬虫配置"""
import streamlit as st
import sys, os, json, subprocess
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from utils.db import get_connection, get_stats, load_config

st.markdown("### ⚙️ 数据管理与爬虫配置")

# ==================== 数据库配置 ====================
st.markdown("#### 📂 数据库设置")

config = load_config()
db_path = config.get("db_path", "weibo_ai_data/progress.db")

col1, col2 = st.columns([3, 1])
with col1:
    new_db_path = st.text_input("数据库路径", value=db_path, help="爬虫生成的 SQLite 数据库文件路径")
with col2:
    st.markdown("<br>", unsafe_allow_html=True)
    if st.button("🔗 连接数据库"):
        config["db_path"] = new_db_path
        config_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.json")
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=2)
        st.cache_data.clear()
        st.success("✅ 数据库路径已更新")
        st.rerun()

# 数据库状态
conn = get_connection(new_db_path)
if conn:
    st.success(f"✅ 数据库已连接: `{new_db_path}`")
    stats = get_stats(conn)
    if stats:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("微博总数", stats.get("posts", 0))
        c2.metric("评论总数", stats.get("comments", 0))
        c3.metric("用户总数", stats.get("users", 0))
        c4.metric("AI账号", stats.get("ai_verified", 0))
else:
    st.warning("⚠️ 数据库未找到，请先运行爬虫采集数据。")

st.markdown("---")

# ==================== 🚀 爬虫控制台 ====================
st.markdown("#### 🚀 爬虫控制台")

# 确定爬虫脚本路径
scraper_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "微博AI账号采集器_增强版.py")
if not os.path.exists(scraper_path):
    st.error(f"❌ 未找到爬虫脚本: {scraper_path}")
else:
    st.info("💡 在下方选择运行模式和关键词，点击按钮即可启动爬虫。爬取过程会显示在下方日志中。")

    col1, col2, col3 = st.columns([2, 2, 1])
    with col1:
        run_mode = st.selectbox(
            "运行模式",
            ["full (全量运行)", "discover (发现账号)", "posts (采集微博)", "comments (采集评论)", "verify (AI验证)"],
            index=0,
            help="全量运行会依次执行所有步骤"
        )
        mode = run_mode.split(" ")[0]
    with col2:
        keywords = st.text_input(
            "搜索关键词（英文逗号分隔）",
            value="AI,人工智能,GPT,大模型",
            help="用于发现AI相关微博账号的关键词"
        )
    with col3:
        st.markdown("<br>", unsafe_allow_html=True)
        start_btn = st.button("▶️ 启动爬虫", type="primary", use_container_width=True)

    # 爬虫输出日志区域
    log_area = st.empty()

    if start_btn:
        # 检查配置
        cfg = load_config()
        if cfg.get("cookie", "").startswith("YOUR_") or not cfg.get("cookie"):
            st.error("❌ 请先在下方「🍪 微博 Cookie 配置」中填入你的微博 Cookie！")
        else:
            # 构建命令
            cmd = [sys.executable, scraper_path, "--mode", mode]
            if keywords and mode in ("full", "discover"):
                cmd.extend(["--keywords", keywords])

            st.markdown(f"**执行命令:** `{' '.join(cmd)}`")

            with st.spinner("爬虫运行中，请等待..."):
                try:
                    process = subprocess.Popen(
                        cmd,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        text=True,
                        bufsize=1,
                        cwd=os.path.dirname(os.path.dirname(__file__)),
                    )

                    log_lines = []
                    for line in process.stdout:
                        log_lines.append(line.rstrip())
                        # 只显示最近 50 行
                        display = "\n".join(log_lines[-50:])
                        log_area.code(display, language="log")

                    process.wait()
                    if process.returncode == 0:
                        st.success("✅ 爬虫运行完成！刷新页面即可查看数据。")
                    else:
                        st.error(f"❌ 爬虫异常退出 (返回码: {process.returncode})")
                except Exception as e:
                    st.error(f"❌ 启动失败: {e}")

st.markdown("---")

# ==================== API 配置 ====================
st.markdown("#### 🔑 API 密钥配置")
st.info("💡 API 密钥仅保存在本地 config.json 中，不会上传到服务器。")

with st.expander("大模型 API 配置", expanded=False):
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**MiMo**")
        mimo_key = st.text_input("MiMo API Key", value=config.get("mimo_api_key", ""), type="password", key="mimo_key")
        mimo_base = st.text_input("MiMo API Base", value=config.get("mimo_api_base", "https://api.xiaomimimo.com/v1"), key="mimo_base")
        mimo_model = st.text_input("MiMo Model", value=config.get("mimo_model", "mimo-v2-pro"), key="mimo_model")

        st.markdown("**千问**")
        qwen_key = st.text_input("千问 API Key", value=config.get("qwen_api_key", ""), type="password", key="qwen_key")
        qwen_base = st.text_input("千问 API Base", value=config.get("qwen_api_base", "https://dashscope.aliyuncs.com/compatible-mode/v1"), key="qwen_base")
        qwen_model = st.text_input("千问 Model", value=config.get("qwen_model", "qwen-plus"), key="qwen_model")

    with c2:
        st.markdown("**DeepSeek**")
        ds_key = st.text_input("DeepSeek API Key", value=config.get("deepseek_api_key", ""), type="password", key="ds_key")
        ds_base = st.text_input("DeepSeek API Base", value=config.get("deepseek_api_base", "https://api.deepseek.com/v1"), key="ds_base")
        ds_model = st.text_input("DeepSeek Model", value=config.get("deepseek_model", "deepseek-chat"), key="ds_model")

    if st.button("💾 保存 API 配置"):
        config.update({
            "mimo_api_key": mimo_key, "mimo_api_base": mimo_base, "mimo_model": mimo_model,
            "deepseek_api_key": ds_key, "deepseek_api_base": ds_base, "deepseek_model": ds_model,
            "qwen_api_key": qwen_key, "qwen_api_base": qwen_base, "qwen_model": qwen_model,
        })
        config_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.json")
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=2)
        st.success("✅ API 配置已保存")

st.markdown("---")

# ==================== 微博 Cookie 配置 ====================
with st.expander("🍪 微博 Cookie 配置", expanded=True):
    cookie = st.text_area(
        "微博 Cookie",
        value=config.get("cookie", ""),
        height=100,
        help="从浏览器开发者工具中复制微博 Cookie"
    )
    if st.button("💾 保存 Cookie"):
        config["cookie"] = cookie
        config_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.json")
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=2)
        st.success("✅ Cookie 已保存")

st.markdown("---")

# ==================== 数据导出 ====================
st.markdown("#### 📦 数据导出")

if conn:
    c1, c2, c3 = st.columns(3)
    with c1:
        if st.button("📥 导出全部微博 CSV", use_container_width=True):
            import pandas as pd
            rows = conn.execute("SELECT data FROM posts").fetchall()
            records = [json.loads(r[0]) for r in rows if r[0]]
            if records:
                df = pd.DataFrame(records)
                csv = df.to_csv(index=False).encode("utf-8-sig")
                st.download_button("下载", csv, "全部微博.csv", "text/csv")
            else:
                st.warning("无数据")
    with c2:
        if st.button("📥 导出全部评论 CSV", use_container_width=True):
            import pandas as pd
            rows = conn.execute("SELECT data FROM comments").fetchall()
            records = [json.loads(r[0]) for r in rows if r[0]]
            if records:
                df = pd.DataFrame(records)
                csv = df.to_csv(index=False).encode("utf-8-sig")
                st.download_button("下载", csv, "全部评论.csv", "text/csv")
            else:
                st.warning("无数据")
    with c3:
        if st.button("📥 导出 AI 账号 CSV", use_container_width=True):
            import pandas as pd
            rows = conn.execute(
                "SELECT uid, data, ai_confidence, ai_category, ai_reason FROM users WHERE is_ai=1"
            ).fetchall()
            records = []
            for r in rows:
                d = json.loads(r[1])
                records.append({
                    "UID": r[0], "昵称": d.get("昵称", ""), "粉丝数": d.get("粉丝数", 0),
                    "AI置信度": r[2], "AI分类": r[3], "验证理由": r[4]
                })
            if records:
                df = pd.DataFrame(records)
                csv = df.to_csv(index=False).encode("utf-8-sig")
                st.download_button("下载", csv, "AI账号.csv", "text/csv")
            else:
                st.warning("无数据")
