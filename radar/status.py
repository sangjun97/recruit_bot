"""공고가 지금 접수 중인지 판단하는 규칙. 사이트 생성과 알림이 같은 규칙을 쓴다."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
OPEN_STATUSES = (None, "", "접수중", "접수예정", "상시")
CLOSED = "접수마감"
VANISHED_AFTER = timedelta(days=1)   # 공고 목록에서 이만큼 안 보이면 내려간 것으로 본다


def kst_naive(now_utc: datetime) -> datetime:
    return now_utc.astimezone(KST).replace(tzinfo=None)


def effective_status(row: dict, now_utc: datetime, source_seen: str | None = None) -> str | None:
    """저장된 상태에 마감일·목록 이탈을 반영한 현재 상태. end_at 은 KST 자연 시각 문자열이다.

    source_seen 은 이 공고의 소스 목록을 마지막으로 끝까지 읽은 시각(UTC ISO)이다. 주어지면 '목록에서 사라짐'을
    지금이 아니라 그 시각 기준으로 판단한다. 수집이 실패하는 동안에는 목록을 못 본 것이지 공고가 내려간 것이 아니다
    (2026-12: LG 수집이 18일 동안 실패하자 LG 공고가 전부 마감으로 바뀌고 사이트에서 사라졌다).
    """
    status = row.get("status")
    if status not in OPEN_STATUSES:
        return status
    end_at, last_seen = row.get("end_at"), row.get("last_seen") or ""
    if end_at and end_at < kst_naive(now_utc).isoformat(timespec="minutes"):
        return CLOSED
    reference = datetime.fromisoformat(source_seen) if source_seen else now_utc
    if last_seen and last_seen < (reference - VANISHED_AFTER).isoformat(timespec="seconds"):
        return CLOSED
    return status


def is_open(row: dict, now_utc: datetime, source_seen: str | None = None) -> bool:
    return effective_status(row, now_utc, source_seen) in OPEN_STATUSES
