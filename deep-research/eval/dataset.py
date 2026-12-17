"""评测集：主题 + 可验证的参考事实（人工整理，来源 Wikipedia，便于量化事实覆盖）。"""
from __future__ import annotations

EVAL_TOPICS = [
    {
        "topic": "图灵测试是什么",
        "facts": [
            "图灵测试由艾伦·图灵于 1950 年提出",
            "测试通过人机对话判断机器能否表现出与人类不可区分的智能",
            "最初被称为「模仿游戏」（imitation game）",
        ],
    },
    {
        "topic": "Transformer 架构的核心思想",
        "facts": [
            "Transformer 由 Vaswani 等人在 2017 年论文《Attention Is All You Need》中提出",
            "核心机制是自注意力（self-attention）",
            "完全基于注意力，摒弃了循环（RNN）和卷积（CNN）结构",
        ],
    },
    {
        "topic": "强化学习中的探索与利用权衡",
        "facts": [
            "探索（exploration）指尝试新动作以获取更多信息",
            "利用（exploitation）指选择当前已知最优的动作",
            "ε-贪心（epsilon-greedy）是平衡两者的经典方法之一",
        ],
    },
]
