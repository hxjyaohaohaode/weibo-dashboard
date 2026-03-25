"""
数据库工具模块 — 连接微博采集器 SQLite 数据库并提供查询接口
字段名完全对齐爬虫 _parse_status / _parse_comment / _parse_user 输出
"""
import sqlite3
import json
import os
import pandas as pd
from datetime import datetime, timedelta, timezone

CST = timezone(timedelta(hours=8))
DEFAULT_DB_PATH = "weibo_ai_data/progress.db"
_CONNECTION = None


def get_connection(db_path: str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    global _CONNECTION
    if _CONNECTION is not None:
        try:
            _CONNECTION.execute("SELECT 1")
            return _CONNECTION
        except Exception:
            _CONNECTION = None
    if not os.path.exists(db_path):
        return None
    _CONNECTION = sqlite3.connect(db_path, check_same_thread=False)
    _CONNECTION.row_factory = sqlite3.Row
    _CONNECTION.execute("PRAGMA journal_mode=WAL")
    return _CONNECTION


def load_config() -> dict:
    config_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.json")
    if os.path.exists(config_path):
        with open(config_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def safe_json(text, default=None):
    if not text:
        return default
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return default


# ==================== 爬虫字段映射 ====================
# 爬虫 _parse_status 输出: 作者, 内容, 发布时间, 点赞, 转发, 评论, 来源, 地理位置, 是否原创, 发布设备, 话题, 互动总量
# 爬虫 _parse_comment 输出: 评论ID, 帖子ID, 评论内容, 评论者, 评论时间, 点赞数, 评论来源
# 爬虫 _parse_user 输出:   昵称, 简介, 认证, 粉丝数, 关注数, 主页

def _post_field(d: dict, key: str, default=None):
    """从帖子 JSON 中取值，兼容爬虫实际字段名"""
    # 直接取
    val = d.get(key, None)
    if val is not None:
        return val
    # 兼容映射
    aliases = {
        "账号昵称": ["作者"],
        "点赞数": ["点赞"],
        "转发数": ["转发"],
        "评论数": ["评论"],
        "来源设备": ["来源", "发布设备"],
        "IP属地": ["地理位置"],
        "微博类型": ["是否原创"],
    }
    for alt in aliases.get(key, []):
        val = d.get(alt, None)
        if val is not None:
            return val
    return default


# ==================== 查询函数 ====================

def get_stats(_conn) -> dict:
    if _conn is None:
        return {}
    try:
        return {
            "posts": _conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0],
            "comments": _conn.execute("SELECT COUNT(*) FROM comments").fetchone()[0],
            "users": _conn.execute("SELECT COUNT(*) FROM users").fetchone()[0],
            "ai_candidates": _conn.execute("SELECT COUNT(*) FROM users WHERE local_score>=50").fetchone()[0],
            "ai_verified": _conn.execute("SELECT COUNT(*) FROM users WHERE is_ai=1").fetchone()[0],
            "verified_total": _conn.execute("SELECT COUNT(*) FROM users WHERE ai_verified=1").fetchone()[0],
            "high_confidence_ai": _conn.execute(
                "SELECT COUNT(*) FROM users WHERE is_ai=1 AND ai_confidence>=0.8"
            ).fetchone()[0],
            "total_likes": _conn.execute(
                "SELECT COALESCE(SUM(CAST(json_extract(data,'$.点赞') AS INTEGER)),0) FROM posts"
            ).fetchone()[0],
            "total_reposts": _conn.execute(
                "SELECT COALESCE(SUM(CAST(json_extract(data,'$.转发') AS INTEGER)),0) FROM posts"
            ).fetchone()[0],
            "total_comment_counts": _conn.execute(
                "SELECT COALESCE(SUM(CAST(json_extract(data,'$.评论') AS INTEGER)),0) FROM posts"
            ).fetchone()[0],
        }
    except Exception:
        return {}


def get_posts_df(_conn, limit: int = 10000) -> pd.DataFrame:
    if _conn is None:
        return pd.DataFrame()
    try:
        rows = _conn.execute(
            "SELECT mid, uid, data, created_at, collected_at FROM posts ORDER BY created_at DESC LIMIT ?",
            (limit,)
        ).fetchall()
        records = []
        for r in rows:
            d = safe_json(r[2], {})
            records.append({
                "mid": r[0],
                "uid": r[1],
                "内容": d.get("内容", ""),
                "发布时间": r[3] or d.get("发布时间", ""),
                "点赞数": _post_field(d, "点赞数", 0),
                "转发数": _post_field(d, "转发数", 0),
                "评论数": _post_field(d, "评论数", 0),
                "账号昵称": _post_field(d, "账号昵称", ""),
                "微博类型": _post_field(d, "微博类型", ""),
                "来源设备": _post_field(d, "来源设备", ""),
                "IP属地": _post_field(d, "IP属地", ""),
                "互动总量": d.get("互动总量", 0),
                "话题": d.get("话题", ""),
            })
        df = pd.DataFrame(records)
        if not df.empty and "发布时间" in df.columns:
            df["发布时间"] = pd.to_datetime(df["发布时间"], errors="coerce")
        for col in ["点赞数", "转发数", "评论数", "互动总量"]:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).astype(int)
        return df
    except Exception:
        return pd.DataFrame()


def get_users_df(_conn, limit: int = 5000) -> pd.DataFrame:
    if _conn is None:
        return pd.DataFrame()
    try:
        rows = _conn.execute(
            "SELECT uid, data, local_score, is_ai, ai_confidence, ai_category, "
            "ai_tags, ai_reason, total_score, l1_score, l2_score, l3_score, l4_score, l5_score, "
            "ai_verified, discovered_at, last_collected "
            "FROM users ORDER BY local_score DESC LIMIT ?",
            (limit,)
        ).fetchall()
        records = []
        for r in rows:
            d = safe_json(r[1], {})
            records.append({
                "uid": r[0],
                "昵称": d.get("昵称", ""),
                "简介": d.get("简介", ""),
                "认证": d.get("认证", ""),
                "粉丝数": d.get("粉丝数", 0),
                "关注数": d.get("关注数", 0),
                "主页": d.get("主页", ""),
                "local_score": r[2],
                "is_ai": r[3],
                "ai_confidence": r[4],
                "ai_category": r[5],
                "ai_tags": r[6],
                "ai_reason": r[7],
                "total_score": r[8],
                "L1": r[9],
                "L2": r[10],
                "L3": r[11],
                "L4": r[12],
                "L5": r[13],
                "ai_verified": r[14],
                "discovered_at": r[15],
                "last_collected": r[16],
            })
        df = pd.DataFrame(records)
        if not df.empty:
            df["粉丝数"] = pd.to_numeric(df["粉丝数"], errors="coerce").fillna(0).astype(int)
        return df
    except Exception:
        return pd.DataFrame()


def get_comments_df(_conn, mid: str = None, limit: int = 5000) -> pd.DataFrame:
    if _conn is None:
        return pd.DataFrame()
    try:
        if mid:
            rows = _conn.execute(
                "SELECT cid, mid, data, collected_at FROM comments WHERE mid=? ORDER BY collected_at DESC LIMIT ?",
                (mid, limit)
            ).fetchall()
        else:
            rows = _conn.execute(
                "SELECT cid, mid, data, collected_at FROM comments ORDER BY collected_at DESC LIMIT ?",
                (limit,)
            ).fetchall()
        records = []
        for r in rows:
            d = safe_json(r[2], {})
            records.append({
                "cid": r[0],
                "mid": r[1],
                "评论内容": d.get("评论内容", ""),
                "评论者": d.get("用户昵称", d.get("评论者", "")),
                "评论时间": d.get("评论时间", ""),
                "点赞数": d.get("点赞数", 0),
                "collected_at": r[3],
            })
        return pd.DataFrame(records)
    except Exception:
        return pd.DataFrame()


def get_time_series(_conn) -> pd.DataFrame:
    if _conn is None:
        return pd.DataFrame()
    try:
        rows = _conn.execute("""
            SELECT DATE(created_at) as date, COUNT(*) as post_count
            FROM posts
            WHERE created_at IS NOT NULL AND created_at != ''
            GROUP BY DATE(created_at)
            ORDER BY date
        """).fetchall()
        return pd.DataFrame(rows, columns=["date", "post_count"])
    except Exception:
        return pd.DataFrame()


def get_interaction_series(_conn) -> pd.DataFrame:
    if _conn is None:
        return pd.DataFrame()
    try:
        rows = _conn.execute("""
            SELECT DATE(created_at) as date,
                   COALESCE(SUM(CAST(json_extract(data,'$.点赞') AS INTEGER)),0) as likes,
                   COALESCE(SUM(CAST(json_extract(data,'$.转发') AS INTEGER)),0) as reposts,
                   COALESCE(SUM(CAST(json_extract(data,'$.评论') AS INTEGER)),0) as comment_count
            FROM posts
            WHERE created_at IS NOT NULL AND created_at != ''
            GROUP BY DATE(created_at)
            ORDER BY date
        """).fetchall()
        return pd.DataFrame(rows, columns=["date", "likes", "reposts", "comment_count"])
    except Exception:
        return pd.DataFrame()


def get_geo_data(_conn) -> pd.DataFrame:
    if _conn is None:
        return pd.DataFrame()
    try:
        rows = _conn.execute("""
            SELECT json_extract(data,'$.地理位置') as province, COUNT(*) as count
            FROM posts
            WHERE json_extract(data,'$.地理位置') IS NOT NULL
              AND json_extract(data,'$.地理位置') != ''
            GROUP BY province
            ORDER BY count DESC
        """).fetchall()
        return pd.DataFrame(rows, columns=["province", "count"])
    except Exception:
        return pd.DataFrame()


def get_account_ranking(_conn, limit: int = 10) -> pd.DataFrame:
    if _conn is None:
        return pd.DataFrame()
    try:
        rows = _conn.execute("""
            SELECT u.uid,
                   json_extract(u.data,'$.昵称') as nickname,
                   json_extract(u.data,'$.粉丝数') as followers,
                   COUNT(p.mid) as post_count,
                   COALESCE(SUM(CAST(json_extract(p.data,'$.点赞') AS INTEGER)),0) as total_likes,
                   COALESCE(SUM(CAST(json_extract(p.data,'$.转发') AS INTEGER)),0) as total_reposts,
                   COALESCE(SUM(CAST(json_extract(p.data,'$.评论') AS INTEGER)),0) as total_comments
            FROM users u
            LEFT JOIN posts p ON u.uid = p.uid
            GROUP BY u.uid
            HAVING post_count > 0
            ORDER BY (total_likes + total_reposts + total_comments) DESC
            LIMIT ?
        """, (limit,)).fetchall()
        df = pd.DataFrame(rows, columns=["uid", "昵称", "粉丝数", "发帖数", "总点赞", "总转发", "总评论"])
        if not df.empty:
            df["总互动量"] = df["总点赞"] + df["总转发"] + df["总评论"]
            for col in ["粉丝数", "发帖数", "总点赞", "总转发", "总评论", "总互动量"]:
                df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).astype(int)
        return df
    except Exception:
        return pd.DataFrame()


def get_all_post_contents(_conn, limit: int = 5000) -> list:
    if _conn is None:
        return []
    try:
        rows = _conn.execute(
            "SELECT json_extract(data,'$.内容') FROM posts WHERE json_extract(data,'$.内容') IS NOT NULL LIMIT ?",
            (limit,)
        ).fetchall()
        return [r[0] for r in rows if r[0]]
    except Exception:
        return []


def get_all_comment_contents(_conn, limit: int = 5000) -> list:
    if _conn is None:
        return []
    try:
        rows = _conn.execute(
            "SELECT json_extract(data,'$.评论内容') FROM comments WHERE json_extract(data,'$.评论内容') IS NOT NULL LIMIT ?",
            (limit,)
        ).fetchall()
        return [r[0] for r in rows if r[0]]
    except Exception:
        return []
