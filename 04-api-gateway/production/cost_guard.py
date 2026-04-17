"""
Cost Guard — Bảo Vệ Budget LLM

Mục tiêu: Tránh bill bất ngờ từ LLM API.
- Đếm tokens đã dùng mỗi ngày (in-memory) và mỗi tháng (Redis)
- Cảnh báo khi gần hết budget
- Block khi vượt budget

Exercise 4.4: check_budget() dùng Redis, reset theo tháng, trả bool.
CostGuard class: production-ready với daily budget, global guard, warning.
"""
import time
import logging
from dataclasses import dataclass, field
from datetime import datetime
from fastapi import HTTPException

# ── Redis (Exercise 4.4 requirement) ──────────────────────────────────────
import redis as redis_lib                                          # [MỚI]
                                                                   # [MỚI]
_redis_client: redis_lib.Redis | None = None                       # [MỚI]
                                                                   # [MỚI]
def get_redis() -> redis_lib.Redis:                                # [MỚI]
    """Lazy singleton Redis connection."""                         # [MỚI]
    global _redis_client                                           # [MỚI]
    if _redis_client is None:                                      # [MỚI]
        _redis_client = redis_lib.Redis(                           # [MỚI]
            host="localhost", port=6379, db=0,                     # [MỚI]
            decode_responses=True,                                 # [MỚI]
        )                                                          # [MỚI]
    return _redis_client                                           # [MỚI]

logger = logging.getLogger(__name__)

# Giá token (tham khảo, thay đổi theo model)
PRICE_PER_1K_INPUT_TOKENS  = 0.00015   # GPT-4o-mini: $0.15/1M input
PRICE_PER_1K_OUTPUT_TOKENS = 0.0006    # GPT-4o-mini: $0.60/1M output

MONTHLY_BUDGET_USD = 10.0              # [MỚI] Budget tháng per-user (Exercise 4.4)
MONTHLY_BUDGET_TTL = 32 * 24 * 3600   # [MỚI] TTL key Redis: 32 ngày


# ── Exercise 4.4: check_budget với Redis, reset tháng ─────────────────────
def check_budget(user_id: str, estimated_cost: float) -> bool:     # [MỚI]
    """                                                             # [MỚI]
    Return True nếu còn budget, False nếu vượt.                    # [MỚI]
                                                                   # [MỚI]
    Logic:                                                         # [MỚI]
    - Mỗi user có budget $10/tháng                                 # [MỚI]
    - Track spending trong Redis                                   # [MỚI]
    - Reset đầu tháng                                              # [MỚI]
    """                                                            # [MỚI]
    month_key = datetime.now().strftime("%Y-%m")                   # [MỚI]
    key = f"budget:{user_id}:{month_key}"                          # [MỚI]
                                                                   # [MỚI]
    r = get_redis()                                                # [MỚI]
    current = float(r.get(key) or 0)                               # [MỚI]
                                                                   # [MỚI]
    if current + estimated_cost > MONTHLY_BUDGET_USD:              # [MỚI]
        logger.warning(                                            # [MỚI]
            f"Monthly budget exceeded: user={user_id} "            # [MỚI]
            f"used=${current:.4f} estimated=${estimated_cost:.4f}" # [MỚI]
        )                                                          # [MỚI]
        return False                                               # [MỚI]
                                                                   # [MỚI]
    r.incrbyfloat(key, estimated_cost)                             # [MỚI]
    r.expire(key, MONTHLY_BUDGET_TTL)                              # [MỚI]
    return True                                                    # [MỚI]


def get_monthly_usage(user_id: str) -> dict:                       # [MỚI]
    """Trả về usage tháng hiện tại của user từ Redis."""            # [MỚI]
    month_key = datetime.now().strftime("%Y-%m")                   # [MỚI]
    key = f"budget:{user_id}:{month_key}"                          # [MỚI]
    r = get_redis()                                                # [MỚI]
    current = float(r.get(key) or 0)                               # [MỚI]
    return {                                                       # [MỚI]
        "user_id": user_id,                                        # [MỚI]
        "month": month_key,                                        # [MỚI]
        "cost_usd": round(current, 6),                             # [MỚI]
        "budget_usd": MONTHLY_BUDGET_USD,                          # [MỚI]
        "remaining_usd": round(max(0, MONTHLY_BUDGET_USD - current), 6), # [MỚI]
        "used_pct": round(current / MONTHLY_BUDGET_USD * 100, 1),  # [MỚI]
    }                                                              # [MỚI]


# ── Class CostGuard (daily, in-memory, giữ nguyên + nâng cấp nhỏ) ─────────
@dataclass
class UsageRecord:
    user_id: str
    input_tokens: int = 0
    output_tokens: int = 0
    request_count: int = 0
    day: str = field(default_factory=lambda: time.strftime("%Y-%m-%d"))

    @property
    def total_cost_usd(self) -> float:
        input_cost  = (self.input_tokens  / 1000) * PRICE_PER_1K_INPUT_TOKENS
        output_cost = (self.output_tokens / 1000) * PRICE_PER_1K_OUTPUT_TOKENS
        return round(input_cost + output_cost, 6)


class CostGuard:
    def __init__(
        self,
        daily_budget_usd: float = 1.0,        # $1/ngày per user
        global_daily_budget_usd: float = 10.0, # $10/ngày tổng cộng
        warn_at_pct: float = 0.8,              # Cảnh báo khi dùng 80%
    ):
        self.daily_budget_usd = daily_budget_usd
        self.global_daily_budget_usd = global_daily_budget_usd
        self.warn_at_pct = warn_at_pct
        self._records: dict[str, UsageRecord] = {}
        self._global_today = time.strftime("%Y-%m-%d")             # [SỬA] reset global theo ngày
        self._global_cost = 0.0

    def _get_record(self, user_id: str) -> UsageRecord:
        today = time.strftime("%Y-%m-%d")
        record = self._records.get(user_id)
        if not record or record.day != today:
            self._records[user_id] = UsageRecord(user_id=user_id, day=today)
        return self._records[user_id]

    def _reset_global_if_new_day(self) -> None:                    # [MỚI]
        """Reset global cost mỗi ngày mới."""                      # [MỚI]
        today = time.strftime("%Y-%m-%d")                          # [MỚI]
        if self._global_today != today:                            # [MỚI]
            self._global_cost = 0.0                                # [MỚI]
            self._global_today = today                             # [MỚI]

    def check_budget(self, user_id: str) -> None:
        """
        Kiểm tra budget trước khi gọi LLM.
        Raise 402 nếu vượt per-user budget.
        Raise 503 nếu vượt global budget.
        """
        self._reset_global_if_new_day()                            # [MỚI]
        record = self._get_record(user_id)

        # Global budget check
        if self._global_cost >= self.global_daily_budget_usd:
            logger.critical(f"GLOBAL BUDGET EXCEEDED: ${self._global_cost:.4f}")
            raise HTTPException(
                status_code=503,
                detail="Service temporarily unavailable due to budget limits. Try again tomorrow.",
            )

        # Per-user budget check
        if record.total_cost_usd >= self.daily_budget_usd:
            raise HTTPException(
                status_code=402,
                detail={
                    "error": "Daily budget exceeded",
                    "used_usd": record.total_cost_usd,
                    "budget_usd": self.daily_budget_usd,
                    "resets_at": "midnight UTC",
                },
            )

        # Warning khi gần hết budget
        if record.total_cost_usd >= self.daily_budget_usd * self.warn_at_pct:
            logger.warning(
                f"User {user_id} at {record.total_cost_usd/self.daily_budget_usd*100:.0f}% budget"
            )

    def record_usage(
        self, user_id: str, input_tokens: int, output_tokens: int
    ) -> UsageRecord:
        """Ghi nhận usage sau khi gọi LLM xong."""
        record = self._get_record(user_id)
        record.input_tokens  += input_tokens
        record.output_tokens += output_tokens
        record.request_count += 1

        cost = (
            input_tokens  / 1000 * PRICE_PER_1K_INPUT_TOKENS +
            output_tokens / 1000 * PRICE_PER_1K_OUTPUT_TOKENS
        )
        self._global_cost += cost

        logger.info(
            f"Usage: user={user_id} req={record.request_count} "
            f"cost=${record.total_cost_usd:.4f}/{self.daily_budget_usd}"
        )
        return record

    def get_usage(self, user_id: str) -> dict:
        record = self._get_record(user_id)
        return {
            "user_id": user_id,
            "date": record.day,
            "requests": record.request_count,
            "input_tokens": record.input_tokens,
            "output_tokens": record.output_tokens,
            "cost_usd": record.total_cost_usd,
            "budget_usd": self.daily_budget_usd,
            "budget_remaining_usd": max(0, self.daily_budget_usd - record.total_cost_usd),
            "budget_used_pct": round(record.total_cost_usd / self.daily_budget_usd * 100, 1),
        }


# Singleton
cost_guard = CostGuard(daily_budget_usd=1.0, global_daily_budget_usd=10.0)
