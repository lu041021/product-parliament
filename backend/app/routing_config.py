"""Agent Parliament 路由评分用的关键词规则与模式配额，独立于打分逻辑本身以便追踪调优历史。

调优记录参见 wf-log（如 PR-E：risk_hits==1 权重 +1→+2）。
"""
from __future__ import annotations

HIGH_RISK_KEYWORDS = {
    "架构", "重构", "迁移", "审查", "review", "安全", "权限",
    "取舍", "tradeoff", "风险", "多模块", "跨阶段", "跨系统",
}

MULTI_PHASE_KEYWORDS = {"prd", "tech plan", "coding prompt", "release", "前端", "后端", "数据"}

# 支付/幂等/扣款类需求一旦出错代价是资金损失或重复扣款，且以 prd 形式出现意味着即将上线，
# 单靠 compare 的一轮讨论覆盖不全（benchmark BM-011 实测 compare 仍漏 1 项 must_fix）。
CRITICAL_DOMAIN_KEYWORDS = {"支付", "幂等", "扣款"}

# 各模式所需的最少角色数（用于 budget 比较）。旧模式保留给高级/兼容入口。
MODE_MIN_ROLES = {
    "fast": 1,
    "standard": 4,
    "risk": 5,
    "simple": 3,
    "compare": 4,
    "parliament": 6,
}

LITE_MODES = {"fast", "standard", "risk"}
LITE_REQUEST_BUDGET_SECONDS = {"fast": 30.0, "standard": 45.0, "risk": 60.0}
