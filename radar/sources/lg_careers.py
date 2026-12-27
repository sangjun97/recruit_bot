"""LG Careers(careers.lg.com) 수집기. LG전자·LG화학·LG에너지솔루션·LG이노텍·LG유플러스·LG CNS 등 LG 계열사 공고가 한 사이트에 올라온다.

- robots.txt 가 없다(careers.lg.com 은 앱 페이지가 돌아온다). 공고는 로그인 없이 공개.
- 2026-12-09부터 api.careers.lg.com 앞에 봇 확인(Cloudflare)이 생겨, 브라우저가 아닌 곳에서 API 를 직접 부르면 401 이 온다.
  그래서 API 를 직접 부르지 않고, 공고 페이지를 브라우저로 열어 그 페이지가 스스로 받아 온 응답을 읽는다
  (현대카드와 같은 방식. 2026-11-22 사용자 결정: 페이지가 열리면 브라우저로 읽는다). 봇 확인을 속이는 장치는 쓰지 않는다.
  브라우저가 확인을 통과하지 못하면 수집 실패로 드러난다.
- 목록: careers.lg.com/apply 를 열면 페이지가 rmk/search/retrieveJobNoticesList 를 받는다. 한 번에 전체 목록이 온다.
  각 항목에 시·도 단위 근무지(workLocationName)와 대분류 직군(jobGroupName, 예: '연구/개발')이 있다.
- 상세: careers.lg.com/apply/detail?id=<jobNoticeId> 를 열면 페이지가 rmk/job/retrieveJobNoticesDetail 을 받는다.
  근무지 자유 서술(workLocation, 예: '가산, 창원, 마곡, 양재, 평택, 여의도'), 모집 직무명(recruitJobName,
  recList[].jobGroupName), 직무별 locationName 이 있다. 새로 저장할 공고만 연다.
- 공고 링크: https://careers.lg.com/apply/detail?id=<jobNoticeId>
- 저장 범위: 제목·기간·전형 구분·링크·직무명·근무지 문장만. 본문(detailContext)은 저장하지 않는다.
"""
from __future__ import annotations

from datetime import datetime

from ..companies import LG_MAJOR
from ..fetch import Fetcher
from ..models import Posting
from .base import Source

BASE = "https://careers.lg.com"
LIST_MARK = "/rmk/search/retrieveJobNoticesList"
DETAIL_MARK = "/rmk/job/retrieveJobNoticesDetail"
DATA_WAIT_MS = 20_000   # 페이지가 봇 확인을 마치고 데이터를 받을 때까지 기다리는 한도


def _dt(s: str | None) -> datetime | None:
    if not s:
        return None
    for fmt in ("%Y.%m.%d %H:%M", "%Y-%m-%d %H:%M", "%Y.%m.%d"):
        try:
            return datetime.strptime(s.strip(), fmt)
        except ValueError:
            continue
    return None


def parse_list(data: dict, source_key: str) -> list[Posting]:
    out: list[Posting] = []
    for it in (data.get("data") or {}).get("jobNoticeList") or []:
        if it.get("noticeStatus") != "POSTING":
            continue  # '저장' 상태 등 게시 전 항목은 제외
        nid = it.get("jobNoticeId")
        if nid is None:
            continue
        out.append(
            Posting(
                source=source_key,
                external_id=str(nid),
                company=(it.get("companyName") or "LG").strip(),
                title=(it.get("jobNoticeName") or "").strip(),
                url=f"{BASE}/apply/detail?id={nid}",
                end_at=_dt(it.get("recEndDateTime")),
                career_type=it.get("careerTypeName") or None,
                employment_type=it.get("recruitTypeName") or None,
                status="접수중" if it.get("recAvail") else "접수마감",
                location_raw=(it.get("workLocationName") or "").strip() or None,   # 시·도. 상세에서 보강한다
            )
        )
    return out


def _detail_parts(detail: dict) -> tuple[dict, list[dict]]:
    root = (detail.get("data") or {}).get("jobNoticesDetail") or {}
    return root.get("jobNoticesDetail") or {}, root.get("recList") or []


def location_text_from_detail(list_location: str | None, detail: dict) -> str | None:
    """목록의 시·도 + 상세의 근무지 서술 + 직무별 근무지를 한 텍스트로 합친다."""
    jd, rec_list = _detail_parts(detail)
    lines: list[str] = []
    if list_location:
        lines.append(list_location)
    if (jd.get("workLocation") or "").strip():
        lines.append(jd["workLocation"].strip())
    for rec in rec_list:
        loc = (rec.get("locationName") or "").strip()
        if loc:
            job = (rec.get("jobGroupName") or rec.get("orgName") or "").strip()
            lines.append(f"{job}: {loc}" if job else loc)
    return "\n".join(dict.fromkeys(lines)) or None


def job_text_from_detail(detail: dict) -> str:
    """상세의 모집 직무명(줄 단위): 공고의 recruitJobName 과 모집 단위별 jobGroupName."""
    jd, rec_list = _detail_parts(detail)
    names = [(jd.get("recruitJobName") or "").strip()]
    names += [(rec.get("jobGroupName") or "").strip() for rec in rec_list]
    return "\n".join(dict.fromkeys(n for n in names if n))


class LGCareersSource(Source):
    detail_for_classify = True
    min_interval_min = 120   # 브라우저로 페이지를 열어야 해서 자주 읽지 않는다
    site_url = f"{BASE}/apply"

    def __init__(self, key: str = "lg", companies: set[str] | None = LG_MAJOR):
        self.key = key
        self.company = "LG (LG Careers)"
        self.companies = companies   # None 이면 계열사 전체. 기본은 주력 계열사만(companies.py)

    def _page_data(self, f: Fetcher, url: str, mark: str) -> dict:
        """url 을 브라우저로 열고, 그 페이지가 스스로 받아 온 응답(주소에 mark 가 든 것)을 돌려준다."""
        box: dict = {}

        def on_response(resp) -> None:
            # 봇 확인이 끝나기 전의 첫 요청은 401 이 온다. 페이지가 다시 받아 온 200 응답만 쓴다
            if mark not in resp.url or resp.status != 200 or "data" in box:
                return
            try:
                box["data"] = resp.json()
            except Exception:
                return

        page = f.browser.new_page()
        page.on("response", on_response)
        try:
            f.wait(url)
            resp = page.goto(url, wait_until="networkidle", timeout=60_000)
            if resp is not None and resp.status >= 400:
                raise RuntimeError(f"LG Careers 페이지 HTTP {resp.status}: {url}")
            waited = 0
            while "data" not in box and waited < DATA_WAIT_MS:
                page.wait_for_timeout(500)
                waited += 500
        finally:
            page.close()
        if "data" not in box:
            raise RuntimeError(f"LG Careers 페이지가 공고 데이터를 받지 못함 (봇 확인을 통과하지 못했거나 화면 구조가 바뀜): {url}")
        return box["data"]

    def fetch_list(self, f: Fetcher) -> list[Posting]:
        data = self._page_data(f, self.site_url, LIST_MARK)
        return self.scope(parse_list(data, self.key), self.companies)

    def fetch_detail(self, f: Fetcher, posting: Posting) -> str | None:
        detail = self._page_data(f, posting.url, DETAIL_MARK)
        jd, _ = _detail_parts(detail)
        start = _dt(jd.get("recStartDate"))
        if start:
            posting.start_at = start
        posting.job_text = job_text_from_detail(detail)
        return location_text_from_detail(posting.location_raw, detail)
