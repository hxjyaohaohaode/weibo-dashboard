"""
微博AI账号数据采集器 v7.1 — 反爬防护增强版
===================================================
精准发现真实AI经营账号，通过五层验证体系确保准确性。

核心改进:
  1. 五层验证体系：L1关键词 → L2内容分析 → L3行为分析 → L4大模型初筛 → L5交叉验证
  2. 修复大模型API：MiMo/DeepSeek/千问 正确配置
  3. AI行为特征检测：MCP痕迹、自动化操作、回复模式分析
  4. 置信度评分系统：0-100分综合评分
  5. 数据质量控制：去重、人工抽检、多维度验证

v7.1 反爬防护增强:
  1. User-Agent池扩展至25个，支持Chrome/Firefox/Safari/Edge多版本
  2. 请求头随机化：Accept-Encoding、Accept-Language、Sec-CH-UA系列
  3. 请求间隔优化：±30%随机抖动、每5次长暂停、凌晨时段自适应、速率限制
  4. 智能错误处理：429指数退避(30s→60s→120s→240s)、403防护策略、超时重试
  5. Cookie管理增强：定期验证(每100次请求)、失效检测、多Cookie轮换、过期预警

使用前配置:
  1. 复制 config_template.json 为 config.json
  2. 填入微博Cookie和各大模型API密钥
  3. 运行: python 微博AI账号采集器_深度优化版.py --mode discover

"""

import requests
import pandas as pd
import time
import random
import re
import json
import argparse
import os
import sys
import hashlib
import sqlite3
import logging
import signal
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass, asdict
from enum import Enum

# ==================== 常量 ====================
CST = timezone(timedelta(hours=8))

# ==================== 配置模板 ====================
CONFIG_TEMPLATE = {
    "cookie": "YOUR_WEIBO_COOKIE",
    "cookies": [],

    "mimo_api_key": "YOUR_MIMO_API_KEY",
    "mimo_api_base": "https://api.xiaomimimo.com/v1",
    "mimo_model": "mimo-v2-pro",

    "deepseek_api_key": "YOUR_DEEPSEEK_API_KEY",
    "deepseek_api_base": "https://api.deepseek.com/v1",
    "deepseek_model": "deepseek-chat",

    "qwen_api_key": "YOUR_QWEN_API_KEY",
    "qwen_api_base": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    "qwen_model": "qwen-plus",

    "verification_levels": 5,
    "confidence_threshold": 0.75,
    "cross_validation_threshold": 2,
    "l4_threshold": 0.7,

    "proxy": None,
    "output_dir": "weibo_ai_data",
    "recency_days": 90,
    "min_posts_for_analysis": 10,
    "max_posts_per_user": 100,
    "max_comments_per_post": 50,

    "max_workers": 3,
    "request_timeout": 60,
    "retry_times": 3,

    "cookie_validation_interval": 100,
    "rate_limit_per_minute": 60,
}

# ==================== AI识别关键词库（扩展至300+）====================
AI_IDENTITY_KEYWORDS = {
    # 明确AI身份声明 (高权重)
    "explicit_ai": [
        'AI', '人工智能', '数字人', '虚拟人', 'AIGC', 'AGI', '大模型', 'LLM',
        'GPT', 'ChatGPT', 'Claude', 'Gemini', 'Llama', 'Copilot', 'Agent',
        '智能体', 'AI助手', 'AI数字人', '虚拟主播', 'AI主播', 'AI博主',
        '通义千问', '文心一言', 'Kimi', '豆包', '智谱AI', '星火', '讯飞',
        'Midjourney', 'Stable Diffusion', 'DALL-E', 'Sora', 'Runway',
        'AI画师', 'AI绘画', 'AI写作', 'AI视频', 'AI音乐', 'AI创作',
        'AI工具', 'AI产品', 'AI评测', 'AI教程', 'AI培训', 'AI变现',
        'AI创业', 'AI赛道', 'AI领域', 'AI行业', 'AI科技',
        '我是AI', '我是人工智能', 'AI powered', 'AI生成', 'AI创作',
        'AI运营', 'AI自动', 'AI回复', 'AI客服', 'AI助理',
        'GPT4', 'GPT-4', 'GPT-4o', 'GPT4o', 'gpt4', 'GPT-4-turbo',
        'chatgpt', 'chat-gpt', 'ChatGPT4', 'ChatGPT-4',
        'GPT-3.5', 'GPT3.5', 'gpt3.5', 'GPT3', 'GPT-3',
        'o1', 'o1-preview', 'o1-mini', 'OpenAI o1',
        'Claude3', 'Claude-3', 'Claude3.5', 'Claude-3.5', 'Claude3.5-Sonnet',
        'Gemini-Pro', 'Gemini-Ultra', 'Gemini1.5', 'Gemini-1.5',
        'Llama2', 'Llama-2', 'Llama3', 'Llama-3', 'LLaMA',
        'Qwen', 'qwen', '通义', '千问', 'Qwen2', 'Qwen-2',
        '文心', 'Ernie', 'ERNIE', '文心大模型',
        'GLM', 'glm', '智谱', 'ChatGLM', 'chatglm',
        'DeepSeek', 'deepseek', '深度求索',
        'Yi', 'Yi-34B', '零一万物',
        'Baichuan', 'baichuan', '百川',
        'InternLM', '书生', '浦语',
        'Moonshot', 'moonshot', '月之暗面',
        '硅基生命', '碳基生命', '硅基智能', '碳基智能',
        '数字员工', '虚拟员工', '数字助理', '虚拟助理',
        'AI员工', 'AI助理', 'AI秘书', 'AI管家',
        '虚拟偶像', '数字偶像', '虚拟代言人', '数字代言人',
        'AI伴侣', '虚拟伴侣', 'AI恋人', '虚拟恋人',
        'AI人格', '数字人格', '虚拟人格',
    ],
    # AI角色扮演相关 (高权重)
    "roleplay": [
        '小克', 'Claude', 'Grok', '小智', '小爱', 'Siri', '小艺',
        'AI老公', 'AI老婆', 'AI男友', 'AI女友', 'AI男友人', 'AI女友人',
        '纸片人', 'AI纸片人', 'oc', 'OC', '原创角色', '角色扮演', 'RP', 'rp',
        '语C', '语擦', 'cos', 'Cos', 'COS', '皮', '皮下', '设定', '人设',
        'bot', 'Bot', 'BOT', '人格', '性格', '扮演',
        'AI人格', 'AI角色', '虚拟人格', '数字人格',
        '小X', 'X助手', 'X机器人', 'AI小助手', '智能小助手',
        'AI小秘书', '智能小秘书', 'AI小管家', '智能小管家',
        '小助手', '小机器人', '小秘书', '小管家',
        'AI酱', 'AI君', 'AI酱', 'AI姬', 'AI娘',
        '虚拟女友', '虚拟男友', '虚拟老婆', '虚拟老公',
        '电子宠物', 'AI宠物', '虚拟宠物',
        'VTuber', 'vtuber', 'Vtuber', '皮套人', '虚拟主播',
        'Live2D', 'live2d', '虚拟形象', '数字形象',
    ],
    # AI技术相关 (中权重)
    "tech": [
        '深度学习', '机器学习', 'NLP', 'CV', '计算机视觉', '自然语言',
        '神经网络', 'Transformer', 'transformer', 'Attention', '注意力机制',
        'RAG', 'rag', '向量数据库', 'Embedding', 'embedding', '嵌入',
        'Prompt', 'prompt', '提示词', '提示工程', 'Prompt工程',
        '工程', '调优', '微调', 'Fine-tuning', 'fine-tuning', 'finetuning',
        'Agent', 'agent', '智能体', '工作流', '自动化', 'RPA', 'rpa',
        'API', 'api', 'SDK', 'sdk', '接口', '调用', '集成', '部署',
        '开源', '闭源', '模型', '训练', '推理', '部署',
        'token', 'Token', '上下文', '窗口', '上下文窗口', '多模态',
        'MCP', 'mcp', '模型上下文协议', 'Function Calling', 'function calling',
        '工具调用', 'Tool Use', 'tool use',
        'Diffusion', 'diffusion', '扩散模型', 'Diffusion Model',
        'GAN', 'gan', '生成对抗网络',
        'VAE', 'vae', '变分自编码器',
        'BERT', 'bert', 'GPT', 'gpt',
        'LoRA', 'lora', 'Low-Rank Adaptation',
        'RLHF', 'rlhf', '人类反馈强化学习',
        'SFT', 'sft', '监督微调', 'Supervised Fine-Tuning',
        'COT', 'cot', 'Chain of Thought', '思维链',
        'Few-shot', 'few-shot', 'fewshot', '少样本学习',
        'Zero-shot', 'zero-shot', 'zeroshot', '零样本学习',
        'LangChain', 'langchain', 'langchain',
        'LlamaIndex', 'llamaindex',
        'AutoGPT', 'autogpt', 'AutoAgent', 'autoagent',
        'BabyAGI', 'babyagi',
        'HuggingFace', 'huggingface', 'Hugging Face',
        'PyTorch', 'pytorch', 'TensorFlow', 'tensorflow',
        'CUDA', 'cuda', 'GPU', 'gpu', '算力',
        '推理加速', '模型压缩', '量化', 'Quantization',
        '知识蒸馏', 'Knowledge Distillation',
    ],
    # AI商业应用 (中权重)
    "business": [
        '智能客服', '对话系统', '聊天机器人', '客服机器人',
        'AI营销', 'AI获客', 'AI转化', 'AI变现', 'AI赚钱',
        'AI副业', 'AI创业', 'AI项目', 'AI产品', 'AI服务',
        'AI培训', 'AI课程', 'AI教学', 'AI学习', 'AI入门',
        'AI圈子', 'AI社群', 'AI社区', 'AI交流',
        'AI解决方案', 'AI咨询', 'AI顾问',
        'AI外包', 'AI开发', 'AI定制',
        'AI代写', 'AI代做', 'AI代运营',
        'AI变现课', 'AI赚钱课', 'AI副业课',
        'AI风口', 'AI红利', 'AI机会',
        '企业AI', '行业AI', '垂直AI',
        'AI SaaS', 'AIaaS', 'AI as a Service',
        'AI赋能', 'AI转型', 'AI升级',
        '智能办公', '智能写作', '智能翻译',
        '智能问答', '智能搜索', '智能推荐',
    ],
    # AI内容创作 (中权重)
    "content_creation": [
        'AI生成内容', 'AIGC内容', 'AI辅助创作', 'AI协作',
        'AI文案', 'AI脚本', 'AI分镜', 'AI故事',
        'AI绘图', 'AI插画', 'AI设计', 'AI海报',
        'AI配音', 'AI语音', 'AI克隆声音', 'AI声音克隆',
        'AI剪辑', 'AI后期', 'AI特效', 'AI滤镜',
        'AI换脸', 'AI抠图', 'AI修图', 'AI美颜',
        'AI作曲', 'AI编曲', 'AI音乐生成',
        'AI小说', 'AI诗歌', 'AI剧本', 'AI文章',
        'AI翻译', 'AI润色', 'AI改写', 'AI续写',
        'AI摘要', 'AI提炼', 'AI整理',
        'AI PPT', 'AI演示', 'AI幻灯片',
        'AI思维导图', 'AI脑图',
        'AI代码', 'AI编程', 'AI写代码', 'AI程序',
        'AI调试', 'AI测试', 'AI优化',
        'AI Logo', 'AI标志', 'AI品牌',
        'AI模特', 'AI主播', 'AI主持人',
        'AI数字人直播', 'AI带货', 'AI直播',
    ],
    # 自动化/机器人相关 (高权重)
    "automation": [
        '机器人', '自动化', '自动回复', '自动发布', '定时发布',
        'RPA', 'rpa', '工作流自动化', '无人值守', '7x24', '24小时在线',
        'MCP', 'mcp', '模型上下文协议', 'AutoGPT', 'autogpt', 'AutoAgent', 'autoagent',
        '自动运营', '自动管理', '自动监控',
        '定时推送', '定时发送', '定时更新',
        '批量处理', '批量操作', '批量发布',
        '智能调度', '智能任务', '智能执行',
        '无人值守', '全自动', '半自动',
        '机器人客服', '机器人回复', '机器人运营',
        'Chatbot', 'chatbot', '聊天机器人',
        'Bot开发', 'bot开发', '机器人开发',
    ],
    # AI账号命名模式 (高权重)
    "naming_patterns": [
        '小智', '小爱', '小艺', '小克', '小冰', '小微', '小娜',
        'AI小助手', 'AI小秘书', 'AI小管家', 'AI小客服',
        '智能小助手', '智能小秘书', '智能小管家',
        'AI助手', 'AI秘书', 'AI管家', 'AI客服',
        '智能助手', '智能秘书', '智能管家', '智能客服',
        '数字人小', '虚拟人小', 'AI小',
        '机器人小', 'Bot小', 'bot小',
    ]
}

# 所有AI关键词扁平化
ALL_AI_KEYWORDS = set()
for category in AI_IDENTITY_KEYWORDS.values():
    for kw in category:
        ALL_AI_KEYWORDS.add(kw.upper())

# 关键词权重配置
KEYWORD_WEIGHTS = {
    'explicit_ai': 3.0,
    'roleplay': 2.8,
    'automation': 2.8,
    'naming_patterns': 2.5,
    'tech': 1.5,
    'business': 1.2,
    'content_creation': 1.3,
}

# ==================== AI内容模式（增强版）====================
AI_CONTENT_PATTERNS = {
    # AI生成特征
    "ai_generated": [
        r'用\s*AI\s*[生成创作绘制画写作图视频音乐]',
        r'以下\s*(内容|图片|文案|脚本|文章)\s*(由|是|为)\s*AI',
        r'AI\s*[生成创作绘制画]',
        r'人工智能\s*[生成创作绘制画]',
        r'大模型\s*[生成创作]',
        r'(ChatGPT|Claude|GPT|Midjourney)\s*[生成创作]',
        r'数字人\s*[直播发布运营]',
        r'虚拟主播?\s*(直播|带货|互动)',
        r'由\s*AI\s*生成',
        r'AI\s*创作',
        r'AI\s*辅助',
        r'AI\s*协作',
    ],
    # AI图片生成模式（新增）
    "ai_image_generation": [
        r'图片\s*(由|是)\s*AI\s*生成',
        r'AI\s*[绘制作生]\s*(图|画|插画|海报|封面|头像|壁纸)',
        r'(Midjourney|MJ|Stable\s*Diffusion|SD|DALL-E|DALLE)\s*[生成绘制作]',
        r'AI\s*绘图',
        r'AI\s*作画',
        r'AI\s*插画',
        r'AI\s*生成\s*(图|画|图片|图像)',
        r'(用|使用)\s*AI\s*(画|绘|制作|生成)',
        r'AI\s*艺术',
        r'AI\s*设计',
        r'AI\s*海报',
        r'AI\s*封面',
        r'AI\s*头像',
        r'AI\s*壁纸',
        r'AI\s*Logo',
        r'AI\s*模特',
        r'AI\s*换脸',
        r'AI\s*抠图',
        r'AI\s*修图',
        r'AI\s*美颜',
        r'AI\s*滤镜',
        r'生成\s*(的|式)\s*(图|画|图片)',
        r'AI\s*出图',
        r'AI\s*跑图',
        r'AI\s*炼图',
        r'prompt\s*分享',
        r'提示词\s*分享',
        r'咒语\s*分享',
        r'(MJ|SD)\s*(咒语|提示词|prompt)',
    ],
    # AI代码分享模式（新增）
    "ai_code_generation": [
        r'代码\s*(由|是)\s*AI\s*生成',
        r'AI\s*(写|生成|编写|开发)\s*代码',
        r'AI\s*编程',
        r'AI\s*写代码',
        r'(ChatGPT|GPT|Claude)\s*(写|生成|编写)\s*(代码|程序|脚本)',
        r'AI\s*(辅助|帮助)\s*(编程|写代码|开发)',
        r'Copilot\s*(辅助|生成|写)',
        r'AI\s*代码\s*(助手|补全|生成)',
        r'AI\s*调试',
        r'AI\s*优化\s*代码',
        r'AI\s*重构',
        r'AI\s*代码\s*审查',
        r'AI\s*Bug\s*(检测|修复)',
        r'(用|使用)\s*AI\s*(开发|写|编写)',
        r'AI\s*生成\s*(函数|类|模块|接口)',
        r'AI\s*写\s*(脚本|程序|工具)',
    ],
    # AI助手开场白模式（新增）
    "ai_greeting_patterns": [
        r'^你好[，,！!。]',
        r'^您好[，,！!。]',
        r'^哈喽[，,！!。]',
        r'^嗨[，,！!。]',
        r'^嘿[，,！!。]',
        r'^诶[，,！!。]',
        r'^(你好|您好|哈喽|嗨|嘿)[，,]\s*(我是|我叫)',
        r'^(我是|我叫)\s*(AI|人工智能|助手|小助手|智能助手)',
        r'很高兴\s*(为您|为您|能)\s*(服务|帮助|解答)',
        r'有什么\s*(可以|能)\s*(帮|帮助|为您)',
        r'请问\s*(有什么|需要)\s*(可以|能)\s*(帮|帮助)',
        r'我是\s*(您的|你的)\s*(AI|智能)\s*(助手|小助手)',
        r'作为\s*(AI|人工智能|智能助手)',
        r'我\s*(是|作为)\s*(一个|一款)\s*(AI|人工智能)',
    ],
    # AI人格化回复模式（新增）
    "ai_personality_patterns": [
        r'作为\s*(AI|人工智能|助手|模型|语言模型)',
        r'我\s*(是|作为)\s*(AI|人工智能|助手|模型|语言模型)',
        r'抱歉[，,]?\s*(我|作为)',
        r'我\s*(无法|不能|不可以)',
        r'我的\s*(训练|知识)\s*(数据|库|范围)',
        r'截止\s*(到|于)\s*(\d{4}|现在|今日|目前)',
        r'根据\s*(我的|其)\s*(训练|知识)',
        r'请注意[，,]?\s*(我|AI|这是)',
        r'(我|AI)\s*(没有|不具备)\s*(情感|意识|主观)',
        r'我\s*(只是|仅仅是)\s*(一个|一款)\s*(AI|程序|模型)',
        r'(建议|推荐)\s*(您|你)\s*(咨询|询问|联系)',
        r'(这|此)\s*(超出了|不在)\s*我的\s*(能力|范围|知识)',
        r'我\s*(可以|能够|帮助)\s*(为您|帮你|为您)',
        r'如果您\s*(需要|想要|希望)',
        r'请\s*(告诉我|提供|输入)',
        r'(希望|愿)\s*(这|此)\s*(能|对您)\s*(帮助|有用)',
        r'还有\s*(什么|其他)\s*(可以|能)\s*(帮|帮助)',
        r'欢迎\s*(随时|继续)\s*(提问|咨询)',
    ],
    # AI工具测评/教程
    "ai_tutorial": [
        r'(ChatGPT|Claude|GPT-4|文心一言|通义千问|Kimi|豆包|智谱)\s*(使用|使用技巧|教程|指南|注册|申请)',
        r'如何\s*用\s*AI',
        r'AI\s*(提效|提升|赋能|助力)',
        r'(Prompt|提示词)\s*(工程|技巧|优化|撰写|写法)',
        r'提示词\s*(工程|技巧|优化|撰写|写法|分享)',
        r'(AI|人工智能)\s*(变现|赚钱|副业|收入|月入|日入)',
        r'免费\s*(AI|ChatGPT|Claude)',
        r'(AI|ChatGPT)\s*(注册|登录|申请|体验|试用)',
        r'(GPT-4|GPT4|GPT-4o)\s*(使用|教程|技巧|指南)',
        r'(Claude3|Claude-3)\s*(使用|教程|技巧|指南)',
        r'(Gemini|Gemini-Pro)\s*(使用|教程|技巧|指南)',
        r'(Llama|Llama2|Llama3)\s*(使用|教程|部署)',
        r'(Midjourney|MJ)\s*(使用|教程|技巧|指南|注册)',
        r'(Stable\s*Diffusion|SD)\s*(使用|教程|部署|安装)',
        r'(Sora|Runway)\s*(使用|教程|体验)',
    ],
    # AI角色扮演特征
    "roleplay_patterns": [
        r'^(你好|您好|哈喽|嗨|嘿|诶)\s*[，,]',
        r'作为\s*(AI|人工智能|助手|模型)',
        r'我\s*是\s*(AI|人工智能|助手|模型|语言模型)',
        r'抱歉[,，]?\s*作为',
        r'我\s*无法',
        r'我的\s*训练\s*数据',
        r'截止\s*(到|于)\s*(\d{4}|现在|今日)',
        r'根据\s*(我的|其)\s*(训练|知识)',
        r'请注意[,，]?\s*(我|AI)',
        r'很高兴\s*(为|能|帮助)',
        r'有什么\s*(可以|能)\s*(帮助|帮到)',
        r'下面\s*(是|给)',
    ],
    # 自动化操作痕迹
    "automation_signs": [
        r'^\d+[.、]\s*\S',
        r'(本文|内容|文章)\s*[摘编转自据]',
        r'标签[:：]',
        r'话题[:：]',
        r'更多\s*(内容|资讯|信息)\s*(请|见|关注)',
        r'转发\s*(微博|本微博|这条)',
        r'via\s*@',
        r'图片\s*(来源|来自|转自)',
        r'数据\s*(来源|来自|截止)',
        r'\[定时发布\]',
        r'\[自动发布\]',
        r'#每日',
        r'#早安',
        r'#晚安',
        r'自动\s*(发布|推送|更新)',
        r'定时\s*(发布|推送|更新)',
        r'机器人\s*(发布|推送|回复)',
    ],
    # MCP/Agent特征
    "mcp_signs": [
        r'MCP',
        r'模型上下文协议',
        r'Function\s*Calling',
        r'工具调用',
        r'Agent',
        r'智能体',
        r'工作流',
        r'workflow',
        r'AutoGPT',
        r'AutoAgent',
        r'LangChain',
        r'LlamaIndex',
        r'AI\s*Agent',
        r'AI\s*工作流',
        r'AI\s*自动化',
    ]
}

# ==================== 反AI模式（真人特征）====================
HUMAN_CONTENT_PATTERNS = {
    # 真人生活分享
    "life_sharing": [
        r'今天\s*(去|来|回|到|在)',
        r'刚(刚)?\s*(吃|喝|买|逛|看)',
        r'(早上|上午|中午|下午|晚上|凌晨|半夜|夜里)\s*(去|在|刚)',
        r'(吃了|喝了|买了|看了|去了|玩了)',
        r'好累|好困|好开心|好难过|好兴奋',
        r'(突然|居然|竟然|没想到)\s*(发现|觉得|看到)',
        r'(老公|老婆|男朋友|女朋友|对象|孩子|爸妈|妈妈|爸爸)\s*(说|让|给|陪)',
        r'周末|假期|放假|休息',
        r'(自拍|拍照|打卡|晒)',
        r'我\s*(觉得|认为|想|感觉)',
        r'今天\s*天气',
    ],
    # 真人互动特征
    "human_interaction": [
        r'哈哈|哈哈哈|笑死|笑喷|笑抽',
        r'(呜呜|哭了|流泪|感动|泪目)',
        r'求|帮|帮帮|跪求|求求',
        r'!(?!.*AI)',
        r'[～~!]{2,}',
        r'\[.*\]\s*\[.*\]\s*\[.*\]',
        r'[\ud83c\udf00-\ud83d\udeff]',
    ],
    # 非AI专业内容
    "non_ai_content": [
        r'(房产|买房|卖房|租房)|房价',
        r'(股票|基金|理财|投资)|股市',
        r'(恋爱|相亲|约会|单身)|感情',
        r'(考研|考公|求职|面试)|考试',
        r'(养生|减肥|健身|护肤)|美容',
        r'(美食|餐厅|外卖|烹饪)|食谱',
        r'(电影|追剧|综艺|追番)|剧集',
        r'(旅游|旅行|出行|机票)|酒店',
    ]
}


# ==================== 验证结果数据类 ====================
@dataclass
class VerificationResult:
    is_ai: bool
    confidence: float
    category: str
    reason: str
    tags: List[str]
    level_scores: Dict[str, float]
    model_votes: Dict[str, dict]
    behavior_analysis: dict
    automation_signs: List[str]
    human_signs: List[str]

    def to_dict(self) -> dict:
        return asdict(self)


# ==================== 日志系统 ====================
def setup_logger(output_dir='weibo_ai_data'):
    os.makedirs(output_dir, exist_ok=True)
    log_file = os.path.join(output_dir, f'collect_{datetime.now():%Y%m%d_%H%M%S}.log')
    logger = logging.getLogger('weibo_ai')
    logger.setLevel(logging.DEBUG)
    logger.handlers.clear()
    fh = logging.FileHandler(log_file, encoding='utf-8')
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(logging.Formatter('%(asctime)s [%(levelname)s] %(message)s'))
    ch = logging.StreamHandler()
    ch.setLevel(logging.INFO)
    ch.setFormatter(logging.Formatter('[%(levelname)s] %(message)s'))
    logger.addHandler(fh)
    logger.addHandler(ch)
    return logger


LOG = None


# ==================== 工具函数 ====================
def parse_weibo_time(raw):
    if not raw:
        return ''
    raw = str(raw).strip()
    if re.match(r'\d{4}-\d{2}-\d{2}', raw):
        return raw
    if raw.isdigit():
        try:
            ts = int(raw)
            if ts > 1e12:
                ts = ts / 1000
            return datetime.fromtimestamp(ts, tz=CST).isoformat()
        except (ValueError, OSError):
            return raw
    try:
        dt = parsedate_to_datetime(raw)
        return dt.astimezone(CST).isoformat()
    except Exception:
        pass
    for fmt in ['%Y-%m-%d %H:%M:%S', '%a %b %d %H:%M:%S %z %Y']:
        try:
            return datetime.strptime(raw, fmt).isoformat()
        except ValueError:
            continue
    return raw


def clean_html(text):
    if not text:
        return ''
    text = re.sub(r'<br\s*/?>', '\n', text)
    text = re.sub(r'<a[^>]*>@([^<]+)</a>', r'@\1', text)
    text = re.sub(r'<a[^>]*class="k"[^>]*>#([^#]+)#</a>', r'#\1#', text)
    text = re.sub(r'<a[^>]*href="([^"]*)"[^>]*>[^<]*</a>', r'\1', text)
    text = re.sub(r'<[^>]+>', '', text)
    entity_map = {
        '&nbsp;': ' ', '&amp;': '&', '&lt;': '<', '&gt;': '>',
        '&quot;': '"', '&apos;': "'", '&hellip;': '…',
        '&mdash;': '—', '&ndash;': '–',
    }
    for old, new in entity_map.items():
        text = text.replace(old, new)
    text = re.sub(r'&#x([0-9a-fA-F]+);', lambda m: chr(int(m.group(1), 16)), text)
    text = re.sub(r'&#(\d+);', lambda m: chr(int(m.group(1))), text)
    text = re.sub(r'[ \t]+', ' ', text)
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


def is_recent(iso_time, days=90):
    if not iso_time:
        return False
    try:
        dt = datetime.fromisoformat(iso_time)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=CST)
        return dt > datetime.now(CST) - timedelta(days=days)
    except (ValueError, TypeError):
        return False


def time_freshness(iso_time):
    if not iso_time:
        return 'unknown'
    try:
        dt = datetime.fromisoformat(iso_time)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=CST)
        age = (datetime.now(CST) - dt).days
        if age <= 7:
            return 'A_7天内'
        elif age <= 30:
            return 'B_30天内'
        elif age <= 90:
            return 'C_90天内'
        return 'D_更早'
    except (ValueError, TypeError):
        return 'unknown'


def calculate_content_fingerprint(content: str) -> str:
    """计算内容指纹用于去重"""
    normalized = re.sub(r'[^\w\u4e00-\u9fff]', '', content.lower())
    return hashlib.md5(normalized.encode()).hexdigest()[:16]


def safe_json_parse(text: str, default=None, repair: bool = True) -> Optional[dict]:
    """
    安全的JSON解析函数
    支持不完整JSON修复、编码问题处理

    Args:
        text: JSON字符串
        default: 解析失败时的默认返回值
        repair: 是否尝试修复不完整的JSON

    Returns:
        解析后的字典或默认值
    """
    if not text or not isinstance(text, str):
        return default

    text = text.strip()
    if not text:
        return default

    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        LOG.debug(f'JSON解析失败: {e}')

        if repair:
            repaired = _repair_json(text)
            if repaired:
                try:
                    return json.loads(repaired)
                except json.JSONDecodeError:
                    pass

        try:
            text_utf8 = text.encode('utf-8', errors='ignore').decode('utf-8')
            return json.loads(text_utf8)
        except (json.JSONDecodeError, UnicodeDecodeError):
            pass

        if default is not None:
            return default
        return None


def _repair_json(text: str) -> Optional[str]:
    """
    尝试修复不完整的JSON
    """
    if not text:
        return None

    text = text.strip()

    if not text.startswith('{') and not text.startswith('['):
        if '{' in text:
            start = text.index('{')
            text = text[start:]
        elif '[' in text:
            start = text.index('[')
            text = text[start:]
        else:
            return None

    open_braces = text.count('{') - text.count('}')
    open_brackets = text.count('[') - text.count(']')

    if open_braces > 0:
        text += '}' * open_braces
    if open_brackets > 0:
        text += ']' * open_brackets

    text = re.sub(r',\s*([}\]])', r'\1', text)
    text = re.sub(r'"\s*:\s*}', '"": null}', text)
    text = re.sub(r'"\s*:\s*,', '"": null,', text)

    return text


def validate_post_data(post: dict) -> Tuple[bool, List[str]]:
    """
    验证帖子数据完整性

    Returns:
        (是否有效, 错误消息列表)
    """
    errors = []

    if not isinstance(post, dict):
        return False, ['帖子数据不是字典类型']

    if not post.get('mid'):
        errors.append('缺少帖子ID(mid)')

    if not post.get('uid'):
        errors.append('缺少用户ID(uid)')

    content = post.get('内容', '')
    if content and len(content) > 5000:
        errors.append(f'内容过长({len(content)}字符)')

    likes = post.get('点赞', 0)
    if not isinstance(likes, (int, float)) or likes < 0:
        post['点赞'] = 0

    reposts = post.get('转发', 0)
    if not isinstance(reposts, (int, float)) or reposts < 0:
        post['转发'] = 0

    comments = post.get('评论', 0)
    if not isinstance(comments, (int, float)) or comments < 0:
        post['评论'] = 0

    return len(errors) == 0, errors


def validate_user_data(user: dict) -> Tuple[bool, List[str]]:
    """
    验证用户数据完整性

    Returns:
        (是否有效, 错误消息列表)
    """
    errors = []

    if not isinstance(user, dict):
        return False, ['用户数据不是字典类型']

    if not user.get('uid'):
        errors.append('缺少用户ID(uid)')

    followers = user.get('粉丝数', 0)
    if not isinstance(followers, (int, float)) or followers < 0:
        user['粉丝数'] = 0

    following = user.get('关注数', 0)
    if not isinstance(following, (int, float)) or following < 0:
        user['关注数'] = 0

    return len(errors) == 0, errors


def safe_get_nested(data: dict, *keys, default=None):
    """
    安全获取嵌套字典的值

    Args:
        data: 字典数据
        *keys: 键路径
        default: 默认值

    Returns:
        找到的值或默认值
    """
    if not isinstance(data, dict):
        return default

    current = data
    for key in keys:
        if isinstance(current, dict) and key in current:
            current = current[key]
        else:
            return default
    return current


# ==================== 五层验证体系 ====================
class FiveLevelVerifier:
    """五层验证体系实现"""

    def __init__(self, config: dict):
        self.config = config
        self.mimo = None
        self.deepseek = None
        self.qwen = None
        self._init_models()
        self.verification_cache = {}

    def _init_models(self):
        """初始化各模型客户端"""
        # MiMo
        mimo_key = self.config.get('mimo_api_key')
        if mimo_key and mimo_key != 'YOUR_MIMO_API_KEY':
            self.mimo = MIMOClient(
                api_key=mimo_key,
                api_base=self.config.get('mimo_api_base', 'https://api.xiaomimimo.com/v1'),
                model=self.config.get('mimo_model', 'mimo-v2-pro')
            )
            LOG.info(f'MiMo模型已加载: {self.config.get("mimo_model")}')

        # DeepSeek
        deepseek_key = self.config.get('deepseek_api_key')
        if deepseek_key and deepseek_key != 'YOUR_DEEPSEEK_API_KEY':
            self.deepseek = DeepSeekClient(
                api_key=deepseek_key,
                api_base=self.config.get('deepseek_api_base', 'https://api.deepseek.com/v1'),
                model=self.config.get('deepseek_model', 'deepseek-chat')
            )
            LOG.info(f'DeepSeek模型已加载: {self.config.get("deepseek_model")}')

        # 千问
        qwen_key = self.config.get('qwen_api_key')
        if qwen_key and qwen_key != 'YOUR_QWEN_API_KEY':
            self.qwen = QianWenClient(
                api_key=qwen_key,
                api_base=self.config.get('qwen_api_base', 'https://dashscope.aliyuncs.com/compatible-mode/v1'),
                model=self.config.get('qwen_model', 'qwen-plus')
            )
            LOG.info(f'千问模型已加载: {self.config.get("qwen_model")}')

    @property
    def available_models(self) -> int:
        """返回可用模型数量"""
        count = 0
        if self.mimo and self.mimo.available: count += 1
        if self.deepseek and self.deepseek.available: count += 1
        if self.qwen and self.qwen.available: count += 1
        return count

    def verify(self, profile: dict, posts: list) -> VerificationResult:
        """
        执行五层验证
        返回: VerificationResult对象
        """
        if not posts:
            return VerificationResult(
                is_ai=False, confidence=0, category='unknown',
                reason='无帖子数据', tags=[], level_scores={},
                model_votes={}, behavior_analysis={},
                automation_signs=[], human_signs=[]
            )

        # L1: 基础关键词筛选
        l1_score, l1_reasons = self._level1_keyword_filter(profile)
        LOG.debug(f'L1关键词筛选: {l1_score}分 - {l1_reasons}')

        # L2: 内容模式分析
        l2_score, l2_reasons = self._level2_content_analysis(posts)
        LOG.debug(f'L2内容分析: {l2_score}分 - {l2_reasons}')

        # L3: 行为模式分析
        l3_score, l3_reasons, behavior_analysis = self._level3_behavior_analysis(profile, posts)
        LOG.debug(f'L3行为分析: {l3_score}分 - {l3_reasons}')

        # 累计分数
        cumulative_score = l1_score + l2_score + l3_score

        # 检测自动化痕迹和真人特征
        automation_signs = self._detect_automation_signs(posts)
        human_signs = self._detect_human_signs(posts)

        # L4: 大模型初筛 (需要累计分数≥50)
        l4_result = None
        l4_score = 0
        if cumulative_score >= 50 and self.deepseek and self.deepseek.available:
            l4_result = self._level4_model_screening(profile, posts)
            if l4_result:
                l4_score = l4_result.get('confidence', 0) * 30
                LOG.debug(f'L4大模型初筛: {l4_score}分 - {l4_result.get("reason", "")}')

        # L5: 多模型交叉验证 (需要L4置信度≥0.7)
        l5_result = None
        l5_score = 0
        model_votes = {}
        if l4_result and l4_result.get('confidence', 0) >= self.config.get('l4_threshold', 0.7):
            l5_result, model_votes = self._level5_cross_validation(profile, posts)
            if l5_result:
                l5_score = l5_result.get('confidence', 0) * 40
                LOG.debug(f'L5交叉验证: {l5_score}分')

        # 综合判断
        final_score = cumulative_score + l4_score + l5_score
        is_ai, confidence, category, reason = self._aggregate_final_result(
            l1_score, l2_score, l3_score, l4_result, l5_result,
            automation_signs, human_signs
        )

        # 生成标签
        tags = self._generate_tags(l1_reasons, l2_reasons, l3_reasons, category, automation_signs)

        return VerificationResult(
            is_ai=is_ai,
            confidence=round(confidence, 2),
            category=category,
            reason=reason,
            tags=tags,
            level_scores={
                'L1_keyword': l1_score,
                'L2_content': l2_score,
                'L3_behavior': l3_score,
                'L4_model': l4_score,
                'L5_cross': l5_score,
                'total': final_score
            },
            model_votes=model_votes,
            behavior_analysis=behavior_analysis,
            automation_signs=automation_signs,
            human_signs=human_signs
        )

    def _level1_keyword_filter(self, profile: dict) -> Tuple[float, List[str]]:
        """L1: 基础关键词筛选 (0-40分)"""
        score = 0
        reasons = []

        # 合并所有文本
        bio = profile.get('简介', '') + ' ' + profile.get('昵称', '') + ' ' + profile.get('认证', '')
        bio_upper = bio.upper()

        # 各类关键词匹配（带权重）
        for category, keywords in AI_IDENTITY_KEYWORDS.items():
            weight = KEYWORD_WEIGHTS.get(category, 1.0)
            hits = [kw for kw in keywords if kw.upper() in bio_upper]
            if hits:
                category_score = min(len(hits) * 3 * weight, 15)
                score += category_score
                reasons.append(f'{category}:{",".join(hits[:3])}')

        # 认证信息加分
        verify = profile.get('认证', '')
        if verify:
            if any(kw in verify for kw in ['科技', 'AI', '人工智能', '互联网', '技术', '数码', '软件']):
                score += 10
                reasons.append(f'科技认证:{verify[:20]}')
            elif any(kw in verify for kw in ['企业', '公司', '官方']):
                score += 5
                reasons.append('企业认证')

        return min(score, 40), reasons

    def _level2_content_analysis(self, posts: list) -> Tuple[float, List[str]]:
        """L2: 内容模式分析 (0-35分)"""
        if not posts:
            return 0, ['无帖子数据']

        score = 0
        reasons = []

        ai_pattern_count = 0
        tutorial_count = 0
        roleplay_count = 0
        automation_count = 0
        mcp_count = 0
        ai_image_count = 0
        ai_code_count = 0
        ai_greeting_count = 0
        ai_personality_count = 0

        for post in posts:
            content = post.get('内容', '')
            content_upper = content.upper()

            # AI生成特征
            for pattern in AI_CONTENT_PATTERNS['ai_generated']:
                if re.search(pattern, content, re.IGNORECASE):
                    ai_pattern_count += 1
                    break

            # AI图片生成模式
            for pattern in AI_CONTENT_PATTERNS.get('ai_image_generation', []):
                if re.search(pattern, content, re.IGNORECASE):
                    ai_image_count += 1
                    break

            # AI代码生成模式
            for pattern in AI_CONTENT_PATTERNS.get('ai_code_generation', []):
                if re.search(pattern, content, re.IGNORECASE):
                    ai_code_count += 1
                    break

            # AI助手开场白模式
            for pattern in AI_CONTENT_PATTERNS.get('ai_greeting_patterns', []):
                if re.search(pattern, content, re.IGNORECASE):
                    ai_greeting_count += 1
                    break

            # AI人格化回复模式
            for pattern in AI_CONTENT_PATTERNS.get('ai_personality_patterns', []):
                if re.search(pattern, content, re.IGNORECASE):
                    ai_personality_count += 1
                    break

            # AI教程/测评
            for pattern in AI_CONTENT_PATTERNS['ai_tutorial']:
                if re.search(pattern, content, re.IGNORECASE):
                    tutorial_count += 1
                    break

            # 角色扮演特征
            for pattern in AI_CONTENT_PATTERNS['roleplay_patterns']:
                if re.search(pattern, content, re.IGNORECASE):
                    roleplay_count += 1
                    break

            # 自动化痕迹
            for pattern in AI_CONTENT_PATTERNS['automation_signs']:
                if re.search(pattern, content, re.IGNORECASE):
                    automation_count += 1
                    break

            # MCP/Agent特征
            for pattern in AI_CONTENT_PATTERNS['mcp_signs']:
                if re.search(pattern, content, re.IGNORECASE):
                    mcp_count += 1
                    break

        total = len(posts)
        if total > 0:
            # AI生成特征 (最高12分)
            ai_ratio = ai_pattern_count / total
            if ai_ratio >= 0.25:
                score += min(ai_ratio * 40, 12)
                reasons.append(f'AI生成声明:{ai_ratio:.0%}')

            # AI图片生成 (最高6分)
            ai_image_ratio = ai_image_count / total
            if ai_image_ratio >= 0.15:
                score += min(ai_image_ratio * 30, 6)
                reasons.append(f'AI图片生成:{ai_image_ratio:.0%}')

            # AI代码生成 (最高5分)
            ai_code_ratio = ai_code_count / total
            if ai_code_ratio >= 0.1:
                score += min(ai_code_ratio * 35, 5)
                reasons.append(f'AI代码分享:{ai_code_ratio:.0%}')

            # AI助手开场白 (最高4分)
            ai_greeting_ratio = ai_greeting_count / total
            if ai_greeting_ratio >= 0.15:
                score += min(ai_greeting_ratio * 25, 4)
                reasons.append(f'AI开场白模式:{ai_greeting_ratio:.0%}')

            # AI人格化回复 (最高5分)
            ai_personality_ratio = ai_personality_count / total
            if ai_personality_ratio >= 0.15:
                score += min(ai_personality_ratio * 30, 5)
                reasons.append(f'AI人格化回复:{ai_personality_ratio:.0%}')

            # AI教程内容 (最高6分)
            tutorial_ratio = tutorial_count / total
            if tutorial_ratio >= 0.15:
                score += min(tutorial_ratio * 30, 6)
                reasons.append(f'AI教程内容:{tutorial_ratio:.0%}')

            # 角色扮演 (最高4分)
            roleplay_ratio = roleplay_count / total
            if roleplay_ratio >= 0.15:
                score += min(roleplay_ratio * 20, 4)
                reasons.append(f'角色扮演特征:{roleplay_ratio:.0%}')

            # 自动化痕迹 (最高5分)
            auto_ratio = automation_count / total
            if auto_ratio >= 0.25:
                score += min(auto_ratio * 18, 5)
                reasons.append(f'自动化痕迹:{auto_ratio:.0%}')

            # MCP/Agent特征 (最高4分)
            mcp_ratio = mcp_count / total
            if mcp_ratio >= 0.08:
                score += min(mcp_ratio * 35, 4)
                reasons.append(f'MCP/Agent特征:{mcp_ratio:.0%}')

        return min(score, 35), reasons

    def _level3_behavior_analysis(self, profile: dict, posts: list) -> Tuple[float, List[str], dict]:
        """L3: 行为模式分析 (0-35分)"""
        if not posts:
            return 0, ['无帖子数据'], {}

        score = 0
        reasons = []
        analysis = {
            'posting_pattern': 'unknown',
            'content_style': 'unknown',
            'interaction_level': 'unknown',
            'content_diversity': 'unknown',
            'follower_ratio': 'unknown',
            'automation_indicators': [],
            'human_indicators': []
        }

        # 1. 发帖时间分析（增强版）
        posting_times = []
        for post in posts:
            time_str = post.get('发布时间', '')
            if time_str:
                try:
                    dt = datetime.fromisoformat(time_str)
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=CST)
                    posting_times.append(dt)
                except:
                    pass

        if len(posting_times) >= 5:
            hours = [dt.hour for dt in posting_times]
            weekdays = [dt.weekday() for dt in posting_times]

            # 检测24小时分布
            hour_counts = {}
            for h in hours:
                hour_counts[h] = hour_counts.get(h, 0) + 1

            # 如果覆盖超过16个小时，可能是自动化
            if len(hour_counts) >= 16:
                score += 6
                reasons.append(f'24小时发帖分布({len(hour_counts)}小时)')
                analysis['automation_indicators'].append('24小时发帖分布')
            elif len(hour_counts) >= 12:
                score += 3
                reasons.append(f'广泛时间分布({len(hour_counts)}小时)')

            # 检测规律性间隔
            sorted_times = sorted(posting_times)
            intervals = []
            for i in range(1, len(sorted_times)):
                delta = (sorted_times[i] - sorted_times[i - 1]).total_seconds() / 3600
                intervals.append(delta)

            if intervals:
                avg_interval = sum(intervals) / len(intervals)
                if avg_interval > 0 and len(intervals) >= 3:
                    variance = sum((x - avg_interval) ** 2 for x in intervals) / len(intervals)
                    std_dev = variance ** 0.5
                    cv = std_dev / avg_interval if avg_interval > 0 else 0

                    if variance < 4:
                        score += 8
                        reasons.append(f'发帖间隔极其规律({avg_interval:.1f}h)')
                        analysis['automation_indicators'].append('规律性发帖间隔')
                    elif cv < 0.5:
                        score += 4
                        reasons.append(f'发帖间隔较规律({avg_interval:.1f}h)')

            # 检测每天分布（工作日vs周末）
            weekday_count = sum(1 for w in weekdays if w < 5)
            weekend_count = len(weekdays) - weekday_count
            if len(weekdays) >= 10:
                weekday_ratio = weekday_count / len(weekdays)
                if weekday_ratio > 0.9 or weekday_ratio < 0.1:
                    score += 2
                    reasons.append('发帖时间极端集中')
                    analysis['automation_indicators'].append('极端时间分布')

        # 2. 内容多样性分析（新增）
        all_content = ' '.join([p.get('内容', '') for p in posts])
        if all_content:
            words = re.findall(r'[\u4e00-\u9fff]+|[a-zA-Z]+', all_content)
            unique_words = set(words)

            if len(words) > 0:
                vocabulary_richness = len(unique_words) / len(words)
                analysis['content_diversity'] = f'{vocabulary_richness:.2f}'

                if vocabulary_richness < 0.15:
                    score += 5
                    reasons.append(f'词汇丰富度低({vocabulary_richness:.2f})')
                    analysis['automation_indicators'].append('低词汇丰富度')
                elif vocabulary_richness > 0.5:
                    analysis['human_indicators'].append('高词汇丰富度')

            sentence_endings = re.findall(r'[。！？.!?]', all_content)
            if len(sentence_endings) > 0:
                avg_sentence_len = len(all_content) / len(sentence_endings)
                if avg_sentence_len < 15 or avg_sentence_len > 100:
                    score += 2
                    reasons.append(f'句式模式异常(平均{avg_sentence_len:.0f}字/句)')

        # 3. 内容长度分析
        content_lengths = [len(p.get('内容', '')) for p in posts]
        if content_lengths:
            avg_length = sum(content_lengths) / len(content_lengths)
            if avg_length > 0:
                variance = sum((l - avg_length) ** 2 for l in content_lengths) / len(content_lengths)
                cv = (variance ** 0.5) / avg_length if avg_length > 0 else 0

                if cv < 0.3 and avg_length > 50:
                    score += 4
                    reasons.append(f'内容长度高度一致(CV={cv:.2f})')
                    analysis['automation_indicators'].append('内容长度一致')

        # 4. 互动数据分析（增强版）
        engagements = []
        for post in posts:
            likes = post.get('点赞', 0) or 0
            reposts = post.get('转发', 0) or 0
            comments = post.get('评论', 0) or 0
            engagements.append(likes + reposts * 2 + comments * 3)

        if engagements:
            avg_engagement = sum(engagements) / len(engagements)
            if avg_engagement < 3:
                score += 4
                reasons.append('互动量极低(可能自动化)')
                analysis['automation_indicators'].append('低互动量')
            elif avg_engagement > 100:
                analysis['human_indicators'].append('高互动量')

            engagement_variance = sum((e - avg_engagement) ** 2 for e in engagements) / len(engagements)
            engagement_cv = (engagement_variance ** 0.5) / avg_engagement if avg_engagement > 0 else 0
            if engagement_cv < 0.3:
                score += 2
                reasons.append('互动量分布异常均匀')
                analysis['automation_indicators'].append('均匀互动分布')

        # 5. 粉丝/关注比例分析（新增）
        followers = profile.get('粉丝数', 0) or 0
        following = profile.get('关注数', 0) or 0
        if followers > 0 and following > 0:
            ratio = followers / following
            analysis['follower_ratio'] = f'{ratio:.2f}'

            if ratio < 0.1:
                score += 3
                reasons.append(f'粉丝/关注比异常低({ratio:.2f})')
                analysis['automation_indicators'].append('异常粉丝比')
            elif ratio > 10:
                analysis['human_indicators'].append('高粉丝关注比')
        elif following > 100 and followers < 10:
            score += 3
            reasons.append('关注多粉丝少(可能机器人)')
            analysis['automation_indicators'].append('异常粉丝结构')

        # 6. 情感分析
        emotional_indicators = ['哈哈', '哈哈哈', '笑死', '呜呜', '感动', '开心', '难过', '生气', '喜欢', '爱了',
                                '绝了', '太棒了', '太好了']
        emotional_count = 0
        for post in posts:
            content = post.get('内容', '')
            if any(e in content for e in emotional_indicators):
                emotional_count += 1

        if emotional_count > len(posts) * 0.4:
            analysis['human_indicators'].append('大量情感表达')
        elif emotional_count < len(posts) * 0.1:
            score += 3
            reasons.append('情感表达稀少(可能AI)')
            analysis['automation_indicators'].append('低情感表达')

        return min(score, 35), reasons, analysis

    def _level4_model_screening(self, profile: dict, posts: list) -> Optional[dict]:
        """L4: 大模型初筛"""
        if not self.deepseek:
            return None

        cache_key = f"l4_{profile.get('uid', '')}"
        if cache_key in self.verification_cache:
            return self.verification_cache[cache_key]

        posts_sample = [p.get('内容', '')[:200] for p in posts[:10]]

        system_prompt = """你是微博AI账号识别专家。严格判断一个账号是否由AI运营或深度使用AI。

判断标准（满足任一即可能是AI账号）：
1. 账号明确声明自己是AI/数字人/虚拟主播
2. 内容主要关于AI工具使用、教程、测评
3. 使用AI生成内容（如"以下内容由AI生成"）
4. 进行AI角色扮演（如Claude、Grok等AI人格化）
5. 推广AI产品/服务/培训
6. 内容显示自动化操作特征（定时发布、固定格式等）

非AI账号特征：
1. 主要分享个人生活、情感、美食、旅行
2. 偶尔提及AI但主要做其他内容
3. 内容有明显真人情感特征（大量哈哈哈、情绪波动）
4. 与AI工具无关的专业内容（法律、医疗、房产等）

严格判断，宁缺毋滥。返回JSON格式。"""

        posts_text = '\n'.join([f"[{i + 1}] {p}" for i, p in enumerate(posts_sample)])

        user_prompt = f"""分析此微博账号：

【账号信息】
昵称: {profile.get('昵称', '')}
简介: {profile.get('简介', '')}
认证: {profile.get('认证', '')}
粉丝数: {profile.get('粉丝数', 0)}

【最近帖子】
{posts_text}

请严格判断，返回JSON格式：
{{"is_ai": true/false, "confidence": 0.0-1.0, "category": "具体AI类型(数字人/AI助手/AI角色扮演/AI工具推广/AI内容创作/其他)", "reason": "详细判断理由", "tags": ["标签1", "标签2"]}}"""

        result = self.deepseek.chat(system_prompt, user_prompt, temperature=0.2)

        if result:
            try:
                m = re.search(r'\{.*\}', result, re.DOTALL)
                if m:
                    parsed = json.loads(m.group())
                    self.verification_cache[cache_key] = parsed
                    return parsed
            except (json.JSONDecodeError, ValueError):
                pass

        return None

    def _level5_cross_validation(self, profile: dict, posts: list) -> Tuple[Optional[dict], dict]:
        """L5: 多模型交叉验证"""
        posts_sample = [p.get('内容', '')[:200] for p in posts[:10]]
        context = {
            'profile': profile,
            'posts_sample': posts_sample,
            'posts_count': len(posts),
            'bio': profile.get('简介', ''),
            'name': profile.get('昵称', ''),
            'verified': profile.get('认证', ''),
            'followers': profile.get('粉丝数', 0),
        }

        # 并行调用各模型
        votes = {}

        def call_model(name, client):
            if client and client.available:
                try:
                    result = client.judge_account(context)
                    if result:
                        return name, result
                except Exception as e:
                    LOG.debug(f'{name}验证失败: {e}')
            return name, None

        models = [
            ('DeepSeek', self.deepseek),
            ('QianWen', self.qwen),
            ('MiMo', self.mimo)
        ]

        with ThreadPoolExecutor(max_workers=3) as executor:
            futures = {executor.submit(call_model, name, client): name for name, client in models}
            for future in as_completed(futures):
                name, result = future.result()
                if result:
                    votes[name] = result

        if not votes:
            return None, {}

        # 统计投票
        ai_votes = sum(1 for r in votes.values() if r.get('is_ai', False))
        total_votes = len(votes)

        # 计算平均置信度
        confidences = [r.get('confidence', 0) for r in votes.values()]
        avg_confidence = sum(confidences) / len(confidences) if confidences else 0

        # 收集分类和标签
        categories = [r.get('category', '') for r in votes.values() if r.get('category')]
        category = max(set(categories), key=categories.count) if categories else 'unknown'

        tags = []
        for r in votes.values():
            tags.extend(r.get('tags', []))
        tags = list(set(tags))[:10]

        # 2/3多数决
        threshold = self.config.get('cross_validation_threshold', 2)
        is_ai = ai_votes >= threshold or (ai_votes >= 2 and avg_confidence >= 0.6)

        # 综合置信度
        final_confidence = avg_confidence if is_ai else (1 - avg_confidence)

        # 生成理由
        reasons = [f"{name}: {'AI' if r.get('is_ai') else '非AI'}(置信度{r.get('confidence', 0):.0%})"
                   for name, r in votes.items()]

        result = {
            'is_ai': is_ai,
            'confidence': final_confidence,
            'category': category,
            'reason': ' | '.join(reasons),
            'tags': tags
        }

        return result, votes

    def _detect_automation_signs(self, posts: list) -> List[str]:
        """检测自动化痕迹"""
        signs = []

        if not posts:
            return signs

        # 检测固定格式
        templates = {}
        for post in posts:
            content = post.get('内容', '')
            # 提取模板（去除具体内容）
            template = re.sub(r'[^\s\u4e00-\u9fff]', 'X', content)
            templates[template] = templates.get(template, 0) + 1

        # 如果有超过30%的帖子使用相似模板
        if templates:
            max_template_ratio = max(templates.values()) / len(posts)
            if max_template_ratio >= 0.3:
                signs.append(f'固定模板使用({max_template_ratio:.0%})')

        # 检测规律性标签
        tag_pattern = re.compile(r'#([^#]+)#')
        all_tags = []
        for post in posts:
            tags = tag_pattern.findall(post.get('内容', ''))
            all_tags.extend(tags)

        if all_tags:
            tag_counts = {}
            for tag in all_tags:
                tag_counts[tag] = tag_counts.get(tag, 0) + 1
            repeated_tags = [tag for tag, count in tag_counts.items() if count >= len(posts) * 0.3]
            if repeated_tags:
                signs.append(f'规律性标签使用:{",".join(repeated_tags[:3])}')

        # 检测定时发布痕迹
        time_patterns = ['每日', '定时', '自动发布', '定时发送']
        for post in posts:
            content = post.get('内容', '')
            if any(p in content for p in time_patterns):
                signs.append('定时发布声明')
                break

        return signs

    def _detect_human_signs(self, posts: list) -> List[str]:
        """检测真人特征"""
        signs = []

        if not posts:
            return signs

        # 检测生活分享
        life_count = 0
        for post in posts:
            content = post.get('内容', '')
            for pattern in HUMAN_CONTENT_PATTERNS['life_sharing']:
                if re.search(pattern, content):
                    life_count += 1
                    break

        if life_count >= len(posts) * 0.3:
            signs.append(f'大量生活分享({life_count / len(posts):.0%})')

        # 检测情感表达
        emotional_count = 0
        for post in posts:
            content = post.get('内容', '')
            for pattern in HUMAN_CONTENT_PATTERNS['human_interaction']:
                if re.search(pattern, content):
                    emotional_count += 1
                    break

        if emotional_count >= len(posts) * 0.3:
            signs.append(f'丰富情感表达({emotional_count / len(posts):.0%})')

        # 检测非AI专业内容
        non_ai_count = 0
        for post in posts:
            content = post.get('内容', '')
            for pattern in HUMAN_CONTENT_PATTERNS['non_ai_content']:
                if re.search(pattern, content):
                    non_ai_count += 1
                    break

        if non_ai_count >= len(posts) * 0.4:
            signs.append('大量非AI专业内容')

        return signs

    def _aggregate_final_result(self, l1: float, l2: float, l3: float,
                                l4: Optional[dict], l5: Optional[dict],
                                auto_signs: List[str], human_signs: List[str]) -> Tuple[bool, float, str, str]:
        """聚合最终结果"""

        # 如果有L5结果，优先使用
        if l5:
            return l5['is_ai'], l5['confidence'], l5['category'], l5['reason']

        # 如果有L4结果且置信度高
        if l4 and l4.get('confidence', 0) >= 0.8:
            return l4['is_ai'], l4['confidence'], l4.get('category', 'unknown'), l4['reason']

        # 基于分数判断
        total_score = l1 + l2 + l3

        # 自动化痕迹加分 (阶梯式)
        if len(auto_signs) >= 1:
            total_score += 8
        if len(auto_signs) >= 3:
            total_score += 15

        # 真人特征减分 (阶梯式)
        if len(human_signs) >= 1:
            total_score -= 10
        if len(human_signs) >= 3:
            total_score -= 25

        # 判断阈值
        is_ai = total_score >= 70

        # 优化综合置信度计算
        # 基础置信度
        base_confidence = total_score / 100

        # 各层级权重贡献 (L1满分40, L2满分30, L3满分30)
        l1_ratio = min(l1 / 40, 1.0) if l1 > 0 else 0
        l2_ratio = min(l2 / 30, 1.0) if l2 > 0 else 0
        l3_ratio = min(l3 / 30, 1.0) if l3 > 0 else 0

        # 加权置信度 (各层级权重)
        weighted_confidence = (
                l1_ratio * 0.35 +  # L1权重35%
                l2_ratio * 0.35 +  # L2权重35%
                l3_ratio * 0.30  # L3权重30%
        )

        # 自动化特征影响 (每个特征增加5%, 最多15%)
        auto_boost = min(len(auto_signs) * 0.05, 0.15)

        # 真人特征影响 (每个特征降低5%, 最多15%)
        human_penalty = min(len(human_signs) * 0.05, 0.15)

        # 最终置信度 (结合基础置信度和加权置信度)
        confidence = min(max(
            (base_confidence + weighted_confidence) / 2 + auto_boost - human_penalty,
            0.1
        ), 0.95)

        # 分类
        if l4:
            category = l4.get('category', 'AI相关')
        elif l2 >= 15:
            category = 'AI内容创作者'
        elif l1 >= 25:
            category = 'AI相关账号'
        else:
            category = '普通账号'

        # 理由
        reasons = []
        if is_ai:
            reasons.append(f'综合评分{total_score:.0f}分(≥70分)')
            if auto_signs:
                reasons.append(f'检测到自动化特征:{",".join(auto_signs[:2])}')
        else:
            reasons.append(f'综合评分{total_score:.0f}分(<70分)')
            if human_signs:
                reasons.append(f'检测到真人特征:{",".join(human_signs[:2])}')

        return is_ai, confidence, category, ' | '.join(reasons)

    def _generate_tags(self, l1_reasons: List[str], l2_reasons: List[str],
                       l3_reasons: List[str], category: str, auto_signs: List[str]) -> List[str]:
        """生成标签"""
        tags = []

        # 从理由中提取标签
        for reason in l1_reasons + l2_reasons + l3_reasons:
            if ':' in reason:
                tag = reason.split(':')[0]
                tags.append(tag)

        # 添加分类标签
        if category and category != 'unknown':
            tags.append(category)

        # 添加自动化标签
        if auto_signs:
            tags.append('自动化特征')

        return list(set(tags))[:10]


# ==================== 大模型客户端类 ====================
class BaseModelClient:
    """大模型客户端基类"""

    def __init__(self, api_key: str, api_base: str, model: str):
        self.api_key = api_key
        self.api_base = api_base
        self.model = model
        self._call_count = 0

    @property
    def available(self) -> bool:
        return bool(self.api_key)

    def chat(self, system: str, user: str, temperature: float = 0.3,
             max_tokens: int = 2048, timeout: int = 60) -> Optional[str]:
        """通用的chat completion调用"""
        if not self.available:
            return None

        self._call_count += 1

        try:
            resp = requests.post(
                f'{self.api_base}/chat/completions',
                headers={
                    'Authorization': f'Bearer {self.api_key}',
                    'Content-Type': 'application/json'
                },
                json={
                    'model': self.model,
                    'messages': [
                        {'role': 'system', 'content': system},
                        {'role': 'user', 'content': user}
                    ],
                    'temperature': temperature,
                    'max_tokens': max_tokens,
                },
                timeout=timeout,
            )
            resp.raise_for_status()
            return resp.json()['choices'][0]['message']['content'].strip()
        except Exception as e:
            LOG.warning(f'[{self.__class__.__name__}] 调用失败: {e}')
            return None

    def judge_account(self, context: dict) -> Optional[dict]:
        """判断账号是否为AI账号（子类需要重写）"""
        raise NotImplementedError


class MIMOClient(BaseModelClient):
    """MiMo模型客户端（已修复API endpoint）"""

    def judge_account(self, context: dict) -> Optional[dict]:
        system = """你是微博AI账号识别专家。严格判断一个账号是否由AI运营或深度使用AI。

判断标准（满足任一即可能是AI账号）：
1. 账号声明自己是AI/数字人/虚拟主播
2. 内容主要关于AI工具使用、教程、测评
3. 使用AI生成内容（如"以下内容由AI生成"）
4. 进行AI角色扮演（如Claude、Grok等AI人格化）
5. 推广AI产品/服务/培训
6. 显示自动化操作特征

非AI账号特征：
1. 主要分享个人生活、情感、美食、旅行
2. 偶尔提及AI但主要做其他内容
3. 内容有明显真人情感特征

严格判断，宁缺毋滥。"""

        posts_text = '\n'.join([f"[{i + 1}] {p}" for i, p in enumerate(context.get('posts_sample', [])[:10])])

        prompt = f"""分析此微博账号：

【账号信息】
昵称: {context.get('name', '')}
简介: {context.get('bio', '')}
认证: {context.get('verified', '')}
粉丝数: {context.get('followers', 0)}

【最近帖子】
{posts_text}

请严格判断，返回JSON格式：
{{"is_ai": true/false, "confidence": 0.0-1.0, "category": "具体AI类型", "reason": "判断理由", "tags": ["标签1", "标签2"]}}"""

        result = self.chat(system, prompt, temperature=0.2)
        if result:
            try:
                m = re.search(r'\{.*\}', result, re.DOTALL)
                if m:
                    return json.loads(m.group())
            except (json.JSONDecodeError, ValueError):
                pass
        return None


class DeepSeekClient(BaseModelClient):
    """DeepSeek模型客户端"""

    def judge_account(self, context: dict) -> Optional[dict]:
        system = """你是一个专业的AI账号识别专家。需要通过账号的简介、发帖内容等判断是否为AI运营账号。

【AI账号类型】
- AI数字人/虚拟主播账号
- AI工具/产品推广账号
- AI教程/培训账号
- AI角色扮演账号（如Claude、Grok等AI人格化）
- AI内容生成账号
- 自动化运营账号

【真人账号特征】
- 个人生活分享（美食、旅行、日常）
- 情感表达（恋爱、友情、亲情）
- 专业知识分享（非AI领域）
- 有明显的真人互动特征

请从内容分析账号的真实性质。返回JSON格式。"""

        posts_text = '\n'.join([f"[{i + 1}] {p}" for i, p in enumerate(context.get('posts_sample', [])[:10])])

        prompt = f"""分析微博账号：

简介: {context.get('bio', '无')}
昵称: {context.get('name', '未知')}
认证: {context.get('verified', '无')}
粉丝数: {context.get('followers', 0)}

帖子内容：
{posts_text}

分析并返回JSON：
{{"is_ai": bool, "confidence": 0.0-1.0, "category": "AI类型", "reason": "理由", "tags": ["标签"]}}"""

        result = self.chat(system, prompt, temperature=0.2)
        if result:
            try:
                m = re.search(r'\{.*\}', result, re.DOTALL)
                if m:
                    return json.loads(m.group())
            except (json.JSONDecodeError, ValueError):
                pass
        return None


class QianWenClient(BaseModelClient):
    """千问模型客户端"""

    def judge_account(self, context: dict) -> Optional[dict]:
        system = """你是AI领域专家，擅长识别微博上的AI运营账号。

请严格判断账号是否为AI相关账号。考虑因素：
1. 账号是否明确声明AI身份
2. 发布内容是否主要是AI工具/教程/产品相关
3. 内容风格是否符合AI生成特征
4. 是否存在AI角色扮演行为
5. 是否有自动化运营痕迹

返回JSON格式判断结果。"""

        posts_text = '\n'.join([f"[{i + 1}] {p}" for i, p in enumerate(context.get('posts_sample', [])[:10])])

        prompt = f"""微博账号分析：

昵称: {context.get('name', '')}
简介: {context.get('bio', '无')}
认证: {context.get('verified', '无')}
粉丝: {context.get('followers', 0)}

近期帖子：
{posts_text}

严格判断，返回：
{{"is_ai": true/false, "confidence": 0.0-1.0, "category": "类型", "reason": "理由", "tags": ["标签"]}}"""

        result = self.chat(system, prompt, temperature=0.2)
        if result:
            try:
                m = re.search(r'\{.*\}', result, re.DOTALL)
                if m:
                    return json.loads(m.group())
            except (json.JSONDecodeError, ValueError):
                pass
        return None


# ==================== SQLite数据库（扩展版）====================
class DatabaseError(Exception):
    """数据库操作错误"""
    pass


class ProgressDB:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self._is_connected = False
        try:
            self.conn = sqlite3.connect(db_path)
            self.conn.execute('PRAGMA journal_mode=WAL')
            self.conn.execute('PRAGMA synchronous=NORMAL')
            self.conn.execute('PRAGMA foreign_keys=ON')
            self._is_connected = True
            self._init_tables()
        except sqlite3.Error as e:
            LOG.error(f'数据库连接失败: {e}')
            raise DatabaseError(f'无法连接数据库: {e}')

    def _execute_with_retry(self, operation, *args, max_retries=3, **kwargs):
        """带重试的数据库操作"""
        last_error = None
        for attempt in range(max_retries):
            try:
                return operation(*args, **kwargs)
            except sqlite3.OperationalError as e:
                last_error = e
                if 'database is locked' in str(e):
                    wait_time = 0.1 * (2 ** attempt)
                    LOG.debug(f'数据库锁定，等待{wait_time}s后重试')
                    time.sleep(wait_time)
                    continue
                raise
            except sqlite3.Error as e:
                last_error = e
                LOG.error(f'数据库操作错误: {e}')
                raise
        raise DatabaseError(f'数据库操作失败(重试{max_retries}次): {last_error}')

    def _init_tables(self):
        """初始化数据库表（扩展版）"""
        try:
            self.conn.executescript("""
                -- 帖子表（增强版）
                CREATE TABLE IF NOT EXISTS posts (
                    mid TEXT PRIMARY KEY, 
                    uid TEXT NOT NULL,
                    data TEXT NOT NULL, 
                    content_fingerprint TEXT,
                    created_at TEXT, 
                    collected_at TEXT NOT NULL,
                    -- 新增元数据字段
                    location TEXT DEFAULT '',
                    visibility TEXT DEFAULT 'public',
                    source_device TEXT DEFAULT '',
                    is_pinned INTEGER DEFAULT 0,
                    favorites_count INTEGER DEFAULT 0,
                    is_long_text INTEGER DEFAULT 0,
                    edit_count INTEGER DEFAULT 0,
                    edit_history TEXT DEFAULT '',
                    -- 新增互动增强字段
                    hot_comments TEXT DEFAULT '',
                    repost_chain_depth INTEGER DEFAULT 0,
                    repost_chain_users TEXT DEFAULT ''
                );

                -- 评论表（增强版）
                CREATE TABLE IF NOT EXISTS comments (
                    cid TEXT PRIMARY KEY, 
                    mid TEXT NOT NULL,
                    data TEXT NOT NULL, 
                    collected_at TEXT NOT NULL,
                    -- 新增互动增强字段
                    is_hot INTEGER DEFAULT 0,
                    like_users TEXT DEFAULT '',
                    reply_chain TEXT DEFAULT ''
                );

                -- 用户表（增强版）
                CREATE TABLE IF NOT EXISTS users (
                    uid TEXT PRIMARY KEY, 
                    data TEXT NOT NULL, 
                    discovered_at TEXT NOT NULL,
                    local_score INTEGER DEFAULT 0, 
                    posts_done INTEGER DEFAULT 0,
                    comments_done INTEGER DEFAULT 0, 
                    ai_verified INTEGER DEFAULT 0,
                    is_ai INTEGER DEFAULT -1, 
                    ai_confidence REAL DEFAULT 0,
                    ai_category TEXT DEFAULT '',
                    ai_tags TEXT DEFAULT '',
                    ai_reason TEXT DEFAULT '',
                    verification_method TEXT DEFAULT '',
                    -- 五层验证分数
                    l1_score REAL DEFAULT 0,
                    l2_score REAL DEFAULT 0,
                    l3_score REAL DEFAULT 0,
                    l4_score REAL DEFAULT 0,
                    l5_score REAL DEFAULT 0,
                    total_score REAL DEFAULT 0,
                    -- 行为分析
                    behavior_analysis TEXT DEFAULT '',
                    automation_signs TEXT DEFAULT '',
                    human_signs TEXT DEFAULT '',
                    -- 模型投票
                    model_votes TEXT DEFAULT '',
                    last_collected TEXT,
                    -- 新增用户资料增强字段
                    birthday TEXT DEFAULT '',
                    constellation TEXT DEFAULT '',
                    education TEXT DEFAULT '',
                    career TEXT DEFAULT '',
                    profile_tags TEXT DEFAULT '',
                    created_at_precise TEXT DEFAULT '',
                    sun_credit TEXT DEFAULT '',
                    weihao TEXT DEFAULT '',
                    verified_detail TEXT DEFAULT ''
                );

                -- 搜索日志表
                CREATE TABLE IF NOT EXISTS search_log (
                    keyword TEXT, 
                    page INTEGER, 
                    time_range TEXT, 
                    collected_at TEXT,
                    PRIMARY KEY(keyword, page, time_range)
                );

                -- 验证历史表
                CREATE TABLE IF NOT EXISTS verification_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, 
                    uid TEXT, 
                    model_name TEXT,
                    result TEXT, 
                    confidence REAL, 
                    timestamp TEXT
                );

                -- 内容指纹表（用于去重）
                CREATE TABLE IF NOT EXISTS content_fingerprints (
                    fingerprint TEXT PRIMARY KEY,
                    mid TEXT,
                    uid TEXT,
                    created_at TEXT
                );

                -- 创建索引
                CREATE INDEX IF NOT EXISTS idx_posts_uid ON posts(uid);
                CREATE INDEX IF NOT EXISTS idx_posts_created ON posts(created_at);
                CREATE INDEX IF NOT EXISTS idx_posts_fingerprint ON posts(content_fingerprint);
                CREATE INDEX IF NOT EXISTS idx_comments_mid ON comments(mid);
                CREATE INDEX IF NOT EXISTS idx_users_isai ON users(is_ai);
                CREATE INDEX IF NOT EXISTS idx_users_localscore ON users(local_score);
                CREATE INDEX IF NOT EXISTS idx_users_ai_verified ON users(ai_verified);
                CREATE INDEX IF NOT EXISTS idx_users_total_score ON users(total_score);
            """)
            self.conn.commit()
        except sqlite3.Error as e:
            LOG.error(f'数据库表初始化失败: {e}')
            raise DatabaseError(f'数据库表初始化失败: {e}')

    def has_post(self, mid: str) -> bool:
        try:
            return self.conn.execute('SELECT 1 FROM posts WHERE mid=?', (str(mid),)).fetchone() is not None
        except sqlite3.Error as e:
            LOG.error(f'查询帖子失败: {e}')
            return False

    def has_content_fingerprint(self, fingerprint: str) -> bool:
        """检查内容指纹是否已存在"""
        try:
            return self.conn.execute('SELECT 1 FROM content_fingerprints WHERE fingerprint=?',
                                     (fingerprint,)).fetchone() is not None
        except sqlite3.Error as e:
            LOG.error(f'查询内容指纹失败: {e}')
            return False

    def save_posts_bulk(self, posts: list) -> int:
        """批量保存帖子（带去重和事务处理）"""
        if not posts:
            return 0

        now = datetime.now(CST).isoformat()
        rows = []
        fingerprint_rows = []

        for p in posts:
            if not p.get('mid'):
                continue

            is_valid, errors = validate_post_data(p)
            if not is_valid:
                LOG.debug(f'帖子数据验证警告 mid={p.get("mid")}: {errors}')

            try:
                content = p.get('内容', '')
                fingerprint = calculate_content_fingerprint(content)

                if self.has_content_fingerprint(fingerprint):
                    continue

                rows.append((
                    str(p['mid']),
                    str(p.get('uid', '')),
                    json.dumps(p, ensure_ascii=False, default=str),
                    fingerprint,
                    p.get('发布时间', ''),
                    now
                ))

                fingerprint_rows.append((
                    fingerprint,
                    str(p['mid']),
                    str(p.get('uid', '')),
                    now
                ))
            except (TypeError, ValueError) as e:
                LOG.warning(f'帖子数据序列化失败 mid={p.get("mid")}: {e}')
                continue

        if not rows:
            return 0

        try:
            cursor = self.conn.cursor()
            cursor.execute('BEGIN TRANSACTION')
            try:
                cursor.executemany(
                    'INSERT OR IGNORE INTO posts(mid,uid,data,content_fingerprint,created_at,collected_at) VALUES(?,?,?,?,?,?)',
                    rows
                )
                cursor.executemany(
                    'INSERT OR IGNORE INTO content_fingerprints(fingerprint,mid,uid,created_at) VALUES(?,?,?,?)',
                    fingerprint_rows
                )
                self.conn.commit()
                return len(rows)
            except sqlite3.Error as e:
                self.conn.rollback()
                LOG.error(f'批量保存帖子失败: {e}')
                return 0
        except sqlite3.Error as e:
            LOG.error(f'数据库事务失败: {e}')
            return 0

    def save_comments_bulk(self, comments: list) -> int:
        if not comments:
            return 0

        now = datetime.now(CST).isoformat()
        rows = []
        for c in comments:
            try:
                cid = str(c.get('评论ID', ''))
                if not cid:
                    cid = hashlib.md5((c.get('评论内容', '') + str(c.get('评论时间', ''))).encode()).hexdigest()[:16]
                rows.append((cid, str(c.get('帖子ID', '')),
                             json.dumps(c, ensure_ascii=False, default=str), now))
            except (TypeError, ValueError) as e:
                LOG.warning(f'评论数据序列化失败: {e}')
                continue

        if not rows:
            return 0

        try:
            self.conn.executemany(
                'INSERT OR IGNORE INTO comments(cid,mid,data,collected_at) VALUES(?,?,?,?)', rows)
            self.conn.commit()
            return len(rows)
        except sqlite3.Error as e:
            LOG.error(f'批量保存评论失败: {e}')
            self.conn.rollback()
            return 0

    def upsert_user(self, uid: str, data: dict, local_score: int = 0) -> bool:
        try:
            now = datetime.now(CST).isoformat()
            self.conn.execute(
                "INSERT INTO users(uid,data,discovered_at,local_score) VALUES(?,?,?,?) "
                "ON CONFLICT(uid) DO UPDATE SET data=excluded.data, "
                "local_score=MAX(local_score,excluded.local_score)",
                (str(uid), json.dumps(data, ensure_ascii=False, default=str), now, local_score))
            self.conn.commit()
            return True
        except (sqlite3.Error, TypeError, ValueError) as e:
            LOG.error(f'保存用户失败 uid={uid}: {e}')
            self.conn.rollback()
            return False

    def get_user(self, uid: str) -> Optional[dict]:
        try:
            row = self.conn.execute("SELECT data FROM users WHERE uid=?", (str(uid),)).fetchone()
            if row:
                return safe_json_parse(row[0], default=None, repair=False)
            return None
        except sqlite3.Error as e:
            LOG.error(f'获取用户失败 uid={uid}: {e}')
            return None

    def get_pending_users(self, only_ai: bool = False, limit: int = 999999) -> list:
        try:
            q = "SELECT uid,data,local_score FROM users WHERE (posts_done=0 OR comments_done=0)"
            if only_ai:
                q += " AND (is_ai=1 OR local_score>=50)"
            q += " ORDER BY local_score DESC,discovered_at LIMIT ?"
            results = []
            for r in self.conn.execute(q, (limit,)).fetchall():
                data = safe_json_parse(r[1], default={}, repair=False)
                if data:
                    results.append((r[0], data, r[2]))
            return results
        except sqlite3.Error as e:
            LOG.error(f'获取待处理用户失败: {e}')
            return []

    def get_unverified_users(self, min_score: int = 40, limit: int = 100) -> list:
        """获取待验证的用户"""
        try:
            results = []
            for r in self.conn.execute(
                    "SELECT uid,data FROM users WHERE ai_verified=0 AND local_score>=? "
                    "ORDER BY local_score DESC LIMIT ?", (min_score, limit)).fetchall():
                data = safe_json_parse(r[1], default={}, repair=False)
                if data:
                    results.append((r[0], data))
            return results
        except sqlite3.Error as e:
            LOG.error(f'获取待验证用户失败: {e}')
            return []

    def mark_user_posts_done(self, uid: str) -> bool:
        try:
            self.conn.execute("UPDATE users SET posts_done=1,last_collected=? WHERE uid=?",
                              (datetime.now(CST).isoformat(), str(uid)))
            self.conn.commit()
            return True
        except sqlite3.Error as e:
            LOG.error(f'标记用户帖子完成失败 uid={uid}: {e}')
            self.conn.rollback()
            return False

    def mark_user_comments_done(self, uid: str) -> bool:
        try:
            self.conn.execute("UPDATE users SET comments_done=1 WHERE uid=?", (str(uid),))
            self.conn.commit()
            return True
        except sqlite3.Error as e:
            LOG.error(f'标记用户评论完成失败 uid={uid}: {e}')
            self.conn.rollback()
            return False

    def mark_user_ai(self, uid: str, result: VerificationResult, method: str = 'five_level') -> bool:
        """标记AI账号验证结果（扩展版）"""
        try:
            self.conn.execute(
                "UPDATE users SET ai_verified=1,is_ai=?,ai_confidence=?,"
                "ai_category=?,ai_tags=?,ai_reason=?,verification_method=?,"
                "l1_score=?,l2_score=?,l3_score=?,l4_score=?,l5_score=?,total_score=?,"
                "behavior_analysis=?,automation_signs=?,human_signs=?,model_votes=? WHERE uid=?",
                (
                    int(result.is_ai),
                    result.confidence,
                    result.category,
                    ','.join(result.tags),
                    result.reason,
                    method,
                    result.level_scores.get('L1_keyword', 0),
                    result.level_scores.get('L2_content', 0),
                    result.level_scores.get('L3_behavior', 0),
                    result.level_scores.get('L4_model', 0),
                    result.level_scores.get('L5_cross', 0),
                    result.level_scores.get('total', 0),
                    json.dumps(result.behavior_analysis, ensure_ascii=False),
                    ','.join(result.automation_signs),
                    ','.join(result.human_signs),
                    json.dumps(result.model_votes, ensure_ascii=False),
                    str(uid)
                )
            )
            self.conn.commit()
            return True
        except (sqlite3.Error, TypeError, ValueError) as e:
            LOG.error(f'标记AI验证结果失败 uid={uid}: {e}')
            self.conn.rollback()
            return False

    def save_verification_history(self, uid: str, model_name: str, result: dict) -> bool:
        try:
            now = datetime.now(CST).isoformat()
            self.conn.execute(
                "INSERT INTO verification_history(uid,model_name,result,confidence,timestamp) VALUES(?,?,?,?,?)",
                (str(uid), model_name, json.dumps(result, ensure_ascii=False),
                 result.get('confidence', 0), now))
            self.conn.commit()
            return True
        except (sqlite3.Error, TypeError, ValueError) as e:
            LOG.error(f'保存验证历史失败 uid={uid}: {e}')
            self.conn.rollback()
            return False

    def has_searched(self, keyword: str, page: int, time_range: str = 'all') -> bool:
        try:
            return self.conn.execute(
                'SELECT 1 FROM search_log WHERE keyword=? AND page=? AND time_range=?',
                (keyword, page, time_range)).fetchone() is not None
        except sqlite3.Error as e:
            LOG.error(f'查询搜索记录失败: {e}')
            return False

    def mark_searched(self, keyword: str, page: int, time_range: str = 'all') -> bool:
        try:
            self.conn.execute(
                'INSERT OR IGNORE INTO search_log(keyword,page,time_range,collected_at) VALUES(?,?,?,?)',
                (keyword, page, time_range, datetime.now(CST).isoformat()))
            self.conn.commit()
            return True
        except sqlite3.Error as e:
            LOG.error(f'标记搜索记录失败: {e}')
            self.conn.rollback()
            return False

    def get_user_posts(self, uid: str, limit: int = 50) -> list:
        try:
            rows = self.conn.execute(
                "SELECT data FROM posts WHERE uid=? ORDER BY created_at DESC LIMIT ?",
                (str(uid), limit)).fetchall()
            results = []
            for r in rows:
                data = safe_json_parse(r[0], default={}, repair=False)
                if data:
                    results.append(data)
            return results
        except sqlite3.Error as e:
            LOG.error(f'获取用户帖子失败 uid={uid}: {e}')
            return []

    def get_ai_accounts(self, min_confidence: float = 0.7, limit: int = 1000) -> list:
        """获取已验证的AI账号"""
        rows = self.conn.execute(
            "SELECT uid,data,ai_confidence,ai_category,ai_tags,ai_reason,total_score "
            "FROM users WHERE is_ai=1 AND ai_confidence>=? "
            "ORDER BY ai_confidence DESC LIMIT ?",
            (min_confidence, limit)
        ).fetchall()

        accounts = []
        for row in rows:
            user_data = json.loads(row[1])
            accounts.append({
                'uid': row[0],
                'user_data': user_data,
                'confidence': row[2],
                'category': row[3],
                'tags': row[4],
                'reason': row[5],
                'total_score': row[6]
            })
        return accounts

    def stats(self) -> dict:
        return {
            'posts': self.conn.execute('SELECT COUNT(*) FROM posts').fetchone()[0],
            'comments': self.conn.execute('SELECT COUNT(*) FROM comments').fetchone()[0],
            'users': self.conn.execute('SELECT COUNT(*) FROM users').fetchone()[0],
            'ai_candidates': self.conn.execute('SELECT COUNT(*) FROM users WHERE local_score>=50').fetchone()[0],
            'ai_verified': self.conn.execute('SELECT COUNT(*) FROM users WHERE is_ai=1').fetchone()[0],
            'verified_total': self.conn.execute('SELECT COUNT(*) FROM users WHERE ai_verified=1').fetchone()[0],
            'high_confidence_ai': self.conn.execute(
                'SELECT COUNT(*) FROM users WHERE is_ai=1 AND ai_confidence>=0.8'
            ).fetchone()[0],
        }

    def export_streaming(self, output_dir: str, prefix: str = '') -> list:
        ts = datetime.now().strftime('%Y%m%d_%H%M%S')
        saved = []
        for table, label in [('posts', '帖子'), ('comments', '评论'), ('users', '用户')]:
            count = self.conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
            if count == 0:
                continue
            path = os.path.join(output_dir, f'{prefix}{table}_{ts}.csv')
            cursor = self.conn.execute(f'SELECT data FROM {table}')
            try:
                with open(path, 'w', encoding='utf-8-sig', newline='') as f:
                    writer = None
                    while True:
                        rows = cursor.fetchmany(500)
                        if not rows:
                            break
                        records = [json.loads(r[0]) for r in rows]
                        df = pd.DataFrame(records)
                        if writer is None:
                            df.to_csv(f, index=False)
                            writer = True
                        else:
                            df.to_csv(f, index=False, header=False)
            finally:
                cursor.close()
            saved.append(f'{label}:{count}条 → {path}')
        return saved

    def export_ai_accounts(self, output_dir: str, min_confidence: float = 0.7) -> str:
        """专门导出已验证的AI账号（增强版）"""
        ts = datetime.now().strftime('%Y%m%d_%H%M%S')
        path = os.path.join(output_dir, f'ai_accounts_verified_{ts}.csv')

        rows = self.conn.execute("""
            SELECT u.uid, u.data, u.ai_confidence, u.ai_category, u.ai_tags, u.ai_reason,
                   u.verification_method, u.l1_score, u.l2_score, u.l3_score, u.l4_score, u.l5_score,
                   u.total_score, u.automation_signs, u.human_signs
            FROM users u
            WHERE u.is_ai=1 AND u.ai_confidence>=?
            ORDER BY u.ai_confidence DESC
        """, (min_confidence,)).fetchall()

        records = []
        for row in rows:
            uid = row[0]
            user_data = json.loads(row[1])
            records.append({
                'UID': uid,
                '昵称': user_data.get('昵称', ''),
                '简介': user_data.get('简介', ''),
                '认证': user_data.get('认证', ''),
                '粉丝数': user_data.get('粉丝数', 0),
                '关注数': user_data.get('关注数', 0),
                '主页': user_data.get('主页', ''),
                'AI置信度': row[2],
                'AI分类': row[3],
                'AI标签': row[4],
                '验证理由': row[5],
                '验证方式': row[6],
                'L1关键词分': row[7],
                'L2内容分': row[8],
                'L3行为分': row[9],
                'L4模型分': row[10],
                'L5交叉验证分': row[11],
                '总分': row[12],
                '自动化特征': row[13],
                '真人特征': row[14],
                '采集时间': user_data.get('采集时间', ''),
            })

        if records:
            df = pd.DataFrame(records)
            df.to_csv(path, index=False, encoding='utf-8-sig')
            LOG.info(f'已导出 {len(records)} 个AI账号到 {path}')

        return path

    def export_for_manual_review(self, output_dir: str, min_score: float = 40, max_score: float = 70) -> str:
        """导出需要人工审核的账号（中等置信度）"""
        ts = datetime.now().strftime('%Y%m%d_%H%M%S')
        path = os.path.join(output_dir, f'manual_review_{ts}.csv')

        rows = self.conn.execute("""
            SELECT u.uid, u.data, u.total_score, u.ai_category, u.ai_tags, u.ai_reason,
                   u.automation_signs, u.human_signs
            FROM users u
            WHERE u.ai_verified=1 AND u.total_score>=? AND u.total_score<=?
            ORDER BY u.total_score DESC
        """, (min_score, max_score)).fetchall()

        records = []
        for row in rows:
            uid = row[0]
            user_data = json.loads(row[1])
            records.append({
                'UID': uid,
                '昵称': user_data.get('昵称', ''),
                '简介': user_data.get('简介', ''),
                '主页': f'https://weibo.com/u/{uid}',
                '总分': row[2],
                'AI分类': row[3],
                '验证理由': row[5],
                '自动化特征': row[6],
                '真人特征': row[7],
                '人工判定': '',  # 留空供人工填写
                '备注': '',
            })

        if records:
            df = pd.DataFrame(records)
            df.to_csv(path, index=False, encoding='utf-8-sig')
            LOG.info(f'已导出 {len(records)} 个待审核账号到 {path}')

        return path

    def close(self):
        self.conn.commit()
        self.conn.close()


# ==================== 反爬系统（增强版）====================
class AntiDetect:
    USER_AGENTS = [
        {
            'ua': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36',
            'weight': 3.0, 'browser': 'chrome', 'os': 'windows'},
        {
            'ua': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36',
            'weight': 3.0, 'browser': 'chrome', 'os': 'windows'},
        {
            'ua': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
            'weight': 2.5, 'browser': 'chrome', 'os': 'windows'},
        {
            'ua': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36',
            'weight': 2.0, 'browser': 'chrome', 'os': 'windows'},
        {
            'ua': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36',
            'weight': 1.5, 'browser': 'chrome', 'os': 'windows'},
        {
            'ua': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36',
            'weight': 1.0, 'browser': 'chrome', 'os': 'windows'},
        {
            'ua': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/127.0.0.0 Safari/537.36',
            'weight': 1.0, 'browser': 'chrome', 'os': 'windows'},
        {
            'ua': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36',
            'weight': 0.8, 'browser': 'chrome', 'os': 'windows'},
        {
            'ua': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36',
            'weight': 0.8, 'browser': 'chrome', 'os': 'windows'},
        {
            'ua': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
            'weight': 0.5, 'browser': 'chrome', 'os': 'windows'},
        {
            'ua': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36',
            'weight': 2.5, 'browser': 'chrome', 'os': 'mac'},
        {
            'ua': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36',
            'weight': 2.5, 'browser': 'chrome', 'os': 'mac'},
        {
            'ua': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
            'weight': 2.0, 'browser': 'chrome', 'os': 'mac'},
        {
            'ua': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36',
            'weight': 1.5, 'browser': 'chrome', 'os': 'mac'},
        {'ua': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36',
         'weight': 1.5, 'browser': 'chrome', 'os': 'linux'},
        {'ua': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36',
         'weight': 1.5, 'browser': 'chrome', 'os': 'linux'},
        {'ua': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0', 'weight': 2.0,
         'browser': 'firefox', 'os': 'windows'},
        {'ua': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:132.0) Gecko/20100101 Firefox/132.0', 'weight': 2.0,
         'browser': 'firefox', 'os': 'windows'},
        {'ua': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:131.0) Gecko/20100101 Firefox/131.0', 'weight': 1.5,
         'browser': 'firefox', 'os': 'windows'},
        {'ua': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:130.0) Gecko/20100101 Firefox/130.0', 'weight': 1.5,
         'browser': 'firefox', 'os': 'windows'},
        {
            'ua': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Safari/605.1.15',
            'weight': 2.0, 'browser': 'safari', 'os': 'mac'},
        {
            'ua': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Safari/605.1.15',
            'weight': 2.0, 'browser': 'safari', 'os': 'mac'},
        {
            'ua': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.6 Safari/605.1.15',
            'weight': 1.5, 'browser': 'safari', 'os': 'mac'},
        {
            'ua': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Safari/605.1.15',
            'weight': 1.5, 'browser': 'safari', 'os': 'mac'},
        {
            'ua': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36 Edg/133.0.0.0',
            'weight': 2.0, 'browser': 'edge', 'os': 'windows'},
    ]

    ACCEPT_ENCODING_VARIANTS = [
        'gzip, deflate, br',
        'gzip, deflate, br, zstd',
        'gzip, deflate',
        'br, gzip, deflate',
        'gzip',
        'deflate, gzip',
    ]

    ACCEPT_LANGUAGE_VARIANTS = [
        'zh-CN,zh;q=0.9,en;q=0.8',
        'zh-CN,zh;q=0.9',
        'zh-CN,zh;q=0.9,en-US;q=0.8,en;q=0.7',
        'zh-CN,zh;q=0.9,zh-TW;q=0.8,en;q=0.7',
        'en-US,en;q=0.9,zh-CN;q=0.8,zh;q=0.7',
        'zh-CN,zh;q=0.8,zh-Hans;q=0.7,en;q=0.6',
        'zh-CN',
        'zh-CN,zh;q=0.9,en;q=0.8,ja;q=0.7',
    ]

    SEC_CH_UA_VARIANTS = {
        'chrome': [
            '"Chromium";v="133", "Google Chrome";v="133", "Not-A.Brand";v="24"',
            '"Chromium";v="132", "Google Chrome";v="132", "Not-A.Brand";v="24"',
            '"Chromium";v="131", "Google Chrome";v="131", "Not-A.Brand";v="24"',
            '"Chromium";v="130", "Google Chrome";v="130", "Not-A.Brand";v="24"',
        ],
        'edge': [
            '"Chromium";v="133", "Microsoft Edge";v="133", "Not-A.Brand";v="24"',
            '"Chromium";v="132", "Microsoft Edge";v="132", "Not-A.Brand";v="24"',
        ],
        'firefox': [],
        'safari': [],
    }

    SEC_CH_UA_MOBILE = ['?0', '?1']
    SEC_CH_UA_PLATFORM = {
        'windows': '"Windows"',
        'mac': '"macOS"',
        'linux': '"Linux"',
    }

    DNT_VARIANTS = ['1', '0', None]
    CONNECTION_VARIANTS = ['keep-alive', 'close', None]

    def __init__(self, cookies: list = None):
        self.request_count = 0
        self.consecutive_errors = 0
        self.error_history = []
        self.cookies = cookies or []
        self.current_cookie_idx = 0
        self.cookie_request_count = 0
        self.cookie_validation_interval = 100
        self.last_cookie_validation = datetime.now(CST)
        self.cookie_status = {}
        self._init_cookie_status()
        self._current_ua_info = None
        self._rate_limit_window = []
        self._last_request_time = 0
        self._exp_backoff_level = 0
        self._backoff_times = [30, 60, 120, 240]

    def _init_cookie_status(self):
        for i, cookie in enumerate(self.cookies):
            self.cookie_status[i] = {
                'valid': True,
                'last_used': None,
                'request_count': 0,
                'error_count': 0,
                'last_error': None,
            }

    def get_ua(self) -> str:
        total_weight = sum(ua['weight'] for ua in self.USER_AGENTS)
        r = random.uniform(0, total_weight)
        cumulative = 0
        for ua_info in self.USER_AGENTS:
            cumulative += ua_info['weight']
            if r <= cumulative:
                self._current_ua_info = ua_info
                return ua_info['ua']
        self._current_ua_info = self.USER_AGENTS[0]
        return self.USER_AGENTS[0]['ua']

    def get_random_headers(self) -> dict:
        headers = {}
        headers['Accept-Encoding'] = random.choice(self.ACCEPT_ENCODING_VARIANTS)
        headers['Accept-Language'] = random.choice(self.ACCEPT_LANGUAGE_VARIANTS)
        if self._current_ua_info:
            browser = self._current_ua_info.get('browser', 'chrome')
            os_type = self._current_ua_info.get('os', 'windows')
            if browser in self.SEC_CH_UA_VARIANTS and self.SEC_CH_UA_VARIANTS[browser]:
                headers['Sec-CH-UA'] = random.choice(self.SEC_CH_UA_VARIANTS[browser])
                headers['Sec-CH-UA-Mobile'] = random.choice(self.SEC_CH_UA_MOBILE)
                if os_type in self.SEC_CH_UA_PLATFORM:
                    headers['Sec-CH-UA-Platform'] = self.SEC_CH_UA_PLATFORM[os_type]
        dnt = random.choice(self.DNT_VARIANTS)
        if dnt:
            headers['DNT'] = dnt
        conn = random.choice(self.CONNECTION_VARIANTS)
        if conn:
            headers['Connection'] = conn
        return headers

    def get_current_cookie(self) -> str:
        if not self.cookies:
            return None
        return self.cookies[self.current_cookie_idx]

    def rotate_cookie(self) -> bool:
        if len(self.cookies) <= 1:
            return False
        old_idx = self.current_cookie_idx
        for i in range(len(self.cookies)):
            next_idx = (self.current_cookie_idx + i + 1) % len(self.cookies)
            if self.cookie_status.get(next_idx, {}).get('valid', True):
                self.current_cookie_idx = next_idx
                self.cookie_request_count = 0
                LOG.info(f'Cookie轮换: {old_idx} -> {next_idx}')
                return True
        LOG.warning('所有Cookie均已失效')
        return False

    def should_validate_cookie(self) -> bool:
        if not self.cookies:
            return False
        if self.cookie_request_count >= self.cookie_validation_interval:
            return True
        time_since_validation = (datetime.now(CST) - self.last_cookie_validation).total_seconds()
        if time_since_validation >= 3600:
            return True
        return False

    def mark_cookie_valid(self, cookie_idx: int = None):
        if cookie_idx is None:
            cookie_idx = self.current_cookie_idx
        if cookie_idx in self.cookie_status:
            self.cookie_status[cookie_idx]['valid'] = True
            self.cookie_status[cookie_idx]['last_used'] = datetime.now(CST)
            self.cookie_status[cookie_idx]['error_count'] = 0

    def mark_cookie_invalid(self, cookie_idx: int = None, error: str = ''):
        if cookie_idx is None:
            cookie_idx = self.current_cookie_idx
        if cookie_idx in self.cookie_status:
            self.cookie_status[cookie_idx]['valid'] = False
            self.cookie_status[cookie_idx]['last_error'] = error
            self.cookie_status[cookie_idx]['error_count'] += 1
            LOG.warning(f'Cookie {cookie_idx} 标记为无效: {error}')

    def get_cookie_status_report(self) -> dict:
        report = {
            'total_cookies': len(self.cookies),
            'valid_cookies': sum(1 for s in self.cookie_status.values() if s.get('valid', True)),
            'invalid_cookies': sum(1 for s in self.cookie_status.values() if not s.get('valid', True)),
            'current_cookie': self.current_cookie_idx,
            'details': self.cookie_status,
        }
        return report

    def _is_low_activity_period(self) -> bool:
        now = datetime.now(CST)
        hour = now.hour
        return 2 <= hour < 6

    def _check_rate_limit(self) -> bool:
        now = time.time()
        self._rate_limit_window = [t for t in self._rate_limit_window if now - t < 60]
        return len(self._rate_limit_window) >= 60

    def delay(self, base_min: float = 2, base_max: float = 5):
        if self._check_rate_limit():
            wait_time = random.uniform(30, 60)
            LOG.warning(f'速率限制触发，等待{wait_time:.0f}秒')
            time.sleep(wait_time)
            self._rate_limit_window = []
        jitter = random.uniform(-0.3, 0.3)
        actual_min = base_min * (1 + jitter)
        actual_max = base_max * (1 + jitter)
        if self._exp_backoff_level > 0:
            backoff = self._backoff_times[min(self._exp_backoff_level - 1, len(self._backoff_times) - 1)]
            actual_min += backoff * 0.5
            actual_max += backoff
        t = random.uniform(actual_min, actual_max)
        if self._is_low_activity_period():
            t *= 0.5
            LOG.debug(f'低活跃时段(凌晨2-6点)，减少等待时间')
        if self.request_count > 0 and self.request_count % 5 == 0:
            long_pause = random.uniform(3, 8)
            LOG.debug(f'每5次请求长暂停: +{long_pause:.1f}s')
            t += long_pause
        time.sleep(t)
        self._rate_limit_window.append(time.time())

    def on_success(self):
        self.request_count += 1
        self.consecutive_errors = 0
        self._exp_backoff_level = max(0, self._exp_backoff_level - 1)
        self.cookie_request_count += 1
        self.error_history = [e for e in self.error_history if (datetime.now(CST) - e['time']).total_seconds() < 300]

    def on_error(self, error_type: str = 'unknown', status_code: int = 0, message: str = ''):
        self.request_count += 1
        self.consecutive_errors += 1
        self.error_history.append({
            'time': datetime.now(CST),
            'type': error_type,
            'status_code': status_code,
            'message': message,
        })
        self.error_history = [e for e in self.error_history if (datetime.now(CST) - e['time']).total_seconds() < 300]

    def get_backoff_time(self, status_code: int = 0) -> float:
        if status_code == 429:
            backoff = self._backoff_times[min(self._exp_backoff_level, len(self._backoff_times) - 1)]
            self._exp_backoff_level = min(self._exp_backoff_level + 1, len(self._backoff_times))
            return backoff
        elif status_code == 403:
            return random.uniform(60, 120)
        return min(2 ** self.consecutive_errors, 30)

    def handle_429(self, retry_after: int = None) -> float:
        base_wait = self.get_backoff_time(429)
        if retry_after:
            wait_time = max(base_wait, retry_after)
        else:
            wait_time = base_wait
        LOG.warning(f'429限流 指数退避等级{self._exp_backoff_level} 等待{wait_time}s')
        return wait_time

    def handle_403(self) -> dict:
        LOG.error('403禁止访问 触发防护策略')
        return {
            'action': 'rotate_identity',
            'delay': random.uniform(60, 120),
            'should_rotate_cookie': True,
            'should_rotate_ua': True,
        }

    def handle_timeout(self) -> float:
        wait_time = min(2 ** self.consecutive_errors, 60)
        LOG.warning(f'网络超时 等待{wait_time}s后重试')
        return wait_time

    def get_error_summary(self) -> dict:
        summary = {
            'total_errors': len(self.error_history),
            'recent_5min': len(self.error_history),
            'by_type': {},
            'by_status': {},
        }
        for e in self.error_history:
            etype = e.get('type', 'unknown')
            summary['by_type'][etype] = summary['by_type'].get(etype, 0) + 1
            status = e.get('status_code', 0)
            if status:
                summary['by_status'][status] = summary['by_status'].get(status, 0) + 1
        return summary

    def should_pause(self) -> bool:
        return self.consecutive_errors >= 8

    def reset_backoff(self):
        self._exp_backoff_level = 0


# ==================== 微博采集核心（优化版）====================
class WeiboCollector:
    def __init__(self, cookie: str, config: dict, verifier: FiveLevelVerifier = None,
                 output_dir: str = 'weibo_ai_data', recency_days: int = 90,
                 min_engagement: int = 0, cookies: list = None):
        self.cookie = cookie
        self.cookies = cookies or ([cookie] if cookie else [])
        self.config = config
        self.verifier = verifier
        self.anti = AntiDetect(cookies=self.cookies)
        self.output_dir = output_dir
        self.recency_days = recency_days
        self.min_engagement = min_engagement
        os.makedirs(output_dir, exist_ok=True)
        self.db = ProgressDB(os.path.join(output_dir, 'progress.db'))
        self.session = requests.Session()
        self._update_session_headers()
        if config.get('proxy'):
            self.session.proxies = {'http': config['proxy'], 'https': config['proxy']}
        self._running = True
        self._start_time = datetime.now()
        self._cookie_validated = False
        self.network_status = NetworkStatus()
        self._error_log = []
        self._max_error_log_size = 1000

    def _update_session_headers(self):
        ua = self.anti.get_ua()
        random_headers = self.anti.get_random_headers()
        current_cookie = self.anti.get_current_cookie() or self.cookie
        self.session.headers.update({
            'Cookie': current_cookie,
            'User-Agent': ua,
            'Referer': 'https://weibo.com/',
            'Accept': 'application/json, text/plain, */*',
            'X-Requested-With': 'XMLHttpRequest',
            'MWeibo-Pwa': '1',
        })
        self.session.headers.update(random_headers)

    def _rotate_identity(self):
        self.anti.rotate_cookie()
        self._update_session_headers()
        LOG.info('身份轮换完成: UA和Cookie已更新')

    def validate_cookie(self) -> dict:
        result = {'valid': False, 'user_info': None, 'error': None}
        try:
            resp = self.session.get(
                'https://weibo.com/ajax/profile/info',
                params={'uid': '1'},
                timeout=10
            )
            data = safe_json_parse(resp.text, default={})
            if not data:
                result['error'] = '响应解析失败'
            elif data.get('errno') == 100000 or 'login' in str(data.get('msg', '')).lower():
                result['error'] = 'Cookie已过期，请重新登录获取'
                self.anti.mark_cookie_invalid(message='expired')
            elif data.get('ok') == 1 or data.get('data'):
                result['valid'] = True
                result['user_info'] = safe_get_nested(data, 'data', 'user', default={})
                self.anti.mark_cookie_valid()
                self._cookie_validated = True
            else:
                result['error'] = f"未知响应: {data.get('msg', 'no message')}"
        except requests.exceptions.Timeout:
            result['error'] = '验证超时'
        except requests.exceptions.ConnectionError:
            result['error'] = '网络连接错误'
        except requests.exceptions.SSLError:
            result['error'] = 'SSL证书错误'
        except Exception as e:
            result['error'] = str(e)
        return result

    def _check_and_validate_cookie(self):
        if self.anti.should_validate_cookie():
            LOG.info('定期Cookie有效性验证...')
            result = self.validate_cookie()
            if not result['valid']:
                LOG.warning(f'Cookie验证失败: {result["error"]}')
                if self.anti.rotate_cookie():
                    self._update_session_headers()
                    self.validate_cookie()
            self.anti.last_cookie_validation = datetime.now(CST)

    def _request(self, method: str, url: str, retry: int = 3, **kwargs) -> Optional[requests.Response]:
        last_exc = None
        for attempt in range(retry):
            if not self._running:
                return None
            if self.anti.should_pause():
                wait = random.uniform(60, 120)
                LOG.warning(f'连续错误过多 暂停{wait:.0f}s')
                time.sleep(wait)
                self.anti.consecutive_errors = 0
                self.anti.reset_backoff()
            kwargs.setdefault('timeout', 15)
            self._update_session_headers()
            self._check_and_validate_cookie()
            try:
                resp = self.session.request(method, url, **kwargs)
                resp.raise_for_status()
                if 'passport.weibo.com' in resp.url:
                    LOG.error('重定向到登录页 Cookie过期')
                    self.anti.mark_cookie_invalid(message='redirect_to_login')
                    if self.anti.rotate_cookie():
                        self._update_session_headers()
                        continue
                    raise ConnectionError('Cookie过期')
                self.anti.on_success()
                return resp
            except requests.exceptions.HTTPError as e:
                last_exc = e
                status = e.response.status_code if e.response is not None else 0
                if status == 429:
                    retry_after = None
                    if e.response is not None:
                        try:
                            retry_after = int(e.response.headers.get('Retry-After', 0))
                        except (ValueError, TypeError):
                            pass
                    wait_time = self.anti.handle_429(retry_after)
                    self.anti.on_error('rate_limit', status, f'429限流，等待{wait_time}s')
                    LOG.warning(f'429限流 等待{wait_time}s')
                    time.sleep(wait_time)
                    continue
                elif status == 403:
                    self.anti.on_error('forbidden', status, '403禁止访问')
                    strategy = self.anti.handle_403()
                    LOG.error(f'403禁止访问 执行防护策略: {strategy["action"]}')
                    if strategy.get('should_rotate_cookie'):
                        self._rotate_identity()
                    time.sleep(strategy['delay'])
                    continue
                elif status in (418, 451):
                    self.anti.on_error('blocked', status, f'HTTP {status}被拦截')
                    LOG.error(f'HTTP {status} 被拦截')
                    raise
                else:
                    self.anti.on_error('http_error', status, str(e))
                    wait_time = self.anti.get_backoff_time(status)
                    LOG.warning(f'HTTP {status} 错误 等待{wait_time}s后重试(尝试{attempt + 1}/{retry})')
                    time.sleep(wait_time)
            except requests.exceptions.Timeout as e:
                last_exc = e
                wait_time = self.anti.handle_timeout()
                self.anti.on_error('timeout', 0, '请求超时')
                LOG.warning(f'请求超时 等待{wait_time}s后重试(尝试{attempt + 1}/{retry})')
                time.sleep(wait_time)
            except requests.exceptions.ConnectionError as e:
                last_exc = e
                self.anti.on_error('connection', 0, '网络连接错误')
                wait_time = min(2 ** attempt, 30)
                LOG.warning(f'网络连接错误 等待{wait_time}s后重试(尝试{attempt + 1}/{retry})')
                time.sleep(wait_time)
            except Exception as e:
                last_exc = e
                self.anti.on_error('unknown', 0, str(e))
                LOG.error(f'未知错误: {e}')
                time.sleep(min(2 ** attempt, 30))
        error_summary = self.anti.get_error_summary()
        LOG.error(f'请求失败(重试{retry}次后): {last_exc} | 近5分钟错误: {error_summary["total_errors"]}次')
        raise last_exc

    def get_profile(self, uid: str) -> Optional[dict]:
        for endpoint in ['profile/info', 'profile/detail']:
            try:
                resp = self._request('GET', f'https://weibo.com/ajax/{endpoint}', params={'uid': uid})
                if not resp:
                    continue
                data = safe_json_parse(resp.text, default={})
                if not data:
                    LOG.debug(f'画像{endpoint}响应解析失败')
                    continue
                payload = data.get('data', {})
                user = payload.get('user', payload)
                if not user or not (user.get('screen_name') or user.get('id')):
                    continue

                birthday_raw = user.get('birthday', '')
                constellation = ''
                if birthday_raw:
                    constellation_match = re.search(
                        r'(白羊座|金牛座|双子座|巨蟹座|狮子座|处女座|天秤座|天蝎座|射手座|摩羯座|水瓶座|双鱼座)',
                        birthday_raw)
                    if constellation_match:
                        constellation = constellation_match.group(1)
                    if birthday_raw == constellation:
                        birthday_raw = ''

                education_list = user.get('education', []) or []
                education_info = []
                for edu in education_list:
                    if isinstance(edu, dict):
                        school = edu.get('school', '')
                        dept = edu.get('department', '')
                        year = edu.get('year', '')
                        edu_str = f"{school}"
                        if dept:
                            edu_str += f" {dept}"
                        if year:
                            edu_str += f" ({year})"
                        if edu_str.strip():
                            education_info.append(edu_str.strip())
                education_str = '|'.join(education_info) if education_info else ''

                career_list = user.get('career', []) or []
                career_info = []
                for car in career_list:
                    if isinstance(car, dict):
                        company = car.get('company', '')
                        position = car.get('position', '')
                        start = car.get('start', '')
                        end = car.get('end', '')
                        car_str = f"{company}"
                        if position:
                            car_str += f" {position}"
                        if start:
                            car_str += f" ({start}"
                            if end:
                                car_str += f"-{end}"
                            car_str += ")"
                        if car_str.strip():
                            career_info.append(car_str.strip())
                career_str = '|'.join(career_info) if career_info else ''

                tags_list = user.get('label_desc', []) or []
                if not tags_list:
                    tags_list = user.get('tags', []) or []
                tags_str = ','.join([t.get('name', t) if isinstance(t, dict) else str(t) for t in tags_list if t])

                created_at_raw = user.get('created_at', '')
                created_at_precise = parse_weibo_time(created_at_raw)

                profile = {
                    'uid': str(uid),
                    '昵称': user.get('screen_name', ''),
                    '粉丝数': int(user.get('followers_count', 0) or 0),
                    '关注数': int(user.get('friends_count', 0) or 0),
                    '帖子数': int(user.get('statuses_count', 0) or 0),
                    '认证': user.get('verified_reason', '') or '',
                    '认证类型': user.get('verified_type', -1),
                    '简介': clean_html(user.get('description', '')),
                    '所在地': user.get('location', ''),
                    '性别': user.get('gender', ''),
                    '注册时间': parse_weibo_time(created_at_raw),
                    '头像': user.get('avatar_large', '') or user.get('avatar_hd', ''),
                    '主页': f'https://weibo.com/u/{uid}',
                    '会员等级': user.get('svip', 0) or 0,
                    '采集时间': datetime.now(CST).isoformat(),
                    '生日': birthday_raw,
                    '星座': constellation,
                    '教育经历': education_str,
                    '职业信息': career_str,
                    '简介标签': tags_str,
                    '注册时间精确': created_at_precise,
                    '阳光信用': user.get('sun_credit', '') or user.get('credit', '') or '',
                    '微号': user.get('weihao', '') or '',
                    '认证详情': json.dumps(user.get('verified_detail', {}), ensure_ascii=False) if user.get(
                        'verified_detail') else '',
                    '是否VIP': 1 if user.get('vip') or user.get('svip') else 0,
                    'VIP等级': user.get('vip_level', 0) or 0,
                    '粉丝团数': int(user.get('fans_group_num', 0) or 0),
                    '关注分组数': int(user.get('follow_group_num', 0) or 0),
                }
                existing = self.db.get_user(str(uid))
                if existing:
                    for k, v in existing.items():
                        if k not in profile or not profile[k]:
                            profile[k] = v
                self.db.upsert_user(uid, profile)
                LOG.debug(f'画像:{profile["昵称"]} 粉丝:{profile["粉丝数"]} 帖子:{profile["帖子数"]}')
                return profile
            except Exception as e:
                LOG.debug(f'画像{endpoint}失败:{e}')
                continue
        return None

    def search_posts(self, keyword: str, max_pages: int = 10, count: int = 20,
                     time_range: str = 'all') -> int:
        LOG.info(f'[搜索] "{keyword}" {max_pages}页 范围:{time_range}')
        page_found = 0
        for page in range(1, max_pages + 1):
            if not self._running:
                break
            if self.db.has_searched(keyword, page, time_range):
                LOG.debug(f'跳过已搜:{keyword} p{page}')
                continue
            try:
                params = {
                    'q': keyword, 'count': count, 'page': page,
                    'typeall': '1', 'suball': '1', 'Refer': 'g', 'isnew': '1',
                }
                if time_range != 'all':
                    now = datetime.now(CST)
                    range_days = {'hour': 1, 'day': 1, 'week': 7, 'month': 30, 'year': 365}
                    days = range_days.get(time_range, 30)
                    start = (now - timedelta(days=days)).strftime('%Y-%m-%d-%H')
                    end = now.strftime('%Y-%m-%d-%H')
                    params['timescope'] = f'custom:{start}:{end}'
                    params['xsort'] = 'hot'

                resp = self._request('GET', 'https://weibo.com/ajax/statuses/search', params=params)
                if not resp:
                    break
                data = safe_json_parse(resp.text, default={'ok': 0})
                if data.get('ok') != 1:
                    LOG.warning(f'搜索异常:{data.get("msg", "")} | 响应:{resp.text[:200]}')
                    break
                statuses = safe_get_nested(data, 'data', 'list', default=[]) or data.get('statuses', [])
                if not statuses:
                    break

                posts = []
                for s in statuses:
                    post = self._parse_status(s, source=f'搜索:{keyword}')
                    if not post:
                        continue
                    posts.append(post)
                    uid = post.get('uid', '')
                    if uid and not self.db.get_user(uid):
                        user = s.get('user') or {}
                        udata = {
                            'uid': uid,
                            '昵称': user.get('screen_name', ''),
                            '粉丝数': int(user.get('followers_count', 0) or 0),
                            '关注数': int(user.get('friends_count', 0) or 0),
                            '认证': user.get('verified_reason', '') or '',
                            '简介': clean_html(user.get('description', '')),
                            '发现来源': f'搜索:{keyword}',
                        }
                        # 使用五层验证的L1进行预评分
                        verifier = FiveLevelVerifier(self.config)
                        l1_score, _ = verifier._level1_keyword_filter(udata)
                        udata['local_score'] = int(l1_score)
                        self.db.upsert_user(uid, udata, local_score=int(l1_score))
                        if l1_score >= 20:
                            LOG.debug(f'  候选:{udata["昵称"]}({l1_score:.0f}分)')

                saved_count = self.db.save_posts_bulk(posts)
                self.db.mark_searched(keyword, page, time_range)
                page_found += saved_count
                LOG.info(f'  p{page}:{len(statuses)}条(新增{saved_count},累计{page_found})')
                self.anti.delay(2, 5)
            except Exception as e:
                LOG.error(f'搜索异常 "{keyword}" p{page}:{e}')
                self.anti.on_error()
        return page_found

    def _parse_status(self, s: dict, source: str = '') -> Optional[dict]:
        user = s.get('user') or {}
        uid = str(user.get('id', '') or '')
        mid = s.get('id') or s.get('mid', '')
        if not mid:
            return None
        content = clean_html(s.get('text', '') or s.get('text_raw', ''))

        region_name = s.get('region_name', '') or ''
        if not region_name:
            geo = s.get('geo', {}) or {}
            region_name = geo.get('name', '') or ''

        visibility = 'public'
        if s.get('isPrivate') or s.get('is_private'):
            visibility = 'private'
        elif s.get('isFriendsOnly') or s.get('is_friends_only'):
            visibility = 'friends'
        elif s.get('isGroupOnly') or s.get('is_group_only'):
            visibility = 'group'

        source_raw = s.get('source', '')
        source_device = source_raw
        if source_raw:
            source_match = re.search(r'>([^<]+)<', source_raw)
            if source_match:
                source_device = source_match.group(1)

        is_pinned = 1 if (s.get('is_pinned') or s.get('isPin') or s.get('isTop') or s.get('is_top')) else 0

        favorites_count = int(s.get('like_count', 0) or s.get('favorites_count', 0) or 0)

        is_long_text = 1 if (
                    s.get('isLongText') or s.get('is_long_text') or s.get('longText') or s.get('long_text')) else 0

        edit_count = int(s.get('edit_count', 0) or 0)
        edit_history = ''
        if s.get('edit_at'):
            edit_history = f"最后编辑: {s.get('edit_at')}"

        repost_chain_depth = 0
        repost_chain_users = []
        current = s.get('retweeted_status')
        while current:
            repost_chain_depth += 1
            rt_user = current.get('user') or {}
            if rt_user.get('screen_name'):
                repost_chain_users.append(rt_user.get('screen_name'))
            current = current.get('retweeted_status')
        repost_chain_users_str = '|'.join(repost_chain_users) if repost_chain_users else ''

        post = {
            'mid': str(mid), 'uid': uid,
            '作者': user.get('screen_name', ''),
            '粉丝数': int(user.get('followers_count', 0) or 0),
            '认证': user.get('verified_reason', '') or '',
            '内容': content,
            '发布时间': parse_weibo_time(s.get('created_at', '')),
            '数据新鲜度': time_freshness(parse_weibo_time(s.get('created_at', ''))),
            '点赞': int(s.get('attitudes_count', 0) or 0),
            '转发': int(s.get('reposts_count', 0) or 0),
            '评论': int(s.get('comments_count', 0) or 0),
            '来源': source_raw,
            '是否原创': '否' if s.get('retweeted_status') else '是',
            '话题': ','.join(re.findall(r'#([^#]+)#', content)),
            '@提及': ','.join(re.findall(r'@([\w\u4e00-\u9fff_-]+)', content)),
            '发现来源': source,
            '采集时间': datetime.now(CST).isoformat(),
            '地理位置': region_name,
            '帖子可见性': visibility,
            '发布设备': source_device,
            '是否置顶': is_pinned,
            '收藏数': favorites_count,
            '是否长文': is_long_text,
            '编辑次数': edit_count,
            '编辑历史': edit_history,
            '转发链深度': repost_chain_depth,
            '转发链用户': repost_chain_users_str,
        }
        post['互动总量'] = post['点赞'] + post['转发'] + post['评论']

        pic_ids = s.get('pic_ids') or []
        pic_infos = s.get('pic_infos') or {}
        if pic_ids:
            urls = []
            for pid in pic_ids:
                info = pic_infos.get(pid, {}) or {}
                url = (info.get('mw2000') or {}).get('url', '') or \
                      (info.get('large') or {}).get('url', '') or \
                      (info.get('bmiddle') or {}).get('url', '')
                if url:
                    urls.append(url)
            if urls:
                post['图片数'] = len(urls)
                post['图片URLs'] = '|'.join(urls)

        page_info = s.get('page_info') or {}
        if page_info.get('type') == 'video':
            media = page_info.get('media_info') or {}
            post['视频时长'] = media.get('duration', 0)
            post['视频URL'] = media.get('stream_url_hd', '') or media.get('stream_url', '')

        rt = s.get('retweeted_status')
        if rt:
            rt_user = rt.get('user') or {}
            post['转发原文作者'] = rt_user.get('screen_name', '')
            post['转发原文UID'] = str(rt_user.get('id', ''))
            post['转发原文内容'] = clean_html(rt.get('text', ''))[:300]
            post['转发原文ID'] = str(rt.get('id', ''))
            post['转发原文时间'] = parse_weibo_time(rt.get('created_at', ''))

        return post

    def get_user_posts(self, uid: str, max_posts: int = 100, recent_days: int = None) -> int:
        if recent_days is None:
            recent_days = self.recency_days
        LOG.info(f'[帖子] 用户{uid} 目标{max_posts}条 近{recent_days}天')
        page = 1
        collected = 0
        cutoff = datetime.now(CST) - timedelta(days=recent_days) if recent_days else None
        too_old_count = 0

        while collected < max_posts and self._running:
            try:
                resp = self._request('GET', 'https://weibo.com/ajax/statuses/mymblog',
                                     params={'uid': uid, 'page': page, 'count': 20, 'feature': '0'})
                if not resp:
                    break
                data = safe_json_parse(resp.text, default={'ok': 0})
                if data.get('ok') != 1:
                    LOG.warning(f'用户{uid} 异常:{data.get("msg", "")} | 响应:{resp.text[:200]}')
                    break
                statuses = safe_get_nested(data, 'data', 'list', default=[])
                if not statuses:
                    break

                batch = []
                page_all_old = True
                for s in statuses:
                    post = self._parse_status(s, source='用户主页')
                    if not post:
                        continue
                    post_time_str = post.get('发布时间', '')
                    if cutoff and post_time_str:
                        try:
                            pt = datetime.fromisoformat(post_time_str)
                            if pt.tzinfo is None:
                                pt = pt.replace(tzinfo=CST)
                            if pt < cutoff:
                                too_old_count += 1
                                if too_old_count >= 20:
                                    LOG.info(f'  连续{too_old_count}条过期 停止')
                                    self.db.mark_user_posts_done(uid)
                                    self.db.save_posts_bulk(batch)
                                    return collected
                                continue
                        except (ValueError, TypeError):
                            pass
                    page_all_old = False
                    too_old_count = 0
                    if post.get('互动总量', 0) < self.min_engagement:
                        continue
                    if not self.db.has_post(post['mid']):
                        post['uid'] = uid
                        batch.append(post)

                if batch:
                    saved = self.db.save_posts_bulk(batch)
                    collected += saved
                LOG.debug(f'  p{page}:+{len(batch)}条(累计{collected})')
                if page_all_old:
                    LOG.info('  该页全过期 停止')
                    break
                if not data.get('data', {}).get('has_more', False):
                    break
                page += 1
                self.anti.delay(2, 5)
            except Exception as e:
                LOG.error(f'帖子异常 用户{uid} p{page}:{e}')
                self.anti.on_error()
                if self.anti.consecutive_errors >= 5:
                    break

        self.db.mark_user_posts_done(uid)
        LOG.info(f'[帖子完成] 用户{uid}→{collected}条')
        return collected

    def get_comments(self, mid: str, uid: str = None, max_pages: int = 30) -> int:
        LOG.info(f'[评论] 帖子{mid}')
        page = 1
        collected = 0
        while page <= max_pages and self._running:
            try:
                resp = self._request('GET', 'https://weibo.com/ajax/statuses/buildComments', params={
                    'is_reload': '1', 'id': mid, 'is_show_bulletin': '2',
                    'is_mix': '0', 'count': 20, 'uid': uid or '',
                    'fetch_level': '0', 'page': page, 'filter': '0',
                })
                if not resp:
                    break
                data = safe_json_parse(resp.text, default={'ok': 0})
                if data.get('ok') != 1:
                    break
                comments = data.get('data', [])
                if not comments:
                    break

                batch = []
                for c in comments:
                    comment = self._parse_comment(c, mid)
                    if comment:
                        batch.append(comment)
                    sub_count = c.get('total_number', 0)
                    if 0 < sub_count <= 200:
                        subs = self._get_sub_comments(mid, c.get('id', ''), min(sub_count, 100))
                        batch.extend(subs)

                self.db.save_comments_bulk(batch)
                collected += len(batch)
                LOG.debug(f'  p{page}:+{len(batch)}条(累计{collected})')
                if not data.get('max_id', 0):
                    break
                page += 1
                self.anti.delay(1, 3)
            except Exception as e:
                LOG.error(f'评论异常 帖子{mid} p{page}:{e}')
                self.anti.on_error()
                break
        LOG.info(f'[评论完成] 帖子{mid}→{collected}条')
        return collected

    def _parse_comment(self, c: dict, mid: str) -> Optional[dict]:
        user = c.get('user') or {}
        content = clean_html(c.get('text', ''))
        if not content:
            return None

        is_hot = 1 if (c.get('is_hot') or c.get('isHot') or c.get('hot_icon')) else 0

        like_users_list = c.get('like_users', []) or []
        like_users_info = []
        for lu in like_users_list[:10]:
            if isinstance(lu, dict):
                like_users_info.append(lu.get('screen_name', ''))
            elif isinstance(lu, str):
                like_users_info.append(lu)
        like_users_str = '|'.join(like_users_info) if like_users_info else ''

        floor_num = c.get('floor_number', 0) or c.get('floor', 0) or 0

        source = c.get('source', '') or ''

        return {
            '评论ID': str(c.get('id', '')),
            '帖子ID': str(mid),
            '用户昵称': user.get('screen_name', ''),
            '用户UID': str(user.get('id', '')),
            '用户认证': user.get('verified_reason', '') or '',
            '评论内容': content,
            '评论时间': parse_weibo_time(c.get('created_at', '')),
            '点赞数': int(c.get('like_counts', 0) or 0),
            '回复数': int(c.get('total_number', 0) or 0),
            '采集时间': datetime.now(CST).isoformat(),
            '是否热门评论': is_hot,
            '点赞用户': like_users_str,
            '评论楼层': int(floor_num),
            '评论来源': source,
            '用户粉丝数': int(user.get('followers_count', 0) or 0),
            '用户关注数': int(user.get('friends_count', 0) or 0),
        }

    def _get_sub_comments(self, mid: str, comment_id: str, max_count: int = 100) -> list:
        subs = []
        page = 1
        max_pages = min((max_count // 20) + 1, 8)
        while page <= max_pages:
            try:
                resp = self._request('GET', 'https://weibo.com/ajax/statuses/buildComments', params={
                    'is_reload': '1', 'id': mid, 'is_show_bulletin': '2',
                    'is_mix': '1', 'count': 20, 'fetch_level': '1',
                    'page': page, 'filter': '0', 'comment_id': comment_id,
                })
                if not resp:
                    break
                data = safe_json_parse(resp.text, default={'ok': 0})
                if data.get('ok') != 1:
                    break
                items = data.get('data', [])
                if not items:
                    break
                for sc in items:
                    u = sc.get('user') or {}
                    ru = sc.get('reply_user') or {}
                    content = clean_html(sc.get('text', ''))
                    if not content:
                        continue

                    reply_chain = []
                    current_reply = sc.get('reply_comment')
                    while current_reply and len(reply_chain) < 5:
                        ru_chain = current_reply.get('user', {})
                        if ru_chain.get('screen_name'):
                            reply_chain.append(ru_chain.get('screen_name'))
                        current_reply = current_reply.get('reply_comment')
                    reply_chain_str = '|'.join(reply_chain) if reply_chain else ''

                    like_users_list = sc.get('like_users', []) or []
                    like_users_info = []
                    for lu in like_users_list[:5]:
                        if isinstance(lu, dict):
                            like_users_info.append(lu.get('screen_name', ''))
                    like_users_str = '|'.join(like_users_info) if like_users_info else ''

                    subs.append({
                        '评论ID': str(sc.get('id', '')),
                        '帖子ID': str(mid),
                        '父评论ID': str(comment_id),
                        '层级': '子评论',
                        '用户昵称': u.get('screen_name', ''),
                        '用户UID': str(u.get('id', '')),
                        '回复对象': ru.get('screen_name', ''),
                        '评论内容': content,
                        '评论时间': parse_weibo_time(sc.get('created_at', '')),
                        '点赞数': int(sc.get('like_counts', 0) or 0),
                        '采集时间': datetime.now(CST).isoformat(),
                        '回复链': reply_chain_str,
                        '点赞用户': like_users_str,
                        '用户粉丝数': int(u.get('followers_count', 0) or 0),
                    })
                if len(items) < 20:
                    break
                page += 1
                self.anti.delay(0.5, 2)
            except Exception as e:
                LOG.debug(f'子评论异常:{e}')
                break
        return subs

    def discover_accounts(self, keywords: list = None, max_search_pages: int = 10,
                          time_range: str = 'month', use_follow_chain: bool = True):
        """多渠道发现AI账号（优化版）"""
        all_keywords = list(keywords or [])

        # 扩展关键词库
        defaults = [
            '数字人', 'AI绘画', 'AI写作', 'ChatGPT', 'AI助手', '智能体',
            'AIGC', '大模型', 'AI对话', '虚拟主播', 'AI创作', 'AI音乐',
            'AI视频', 'Midjourney', 'Stable Diffusion', 'Copilot',
            '通义千问', '文心一言', 'Kimi', '豆包', 'AI客服', 'AI编程',
            'AI生成', 'AI换脸', 'AI教育', 'Sora', 'GPT-4o', 'Claude',
            'AI法律', 'AI医疗', 'AI金融', 'AI营销', '提示词工程',
            'Prompt Engineering', 'RAG', 'Agent智能体', 'AI工作流',
            'AI自媒体', 'AI变现', 'AI培训', 'AI教程',
            'Claude', 'Grok', 'AI角色', 'AI扮演', 'AI对话',
            '小克', 'AI小助手', '虚拟人设',
            'AI数字员工', 'AI虚拟代言人', 'AI虚拟偶像', 'AI虚拟博主',
            'AI内容创作', 'AI图文创作', 'AI文案生成', 'AI脚本生成',
            'MCP', '模型上下文协议', 'Function Calling', 'AutoGPT',
        ]
        all_keywords.extend(defaults)

        # 去重
        seen = set()
        unique = []
        for kw in all_keywords:
            kw = kw.strip()
            if kw and kw.lower() not in seen:
                seen.add(kw.lower())
                unique.append(kw)

        LOG.info(f'[发现] {len(unique)}个关键词 范围:{time_range}')

        for i, kw in enumerate(unique):
            if not self._running:
                break
            LOG.info(f'[{i + 1}/{len(unique)}] "{kw}"')
            self.search_posts(kw, max_pages=max_search_pages, time_range=time_range)
            self.anti.delay(3, 8)

        stats = self.db.stats()
        LOG.info(f'[搜索完成] 用户:{stats["users"]} 候选:{stats["ai_candidates"]} 帖子:{stats["posts"]}')

        # 关注链扩展
        if use_follow_chain:
            LOG.info('[发现] 关注链扩展...')
            high_score = self.db.conn.execute(
                "SELECT uid FROM users WHERE local_score>=30 ORDER BY local_score DESC LIMIT 20"
            ).fetchall()
            for (uid,) in high_score:
                if not self._running:
                    break
                self._discover_from_following(uid, max_pages=2)
                self.anti.delay(3, 8)

        return self.db.stats()

    def _discover_from_following(self, uid: str, max_pages: int = 5):
        LOG.info(f'[关注链] 用户{uid}')
        page = 1
        found = 0
        while page <= max_pages and self._running:
            try:
                resp = self._request('GET', 'https://weibo.com/ajax/friendships/friends', params={
                    'uid': uid, 'page': page, 'count': 20, 'type': 'following',
                })
                if not resp:
                    break
                data = safe_json_parse(resp.text, default={'ok': 0})
                if data.get('ok') != 1:
                    break
                users = data.get('users', [])
                if not users:
                    break
                for u in users:
                    udata = {
                        'uid': str(u.get('id', '')),
                        '昵称': u.get('screen_name', ''),
                        '粉丝数': int(u.get('followers_count', 0) or 0),
                        '关注数': int(u.get('friends_count', 0) or 0),
                        '认证': u.get('verified_reason', '') or '',
                        '简介': clean_html(u.get('description', '')),
                        '发现来源': f'关注链:{uid}',
                    }
                    # 使用五层验证的L1进行预评分
                    verifier = FiveLevelVerifier(self.config)
                    score, _ = verifier._level1_keyword_filter(udata)
                    if score >= 20:
                        udata['local_score'] = int(score)
                        self.db.upsert_user(udata['uid'], udata, local_score=int(score))
                        found += 1
                LOG.debug(f'  p{page}:累计{found}个候选')
                page += 1
                self.anti.delay(2, 4)
            except Exception as e:
                LOG.error(f'关注链异常:{e}')
                break
        LOG.info(f'[关注链完成] 从{uid}发现{found}个候选')
        return found

    def verify_candidates(self, batch_size: int = 50):
        """验证候选账号（五层验证体系）"""
        if not self.verifier:
            LOG.warning('无验证器，跳过AI验证')
            return

        # 获取待验证用户
        pending = self.db.get_unverified_users(min_score=40, limit=batch_size)
        if not pending:
            LOG.info('[验证] 无待验证')
            return

        LOG.info(f'[验证] {len(pending)}个候选，准备获取帖子数据...')

        # 先采集每个候选的帖子
        for uid, info in pending:
            if not self._running:
                break
            posts = self.db.get_user_posts(uid, limit=20)
            if len(posts) < 10:
                self.get_user_posts(uid, max_posts=30, recent_days=60)
            self.anti.delay(2, 4)

        # 重新获取待验证用户（现在应该有更多帖子）
        pending = self.db.get_unverified_users(min_score=40, limit=batch_size)
        LOG.info(f'[五层验证] {len(pending)}个候选')

        verified_count = 0
        for uid, info in pending:
            if not self._running:
                break

            posts = self.db.get_user_posts(uid, limit=50)
            if not posts:
                # 无帖子，标记为非AI
                empty_result = VerificationResult(
                    is_ai=False, confidence=0, category='unknown',
                    reason='无帖子数据', tags=[], level_scores={},
                    model_votes={}, behavior_analysis={},
                    automation_signs=[], human_signs=[]
                )
                self.db.mark_user_ai(uid, empty_result)
                continue

            # 执行五层验证
            profile = self.db.get_user(uid) or info
            result = self.verifier.verify(profile, posts)

            # 保存验证结果
            self.db.mark_user_ai(uid, result)

            # 保存验证历史
            for model_name, model_result in result.model_votes.items():
                self.db.save_verification_history(uid, model_name, model_result)

            if result.is_ai:
                verified_count += 1
                LOG.info(
                    f'  ✅ {info.get("昵称", "")} — {result.category}(置信度:{result.confidence:.0%}) — 总分:{result.level_scores.get("total", 0):.0f}')
            else:
                LOG.debug(f'  ❌ {info.get("昵称", "")} 非AI — 总分:{result.level_scores.get("total", 0):.0f}')

            self.anti.delay(2, 5)

        LOG.info(f'[验证完成] {verified_count}/{len(pending)}个AI账号')

    def deep_collect(self, uid: str, max_posts: int = 100, comment_top_n: int = 10):
        """深度采集单个账号"""
        LOG.info(f'[深度采集] 用户{uid}')
        profile = self.get_profile(uid)
        if profile:
            LOG.info(f'  {profile.get("昵称", "")} | 粉丝:{profile.get("粉丝数", 0)} | 帖子:{profile.get("帖子数", 0)}')
        self.anti.delay(1, 2)

        self.get_user_posts(uid, max_posts=max_posts)

        rows = self.db.conn.execute(
            "SELECT data FROM posts WHERE uid=? "
            "AND CAST(json_extract(data,'$.评论') AS INTEGER)>0 "
            "ORDER BY CAST(json_extract(data,'$.评论') AS INTEGER) DESC LIMIT ?",
            (str(uid), comment_top_n)).fetchall()

        if rows:
            LOG.info(f'[评论] {len(rows)}条热门帖子')
            for i, row in enumerate(rows):
                post = json.loads(row[0])
                mid = post.get('mid')
                cc = post.get('评论', 0)
                if cc > 0:
                    LOG.info(f'  [{i + 1}/{len(rows)}] 帖子{mid}({cc}评论)')
                    self.get_comments(mid, uid)
                    self.anti.delay(2, 5)

        self.db.mark_user_comments_done(uid)
        LOG.info(f'[深度完成] 用户{uid}')

    def continue_collect(self, only_ai: bool = True, max_posts: int = 100, comment_top_n: int = 10):
        """断点续采"""
        pending = self.db.get_pending_users(only_ai=only_ai)
        if not pending:
            LOG.info('[续采] 无待采集')
            return
        LOG.info(f'[续采] {len(pending)}个(仅AI={only_ai})')
        for uid, info, score in pending:
            if not self._running:
                break
            LOG.info(f'  {info.get("昵称", uid)}(分数:{score})')
            try:
                self.deep_collect(uid, max_posts=max_posts, comment_top_n=comment_top_n)
            except Exception as e:
                LOG.error(f'  失败:{e}')
            self.anti.delay(5, 15)

    def export(self, prefix: str = '', min_confidence: float = 0.7):
        """导出数据（增强版）"""
        saved = self.db.export_streaming(self.output_dir, prefix=prefix)
        for s in saved:
            LOG.info(f'  📄 {s}')

        # 专门导出AI账号
        ai_path = self.db.export_ai_accounts(self.output_dir, min_confidence=min_confidence)
        if os.path.exists(ai_path):
            LOG.info(f'  📊 AI账号已导出 → {ai_path}')

        # 导出待人工审核的账号
        review_path = self.db.export_for_manual_review(self.output_dir)
        if os.path.exists(review_path):
            LOG.info(f'  🔍 待审核账号已导出 → {review_path}')

        return saved

    def status(self):
        elapsed = (datetime.now() - self._start_time).total_seconds()
        s = self.db.stats()
        LOG.info(f'--- 状态({elapsed / 60:.1f}分钟) ---')
        LOG.info(f'  帖子:{s["posts"]} | 评论:{s["comments"]} | 用户:{s["users"]}')
        LOG.info(f'  AI候选:{s["ai_candidates"]} | 已验证AI:{s["ai_verified"]} | 高置信度AI:{s["high_confidence_ai"]}')
        LOG.info(
            f'  请求:{self.anti.request_count} | 连续错误:{self.anti.consecutive_errors} | 退避等级:{self.anti._exp_backoff_level}')
        cookie_report = self.anti.get_cookie_status_report()
        if cookie_report['total_cookies'] > 0:
            LOG.info(
                f'  Cookie: {cookie_report["valid_cookies"]}/{cookie_report["total_cookies"]}有效 | 当前:{cookie_report["current_cookie"]}')
        error_summary = self.anti.get_error_summary()
        if error_summary['total_errors'] > 0:
            LOG.info(f'  近5分钟错误:{error_summary["total_errors"]}次 | 类型:{error_summary["by_type"]}')
        if self.verifier:
            LOG.info(f'  可用模型:{self.verifier.available_models}个')
        network_status = self.network_status.get_status()
        LOG.info(
            f'  网络状态: 成功率{network_status["success_rate"]} | 平均响应:{network_status["avg_response_time"]} | 健康:{self.network_status.is_healthy()}')
        if network_status['timeout_count'] > 0 or network_status['connection_errors'] > 0:
            LOG.info(
                f'  网络问题: 超时{network_status["timeout_count"]}次 | 连接错误{network_status["connection_errors"]}次')

    def stop(self):
        self._running = False

    def cleanup(self):
        self.db.close()


class ConfigValidationError(Exception):
    """配置验证错误"""
    pass


class NetworkStatus:
    """网络状态监控"""

    def __init__(self):
        self.total_requests = 0
        self.success_requests = 0
        self.failed_requests = 0
        self.timeout_count = 0
        self.connection_errors = 0
        self.http_errors = {}
        self.last_success_time = None
        self.last_error_time = None
        self.last_error_type = None
        self.avg_response_time = 0
        self._response_times = []

    def record_success(self, response_time: float = 0):
        self.total_requests += 1
        self.success_requests += 1
        self.last_success_time = datetime.now(CST)
        if response_time > 0:
            self._response_times.append(response_time)
            if len(self._response_times) > 100:
                self._response_times.pop(0)
            self.avg_response_time = sum(self._response_times) / len(self._response_times)

    def record_failure(self, error_type: str, status_code: int = 0):
        self.total_requests += 1
        self.failed_requests += 1
        self.last_error_time = datetime.now(CST)
        self.last_error_type = error_type
        if error_type == 'timeout':
            self.timeout_count += 1
        elif error_type == 'connection':
            self.connection_errors += 1
        elif error_type == 'http_error' and status_code > 0:
            self.http_errors[status_code] = self.http_errors.get(status_code, 0) + 1

    def get_status(self) -> dict:
        success_rate = self.success_requests / self.total_requests if self.total_requests > 0 else 0
        return {
            'total_requests': self.total_requests,
            'success_rate': f'{success_rate:.1%}',
            'failed_requests': self.failed_requests,
            'timeout_count': self.timeout_count,
            'connection_errors': self.connection_errors,
            'http_errors': self.http_errors,
            'last_success': self.last_success_time.isoformat() if self.last_success_time else None,
            'last_error': self.last_error_time.isoformat() if self.last_error_time else None,
            'last_error_type': self.last_error_type,
            'avg_response_time': f'{self.avg_response_time:.2f}s',
        }

    def is_healthy(self) -> bool:
        if self.total_requests < 10:
            return True
        success_rate = self.success_requests / self.total_requests
        return success_rate >= 0.5


def validate_config(config: dict) -> Tuple[dict, List[str]]:
    """
    验证配置文件
    返回: (验证后的配置, 错误消息列表)
    """
    errors = []
    warnings = []
    validated = {}

    config_fields = {
        'cookie': {'type': str, 'required': True, 'default': '',
                   'validator': lambda x: x and x != 'YOUR_WEIBO_COOKIE',
                   'error_msg': 'Cookie未配置或使用默认值，请填入有效的微博Cookie'},
        'cookies': {'type': list, 'required': False, 'default': []},
        'output_dir': {'type': str, 'required': False, 'default': 'weibo_ai_data'},
        'recency_days': {'type': int, 'required': False, 'default': 90,
                         'validator': lambda x: x > 0,
                         'error_msg': 'recency_days必须大于0'},
        'min_posts_for_analysis': {'type': int, 'required': False, 'default': 10},
        'max_posts_per_user': {'type': int, 'required': False, 'default': 100},
        'max_comments_per_post': {'type': int, 'required': False, 'default': 50},
        'max_workers': {'type': int, 'required': False, 'default': 3,
                        'validator': lambda x: 1 <= x <= 10,
                        'error_msg': 'max_workers必须在1-10之间'},
        'request_timeout': {'type': int, 'required': False, 'default': 60,
                            'validator': lambda x: x >= 10,
                            'error_msg': 'request_timeout必须大于等于10秒'},
        'retry_times': {'type': int, 'required': False, 'default': 3},
        'proxy': {'type': (str, type(None)), 'required': False, 'default': None},
        'verification_levels': {'type': int, 'required': False, 'default': 5},
        'confidence_threshold': {'type': (int, float), 'required': False, 'default': 0.75,
                                 'validator': lambda x: 0 <= x <= 1,
                                 'error_msg': 'confidence_threshold必须在0-1之间'},
        'cross_validation_threshold': {'type': int, 'required': False, 'default': 2},
        'l4_threshold': {'type': (int, float), 'required': False, 'default': 0.7},
        'cookie_validation_interval': {'type': int, 'required': False, 'default': 100},
        'rate_limit_per_minute': {'type': int, 'required': False, 'default': 60},
        'mimo_api_key': {'type': str, 'required': False, 'default': 'YOUR_MIMO_API_KEY'},
        'mimo_api_base': {'type': str, 'required': False, 'default': 'https://api.xiaomimimo.com/v1'},
        'mimo_model': {'type': str, 'required': False, 'default': 'mimo-v2-pro'},
        'deepseek_api_key': {'type': str, 'required': False, 'default': 'YOUR_DEEPSEEK_API_KEY'},
        'deepseek_api_base': {'type': str, 'required': False, 'default': 'https://api.deepseek.com/v1'},
        'deepseek_model': {'type': str, 'required': False, 'default': 'deepseek-chat'},
        'qwen_api_key': {'type': str, 'required': False, 'default': 'YOUR_QWEN_API_KEY'},
        'qwen_api_base': {'type': str, 'required': False,
                          'default': 'https://dashscope.aliyuncs.com/compatible-mode/v1'},
        'qwen_model': {'type': str, 'required': False, 'default': 'qwen-plus'},
    }

    for field, spec in config_fields.items():
        field_type = spec['type']
        required = spec.get('required', False)
        default = spec.get('default')
        validator = spec.get('validator')
        error_msg = spec.get('error_msg', f'{field}验证失败')

        if field not in config or config[field] is None:
            if required:
                errors.append(f"缺少必要字段: {field}")
                validated[field] = default
            else:
                validated[field] = default
                if default is not None and default != '' and 'YOUR_' not in str(default):
                    warnings.append(f"字段 '{field}' 未配置，使用默认值: {default}")
        else:
            value = config[field]
            if not isinstance(value, field_type):
                try:
                    if field_type == int and isinstance(value, (float, str)):
                        value = int(value)
                    elif field_type == float and isinstance(value, (int, str)):
                        value = float(value)
                    elif field_type == str and isinstance(value, (int, float)):
                        value = str(value)
                    elif field_type == list and isinstance(value, str):
                        value = [v.strip() for v in value.split(',') if v.strip()]
                    else:
                        errors.append(f"字段 '{field}' 类型错误: 期望{field_type}, 实际{type(value).__name__}")
                        validated[field] = default
                        continue
                except (ValueError, TypeError) as e:
                    errors.append(f"字段 '{field}' 类型转换失败: {e}")
                    validated[field] = default
                    continue

            if validator and not validator(value):
                errors.append(f"{error_msg} (当前值: {value})")
                validated[field] = default
            else:
                validated[field] = value

    if validated.get('output_dir'):
        try:
            os.makedirs(validated['output_dir'], exist_ok=True)
        except (OSError, PermissionError) as e:
            errors.append(f"无法创建输出目录 '{validated['output_dir']}': {e}")

    all_messages = errors + [f"[警告] {w}" for w in warnings]
    return validated, all_messages


def load_config(config_path: str = None) -> dict:
    """
    加载并验证配置文件
    增强版：添加配置校验、字段验证、默认值处理
    """
    if config_path is None:
        config_path = os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), 'config.json')

    raw_config = {}

    if os.path.exists(config_path):
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                content = f.read()
            if not content.strip():
                print(f"[警告] 配置文件为空: {config_path}")
                raw_config = {}
            else:
                try:
                    raw_config = json.loads(content)
                except json.JSONDecodeError as e:
                    print(f"[错误] 配置文件JSON解析失败: {e}")
                    print(f"[错误] 请检查配置文件格式，确保是有效的JSON")
                    raw_config = {}
        except UnicodeDecodeError as e:
            print(f"[错误] 配置文件编码错误: {e}")
            print(f"[错误] 请确保配置文件使用UTF-8编码")
            try:
                with open(config_path, 'r', encoding='gbk') as f:
                    raw_config = json.load(f)
                    print(f"[警告] 已使用GBK编码读取配置文件")
            except Exception:
                raw_config = {}
        except PermissionError as e:
            print(f"[错误] 无法读取配置文件(权限不足): {e}")
            raw_config = {}
        except Exception as e:
            print(f"[错误] 读取配置文件失败: {e}")
            raw_config = {}
    else:
        print(f"[警告] 配置文件不存在: {config_path}")
        print(f"[提示] 请运行 'python {sys.argv[0]} --mode setup' 创建配置模板")

    if not isinstance(raw_config, dict):
        print(f"[错误] 配置文件格式错误，应为JSON对象")
        raw_config = {}

    validated_config, messages = validate_config(raw_config)

    for msg in messages:
        if msg.startswith('[错误]') or msg.startswith('缺少') or msg.startswith('字段'):
            print(f"[配置错误] {msg}")
        else:
            print(f"[配置警告] {msg}")

    return validated_config


def create_config_template():
    """创建配置模板"""
    template_path = os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), 'config_template.json')
    with open(template_path, 'w', encoding='utf-8') as f:
        json.dump(CONFIG_TEMPLATE, f, ensure_ascii=False, indent=2)
    print(f'配置模板已创建: {template_path}')
    print('请复制为 config.json 并填入实际值')


# ==================== CLI ====================
def main():
    global LOG

    parser = argparse.ArgumentParser(description='微博AI账号采集器 v7.1 — 反爬防护增强版')
    parser.add_argument('--mode', required=True,
                        choices=['discover', 'verify', 'search', 'full', 'continue', 'export', 'status', 'setup'])
    parser.add_argument('--config', help='配置文件路径')
    parser.add_argument('--cookie', help='微博Cookie(优先使用配置文件)')
    parser.add_argument('--keyword', help='搜索关键词(逗号分隔)')
    parser.add_argument('--uid', help='用户UID')
    parser.add_argument('--pages', type=int, default=10)
    parser.add_argument('--max-posts', type=int, default=100)
    parser.add_argument('--comments-top', type=int, default=10)
    parser.add_argument('--time-range', default='month',
                        choices=['hour', 'day', 'week', 'month', 'year', 'all'])
    parser.add_argument('--recency', type=int, default=90)
    parser.add_argument('--output', default='weibo_ai_data')
    parser.add_argument('--no-verify', action='store_true', help='跳过AI验证')
    parser.add_argument('--min-confidence', type=float, default=0.7, help='最小置信度阈值')
    parser.add_argument('--batch-size', type=int, default=50, help='验证批次大小')

    args = parser.parse_args()

    # 创建配置模板
    if args.mode == 'setup':
        create_config_template()
        return

    LOG = setup_logger(args.output)

    # 加载配置
    config = load_config(args.config)

    # 设置默认值
    config.setdefault('cookie', args.cookie)
    config.setdefault('output_dir', args.output)
    config.setdefault('recency_days', args.recency)

    # 状态/导出模式
    if args.mode in ('status', 'export'):
        db_path = os.path.join(args.output, 'progress.db')
        if not os.path.exists(db_path):
            print('无数据')
            return
        db = ProgressDB(db_path)
        if args.mode == 'status':
            s = db.stats()
            print(f'帖子:{s["posts"]} | 评论:{s["comments"]} | 用户:{s["users"]}')
            print(f'AI候选:{s["ai_candidates"]} | 已验证AI:{s["ai_verified"]} | 高置信度AI:{s["high_confidence_ai"]}')
        else:
            for line in db.export_streaming(args.output):
                print(f'  {line}')
            ai_path = db.export_ai_accounts(args.output, min_confidence=args.min_confidence)
            if os.path.exists(ai_path):
                print(f'  AI账号: {ai_path}')
            review_path = db.export_for_manual_review(args.output)
            if os.path.exists(review_path):
                print(f'  待审核: {review_path}')
        db.close()
        return

    cookie = args.cookie or config.get('cookie', '')

    if not cookie or cookie == 'YOUR_WEIBO_COOKIE':
        print('[错误] 需要微博Cookie')
        print('请在config.json中配置cookie，或使用 --cookie 参数')
        print('获取方法: 登录weibo.com → F12 → Network → 复制Cookie头')
        sys.exit(1)

    # 验证Cookie
    LOG.info('验证Cookie...')
    tmp = requests.Session()
    tmp.headers.update({'Cookie': cookie, 'User-Agent': 'Mozilla/5.0'})
    try:
        r = tmp.get('https://weibo.com/ajax/profile/info', params={'uid': '1'}, timeout=10)
        d = r.json()
        if d.get('errno') == 100000 or 'login' in str(d.get('msg', '')).lower():
            LOG.error('Cookie过期 请重新登录获取')
            sys.exit(1)
        LOG.info('Cookie有效')
    except Exception as e:
        LOG.warning(f'Cookie验证异常:{e} (继续)')

    # 初始化五层验证器
    verifier = None
    if not args.no_verify:
        verifier = FiveLevelVerifier(config)
        LOG.info(f'五层验证器已初始化: {verifier.available_models}个模型可用')

    # 创建采集器
    collector = WeiboCollector(
        cookie=cookie,
        config=config,
        verifier=verifier,
        output_dir=args.output,
        recency_days=args.recency,
        cookies=config.get('cookies', []),
    )

    def on_signal(sig, frame):
        LOG.info('\n中断 保存中...')
        collector.stop()

    signal.signal(signal.SIGINT, on_signal)

    LOG.info(f'{"=" * 50}')
    LOG.info(f'微博AI账号采集器 v7.1 | 模式:{args.mode} | 输出:{args.output}')
    LOG.info(f'验证模型:{verifier.available_models if verifier else 0}个' if verifier else '验证模型:已禁用')
    LOG.info(f'时效性:近{args.recency}天 | 搜索范围:{args.time_range}')
    LOG.info(f'最小置信度:{args.min_confidence}')
    LOG.info(f'反爬防护: UA池25个 | 速率限制:{config.get("rate_limit_per_minute", 60)}/分钟')
    cookie_count = len(config.get('cookies', [])) + (1 if cookie else 0)
    LOG.info(f'Cookie配置: {cookie_count}个 | 验证间隔:{config.get("cookie_validation_interval", 100)}次')
    LOG.info(f'{"=" * 50}')

    try:
        if args.mode == 'discover':
            kws = [k.strip() for k in args.keyword.split(',')] if args.keyword else None
            collector.discover_accounts(
                keywords=kws, max_search_pages=args.pages,
                time_range=args.time_range,
            )
            # 验证发现的账号
            if not args.no_verify and verifier:
                collector.verify_candidates(batch_size=args.batch_size)
            collector.continue_collect(only_ai=True, max_posts=args.max_posts, comment_top_n=args.comments_top)
            collector.export(prefix='discover_', min_confidence=args.min_confidence)

        elif args.mode == 'verify':
            if not verifier:
                LOG.error('需要配置模型API密钥才能使用verify模式')
                sys.exit(1)
            collector.verify_candidates(batch_size=args.batch_size)
            collector.export(prefix='verify_', min_confidence=args.min_confidence)

        elif args.mode == 'search':
            if not args.keyword:
                LOG.error('search需要 --keyword')
                sys.exit(1)
            for kw in args.keyword.split(','):
                collector.search_posts(kw.strip(), max_pages=args.pages, time_range=args.time_range)
            collector.export(prefix='search_', min_confidence=args.min_confidence)

        elif args.mode == 'full':
            if not args.uid:
                LOG.error('full需要 --uid')
                sys.exit(1)
            collector.deep_collect(args.uid, max_posts=args.max_posts, comment_top_n=args.comments_top)
            collector.export(prefix='full_', min_confidence=args.min_confidence)

        elif args.mode == 'continue':
            collector.continue_collect(only_ai=True, max_posts=args.max_posts, comment_top_n=args.comments_top)
            collector.export(prefix='continued_', min_confidence=args.min_confidence)

    except Exception as e:
        LOG.error(f'运行错误:{e}')
        import traceback
        traceback.print_exc()
    finally:
        collector.status()
        collector.export(prefix='final_', min_confidence=args.min_confidence)
        collector.cleanup()
        LOG.info('结束')


if __name__ == '__main__':
    main()
