"""Pre-contract confirmation questions: 기획서 3.2 table, max 4, rule order."""
from __future__ import annotations

from .types import Industry, Question, SpotHistory

MAX_QUESTIONS = 4


def build_questions(h: SpotHistory, industry: Industry) -> tuple[Question, ...]:
    out: list[Question] = []
    spot = h.level == "spot"
    n_op = h.n_operator_changes or 0
    if spot and h.n_closed + n_op >= 2:
        parts = []
        if h.n_closed:
            parts.append(f"업소 {h.n_closed}곳이 문을 닫았")
        if n_op:
            parts.append(f"지금 영업 신고로 운영자가 {n_op}번 바뀌었")
        out.append(Question(1, f"이 호실에서 {'고, '.join(parts)}습니다. "
                               "바뀐 이유(임대 조건, 건물 문제 등)를 임대인·중개사에게 확인하세요."))
    if spot and h.n_closed >= 1 and h.mean_months is not None and h.mean_months < h.baseline_months:
        out.append(Question(2, f"이 호실에서 닫은 업소의 평균 영업 기간({h.mean_months:.1f}개월)이 "
                               f"서울에서 닫은 같은 업종 업소 평균({h.baseline_months:.1f}개월)보다 짧습니다. "
                               "계약 기간과 중도 해지 조건을 확인하세요."))
    # 12/23: 직전 업소 = 폐업일이 가장 늦은 업소(개업일 순 마지막이 아님)
    last = max(reversed(h.entries), key=lambda e: e.close_ym) if h.entries else None
    if spot and last is not None and last.industry == industry:
        out.append(Question(3, f"직전 업소도 같은 업종({industry})이었습니다. 남은 설비와 권리금 조건을 확인하세요."))
    if h.has_open_business:
        if spot:
            out.append(Question(4, "현재 영업 중인 업소가 있습니다. 양도 조건(권리금, 시설 인수)과 "
                                   "비우는 시점을 확인하세요."))
        else:
            where = "같은 층" if h.level == "floor" else "같은 건물"
            out.append(Question(4, f"{where}에 영업 중인 업소가 있습니다. 계약하려는 호실이 그 가게 자리라면 "
                                   "양도 조건(권리금, 시설 인수)과 비우는 시점을 확인하세요."))
    if not spot and h.level in ("floor", "building") and h.n_closed >= 2:
        where = "같은 층" if h.level == "floor" else "같은 건물"
        out.append(Question(7, f"{where}에서 업소 {h.n_closed}곳이 문을 닫았습니다. 그 가운데 계약하려는 "
                               "호실에 있던 가게가 있는지, 있다면 왜 나갔는지(임대 조건, 건물 문제 등) 중개사에게 확인하세요."))
    if not out and h.level in ("spot", "floor", "building") and h.n_closed >= 1:
        unit = {"spot": "이 호실", "floor": "같은 층", "building": "같은 건물"}[h.level]
        out.append(Question(8, f"{unit}에서 업소 {h.n_closed}곳이 문을 닫았습니다. "
                               "문을 닫은 이유(임대 조건, 건물 문제 등)를 임대인·중개사에게 확인하세요."))
    if h.level == "floor":
        out.append(Question(5, "같은 층에 여러 업소 기록이 있어 호실을 확정하지 못했습니다. "
                               "건축물대장과 계약서로 정확한 호실·면적을 확인하세요."))
    if h.level == "building":
        out.append(Question(5, "같은 건물 기록뿐이라 층·호실을 확정하지 못했습니다. "
                               "건축물대장과 계약서로 정확한 층·호실·면적을 확인하세요."))
    if h.level == "none":
        out.append(Question(6, "이 자리의 음식점·카페 영업 신고 기록이 없습니다. "
                               "건축물 용도가 음식점 영업이 가능한 근린생활시설인지 확인하세요."))
    return tuple(out[:MAX_QUESTIONS])
