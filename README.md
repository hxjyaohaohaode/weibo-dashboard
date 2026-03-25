# 微博学术研究数据可视化看板

基于 Streamlit 的微博数据可视化分析看板，配合微博AI账号采集器使用。

## 快速开始

### 1. 安装依赖

```bash
cd weibo-dashboard
pip install -r requirements.txt
```

### 2. 配置

编辑 `config.json`，填入：
- **微博 Cookie**（从浏览器开发者工具获取）
- **大模型 API Key**（MiMo / DeepSeek / 千问，至少填一个）

### 3. 采集数据

将爬虫脚本放到项目根目录，运行：

```bash
# 发现账号
python 微博AI账号采集器_增强版.py --mode discover --keywords "AI,人工智能,GPT"

# 全量运行
python 微博AI账号采集器_增强版.py --mode full
```

### 4. 启动看板

```bash
streamlit run app.py
```

浏览器自动打开 `http://localhost:8501`。

## 功能模块

| 页面 | 功能 |
|------|------|
| 📊 数据总览 | KPI 卡片、趋势图、地域分布、TOP10 排行、词云、情感分布 |
| 📈 时间趋势分析 | 多粒度趋势、异常峰值标注、微博明细搜索 |
| 🗺️ 地域分布分析 | 省级热力图、TOP20 排行、账号关联 |
| 👤 账号数据统计 | 多账号雷达图对比、单账号详情面板 |
| 📝 内容与互动分析 | 微博原文、评论情感分析、评论明细 |
| 🔤 关键词与词云 | 正文/评论词云、关键词溯源、TF-IDF 权重 |
| ⚙️ 数据管理与配置 | 数据库管理、API 配置、Cookie 设置、数据导出 |

## 项目结构

```
weibo-dashboard/
├── app.py                  # 主入口
├── config.json             # 配置文件
├── requirements.txt        # Python 依赖
├── .streamlit/
│   └── config.toml         # Streamlit 主题配置
├── pages/
│   ├── 1_overview.py       # 数据总览
│   ├── 2_trends.py         # 时间趋势
│   ├── 3_geo.py            # 地域分布
│   ├── 4_accounts.py       # 账号统计
│   ├── 5_content.py        # 内容分析
│   ├── 6_keywords.py       # 关键词词云
│   └── 7_config.py         # 管理配置
└── utils/
    ├── db.py               # 数据库查询
    ├── charts.py           # Plotly 图表
    └── wordcloud_util.py   # 词云工具
```

## 配色方案

- 主色调：`#165DFF`（专业蓝）
- 辅助色：浅灰、浅蓝
- 警示色：红/绿

## License

仅供学术研究使用。
