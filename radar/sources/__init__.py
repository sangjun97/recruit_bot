"""수집 소스 레지스트리.

새 기업을 추가할 때는 먼저 robots.txt·이용약관·공고 제공 방식을 조사해 research/sources.md 에 기록한다.
관심 분야는 두 가지다(radar/categories.py): 카드사는 전체 공고, 그 밖의 대기업은 AI·데이터 직무 공고만 남긴다.
그룹 통합 사이트에서 어느 계열사까지 남길지는 radar/companies.py 에 있다.

추가 기준(2026-11-22 사용자 결정):
- 공고 목록 경로가 robots.txt 로 금지된 사이트는 추가하지 않는다.
- 이용약관이 개인적인 이용까지 금지하는 회사는 제외한다. 영리 이용·제3자 제공만 금지하는 약관은 괜찮다.
- 공고 페이지가 허용돼 있으면, 데이터가 다른(금지된) 경로에서 오더라도 페이지를 브라우저로 열어 화면을 읽는다.
- 공고 페이지 자체가 자동 접근을 막는 회사는, 그 회사가 쓰는 채용 솔루션의 공개 API 가 있으면 그것으로 받는다.
- 그래도 모으기 어려운 회사는 채용 포털(사람인·잡코리아)에서 그 회사가 직접 올린 공고를 읽는다. 포털에도 같은 기준을 적용한다
  (robots.txt 가 금지하거나 약관이 자동 수집을 금지하는 포털은 쓰지 않는다: 링커리어, 원티드, 인크루트 등).
"""
from __future__ import annotations

from .base import Source
from .careerlink import CareerlinkSource
from .cj import CJSource
from .doosan import DoosanSource
from .greenhouse import GreenhouseSource
from .greeting import GreetingSource
from .hanwha import HanwhaSource
from .hd_hyundai import HDHyundaiSource
from .hmg import HyundaiMotorGroupSource
from .jobkorea import JobKoreaSearchSource
from .kakao import KakaoSource
from .kt import KTSource
from .lg_careers import LGCareersSource
from .lotte import LotteSource
from .naver import NaverSource
from .nonghyup import NonghyupCardSource
from .recruiter_co_kr import RecruiterCoKrSource
from .samsung_careers import SamsungCareersSource
from .saramin import SaraminCompanySource
from .shinhancard import ShinhanCardSource
from .shinsegae import ShinsegaeSource
from .sk_careers import SkCareersSource

SOURCES: list[Source] = [
    # --- 카드사 (전체 공고) ----------------------------------------------------
    # 현대카드와 현대커머셜이 한 사이트를 쓴다. 제목 머리말로 회사를 가려, 현대커머셜 단독 공고는 AI 직무일 때만 남긴다.
    RecruiterCoKrSource(
        key="hyundaicard", company="현대카드/현대커머셜", subdomain="careerhyundai",
        title_companies={"현대카드": "현대카드", "현대커머셜": "현대커머셜", "현대카드/커머셜": "현대카드/현대커머셜"},
    ),
    CareerlinkSource(key="kbcard", company="KB국민카드", site="https://kbcard.careerlink.kr", co_no="CO202407240379"),
    ShinhanCardSource(key="shinhancard"),
    # 우리카드 경력·계약직 수시채용. robots.txt 가 AI 학습 이용을 거절하는 사이트라 근무지 문장을 LLM 에 보내지 않는다
    GreetingSource(
        key="wooricard", company="우리카드", base="https://wooricard.career.greetinghr.com",
        list_path="/ko/open-positions", llm_ok=False,
    ),
    # 우리카드 신입 공채는 별도 사이트(careerlink)에 올라온다
    CareerlinkSource(key="wooricard_open", company="우리카드 (공채)", site="https://wooricard.careerlink.kr", co_no="CO202409050397"),
    NonghyupCardSource(key="nhcard"),
    # 삼성카드는 아래 삼성커리어스에, BC카드는 KT그룹 채용에 함께 올라온다.

    # --- 카드사 보완: 채용 포털 (2026-11-22 사용자 결정) --------------------------
    # 하나카드·롯데카드는 공식 채용 사이트를 읽을 수 없고(robots.txt 금지, 이미지 공고), 신한카드는 일부 공고를 포털에만 올린다.
    # 각 회사가 포털에 직접 올린 공고만 읽는다. 같은 공고가 겹치면 앞에 있는 소스 것을 남긴다(radar/dedupe.py).
    SaraminCompanySource(key="saramin_hanacard", company="하나카드", csn="d3d0QVlUVzlSL0tPYjhoZ0lJd1Jvdz09"),
    SaraminCompanySource(key="saramin_lottecard", company="롯데카드", csn="NFQ1RmFyL0dhbGI4ZjdCOXorS1ZWQT09"),
    SaraminCompanySource(key="saramin_shinhancard", company="신한카드", csn="WXlrQkdrMFZFUlo3NUVWZWc2YUZ5Zz09"),
    JobKoreaSearchSource(key="jobkorea_hanacard", company="하나카드", keyword="하나카드", corp_names={"하나카드"}),
    JobKoreaSearchSource(key="jobkorea_lottecard", company="롯데카드", keyword="롯데카드", corp_names={"롯데카드"}),

    # --- 대기업 (AI·데이터 직무만) ----------------------------------------------
    SamsungCareersSource(key="samsung"),
    LGCareersSource(key="lg"),
    SkCareersSource(key="sk"),
    HyundaiMotorGroupSource(
        key="hyundai", company="현대자동차", base="https://talent.hyundai.com", hgr_cd="1", service="HM", view_ext="hc",
    ),
    HyundaiMotorGroupSource(
        key="kia", company="기아", base="https://career.kia.com", hgr_cd="2", service="KM", view_ext="kc",
    ),
    # robots.txt 가 AI 학습 이용을 거절하는 사이트라 근무지 문장을 LLM 에 보내지 않는다
    GreetingSource(key="autoever", company="현대오토에버", base="https://career.hyundai-autoever.com", llm_ok=False),
    CareerlinkSource(key="hyundaicapital", company="현대캐피탈", site="https://career.hyundaicapital.com", co_no="CO202602134662"),
    # 브라우저로 여는 jobflex 사이트. 급하지 않으므로 2시간에 한 번만 연다
    RecruiterCoKrSource(key="glovis", company="현대글로비스", subdomain="glovis", list_path="/career/apply", min_interval_min=120),
    NaverSource(key="naver"),
    KakaoSource(key="kakao"),
    # 자체 사이트가 자동 접근을 막는 두 회사는 채용 솔루션(Greenhouse)의 공개 API 로 받는다. 쿠팡 게시판은 전 세계 공고라 한국 근무만 남긴다
    GreenhouseSource(
        key="coupang", company="쿠팡", board="coupang", site_url="https://www.coupang.jobs/kr/",
        location_filter=r"Korea|Seoul|Pangyo", min_interval_min=120,
    ),
    GreenhouseSource(key="krafton", company="크래프톤", board="krafton", site_url="https://www.krafton.com/careers/", min_interval_min=60),
    KTSource(key="kt"),
    LotteSource(key="lotte"),
    HanwhaSource(key="hanwha"),
    CJSource(key="cj"),
    ShinsegaeSource(key="shinsegae"),
    HDHyundaiSource(key="hd"),
    DoosanSource(key="doosan"),
    CareerlinkSource(key="kbstar", company="KB국민은행", site="https://kbstar.careerlink.kr", co_no="CO202507252710"),
    # 신한은행 채용 사이트는 2026-12-21경부터 GitHub 실행기의 접속에 403 을 돌려준다(국내 PC 에서는 열린다).
    # 자동 실행에서는 건너뛰고, 신한은행이 사람인에 직접 올린 공고로 보완한다. 로컬에서 실행하면 공식 사이트도 읽는다.
    RecruiterCoKrSource(
        key="shinhanbank", company="신한은행", subdomain="shinhan", list_path="/career/jobs", min_interval_min=120,
        ci_blocked="2026-12-21경부터 403",
    ),
    RecruiterCoKrSource(
        key="shinhanbank_ict", company="신한은행", subdomain="shinhandigital", list_path="/career/jobs", min_interval_min=120,
        ci_blocked="2026-12-21경부터 403",
    ),
    # 사람인의 직무 분류 태그는 넓게 붙어 있어(보안 공고에도 'AI(인공지능)') 카드사가 아닌 회사는 제목으로만 분류한다
    SaraminCompanySource(
        key="saramin_shinhanbank", company="신한은행", csn="ZmExenNMS3JoVXFtSHlzNUVidUJwUT09", use_sectors=False,
    ),
]

# 수집기는 만들었지만 사용자 승인을 기다리는 소스. 기본 실행에는 들어가지 않고, --sources 로 이름을 주면 실행된다.
PENDING_SOURCES: list[Source] = []


def get_sources(keys: list[str] | None = None) -> list[Source]:
    """수집할 소스. 키를 주지 않으면 SOURCES 전부, 키를 주면 승인 대기 소스에서도 찾는다."""
    if not keys:
        return SOURCES
    wanted = set(keys)
    known = SOURCES + PENDING_SOURCES
    picked = [s for s in known if s.key in wanted]
    missing = wanted - {s.key for s in picked}
    if missing:
        raise SystemExit(f"알 수 없는 소스: {', '.join(sorted(missing))}. 사용 가능: {', '.join(s.key for s in known)}")
    return picked
