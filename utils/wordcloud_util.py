"""
词云工具模块
"""
import jieba
import re
from collections import Counter
from wordcloud import WordCloud
import io
from PIL import Image
import numpy as np

# 停用词
STOP_WORDS = set([
    "的", "了", "在", "是", "我", "有", "和", "就", "不", "人", "都", "一", "一个", "上", "也", "很",
    "到", "说", "要", "去", "你", "会", "着", "没有", "看", "好", "自己", "这", "他", "她", "它",
    "吗", "什么", "那", "被", "从", "把", "让", "用", "可以", "之", "与", "为", "对", "而", "但",
    "还", "如果", "因为", "所以", "但是", "而且", "或者", "虽然", "不是", "这个", "那个", "这些",
    "那些", "怎么", "如何", "为什么", "哪", "哪些", "已经", "可能", "应该", "这样", "那样",
    "微博", "转发", "评论", "点赞", "分享", "回复", "http", "https", "com", "cn", "www",
    "html", "amp", "nbsp", "quot", "视频", "图片", "原文", "链接", "全文",
])


def extract_keywords(texts: list, top_n: int = 100, stop_words: set = None) -> dict:
    """提取关键词及词频"""
    if not texts:
        return {}
    sw = stop_words or STOP_WORDS
    all_words = []
    for text in texts:
        if not text:
            continue
        # 清理HTML标签和特殊字符
        text = re.sub(r"<[^>]+>", "", str(text))
        text = re.sub(r"http\S+", "", text)
        text = re.sub(r"[\U00010000-\U0010ffff]", "", text)  # emoji
        words = jieba.cut(text)
        for w in words:
            w = w.strip()
            if len(w) >= 2 and w not in sw and not w.isdigit():
                all_words.append(w)
    counter = Counter(all_words)
    return dict(counter.most_common(top_n))


def generate_wordcloud_image(keywords: dict, width=800, height=400) -> Image.Image:
    """生成词云图片"""
    if not keywords:
        return None
    try:
        # 尝试使用系统中文字体
        font_paths = [
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
            "/System/Library/Fonts/PingFang.ttc",
            "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        ]
        font_path = None
        for fp in font_paths:
            import os
            if os.path.exists(fp):
                font_path = fp
                break

        wc = WordCloud(
            font_path=font_path,
            width=width, height=height,
            background_color="white",
            max_words=150,
            colormap="Blues",
            max_font_size=120,
            min_font_size=10,
            prefer_horizontal=0.7,
        )
        wc.generate_from_frequencies(keywords)
        return wc.to_image()
    except Exception:
        return None


def keywords_to_table(keywords: dict) -> list:
    """关键词转表格数据"""
    total = sum(keywords.values()) or 1
    return [
        {"关键词": k, "词频": v, "占比": f"{v/total*100:.1f}%"}
        for k, v in sorted(keywords.items(), key=lambda x: -x[1])
    ]
