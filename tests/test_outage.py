"""소스 수집이 실패할 때의 동작: 공고를 마감으로 잘못 바꾸지 않고, 실패 신호는 오래 이어질 때만 낸다."""
import argparse
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from radar import __main__ as main
from radar.config import load_settings
from radar.db import Database
from radar.fetch import Fetcher
from radar.models import Posting
from radar.site import visible_postings
from radar.sources import SOURCES, saramin
from radar.sources.base import Source
from radar.status import effective_status, is_open

NOW = datetime(2026, 12, 27, 3, 0, tzinfo=timezone.utc)   # KST 12:00
LAST_OK = "2026-12-09T04:41:10+00:00"                     # 소스가 마지막으로 성공한 시각(18일 전)


def row(**kw):
    base = {"source": "lg", "status": "접수중", "end_at": None, "last_seen": "2026-12-09T04:41:01+00:00"}
    base.update(kw)
    return base


def test_failing_source_does_not_close_its_postings():
    # 수집이 18일째 실패 중이다. 마지막으로 읽었을 때 목록에 있던 공고는 그대로 접수중이다
    assert effective_status(row(), NOW) == "접수마감"                      # 예전 규칙(지금 기준): 잘못된 마감
    assert effective_status(row(), NOW, LAST_OK) == "접수중"
    assert is_open(row(end_at="2027-03-31T18:00"), NOW, LAST_OK)
    # 마감일이 지난 것은 수집 실패와 상관없이 마감
    assert effective_status(row(end_at="2026-12-20T18:00"), NOW, LAST_OK) == "접수마감"
    # 마지막 성공 때 이미 하루 넘게 목록에 없던 공고는 마감
    assert effective_status(row(last_seen="2026-12-07T00:00:00+00:00"), NOW, LAST_OK) == "접수마감"


def test_postings_of_failing_source_stay_on_the_site():
    rows = [row(), row(end_at="2026-12-10T18:00"), row(source="ok", last_seen="2026-12-10T00:00:00+00:00")]
    out = visible_postings(rows, NOW, 7, {"lg": LAST_OK, "ok": "2026-12-27T02:50:00+00:00"})
    # 실패 중인 소스의 공고는 남고, 마감일이 17일 지난 공고와 정상 소스에서 17일 전에 사라진 공고는 숨긴다
    assert [(r["source"], r["status"]) for r in out] == [("lg", "접수중")]


def test_source_seen_uses_successful_runs_and_stored_postings(tmp_path):
    db = Database(tmp_path / "t.sqlite")
    db.upsert(Posting(source="old", external_id="1", company="LG전자", title="AI", url="u"))   # 실행 기록이 지워진 소스
    db.finish_run(db.start_run("empty"), 0, 0)                                                  # 공고 0건으로 성공한 소스
    db.finish_run(db.start_run("bad"), 0, 0, error="Boom")
    seen = db.source_seen()
    assert set(seen) == {"old", "empty"} and seen["old"] == db.all_postings()[0]["last_seen"]


def test_only_long_outages_fail_the_run():
    runs = {
        "blip": {"last_ok": (NOW - timedelta(hours=3)).isoformat()},      # 세 시간 전에 성공: 잠깐 끊긴 것
        "dead": {"last_ok": (NOW - timedelta(days=3)).isoformat()},
        "never": {"last_ok": None},
    }
    assert main.persistent_failures(["blip", "dead", "never", "unknown"], runs, NOW) == ["dead", "never", "unknown"]
    assert main.persistent_failures([], runs, NOW) == []


class OneSource(Source):
    key, company, site_url = "fake", "가짜", "https://example.com"

    def __init__(self, postings):
        self.postings = postings

    def fetch_list(self, f):
        return [p.model_copy() for p in self.postings]


def P(i, title):
    return Posting(source="fake", external_id=str(i), company="네이버", title=title, url=f"https://x/{i}",
                   end_at=datetime(2999, 1, 1), status="접수중")


def test_recovered_source_alerts_postings_added_during_the_outage(tmp_path):
    db = Database(tmp_path / "t.sqlite")
    db.upsert(P(1, "AI Engineer"))
    db.mark_notified(["fake:1"])
    # 성공한 실행 기록은 없지만(오래 실패해 지워짐) 저장된 공고가 있으므로 새 소스가 아니다
    main.collect(OneSource([P(1, "AI Engineer"), P(2, "LLM Engineer")]), None, db, load_settings(), datetime.now(timezone.utc))
    assert [r["external_id"] for r in db.unnotified()] == ["2"]


class FlakyTransport(httpx.BaseTransport):
    def __init__(self, failures, status=200):
        self.failures, self.status, self.calls = failures, status, 0

    def handle_request(self, request):
        self.calls += 1
        if self.calls <= self.failures:
            raise httpx.ConnectTimeout("timed out", request=request)
        return httpx.Response(self.status, json={"ok": True}, request=request)


def fetcher(transport):
    f = Fetcher("test-agent", delay_sec=0, retry_wait_sec=0)
    f.http = httpx.Client(transport=transport)
    return f


def test_connection_failure_is_retried_once():
    t = FlakyTransport(failures=1)
    assert fetcher(t).get("https://example.com/a").json() == {"ok": True} and t.calls == 2
    t = FlakyTransport(failures=2)
    f = fetcher(t)
    with pytest.raises(httpx.ConnectTimeout):
        f.post("https://example.com/a", json={})
    assert t.calls == 2
    # 두 번 다 연결되지 않은 호스트는 이번 실행에서 다시 두드리지 않는다. 다른 호스트는 그대로 요청한다
    with pytest.raises(httpx.ConnectError):
        f.get("https://example.com/b")
    assert t.calls == 2
    assert f.get("https://other.example.com/").json() == {"ok": True} and t.calls == 3


def test_http_errors_are_not_retried():
    t = FlakyTransport(failures=0, status=403)   # 서버가 거절한 것은 다시 두드리지 않는다
    with pytest.raises(httpx.HTTPStatusError):
        fetcher(t).get("https://example.com/a")
    assert t.calls == 1


def test_sources_blocked_from_ci_are_skipped_there(tmp_path, monkeypatch):
    blocked = [s.key for s in SOURCES if s.ci_blocked]
    assert blocked == ["shinhanbank", "shinhanbank_ict"]
    calls = []

    class Blocked(OneSource):
        key, ci_blocked = "blocked", "403"

        def fetch_list(self, f):
            calls.append(self.key)
            return []

    monkeypatch.setenv("RADAR_DB_PATH", str(tmp_path / "t.sqlite"))
    monkeypatch.setenv("RADAR_SITE_DIR", str(tmp_path / "site"))
    monkeypatch.setattr(main, "get_sources", lambda keys: [Blocked([])])
    args = argparse.Namespace(sources=None, no_notify=True, bootstrap=False, no_site=True)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    assert main.cmd_run(args) == 0 and calls == []            # 자동 실행에서는 건너뛴다
    monkeypatch.delenv("GITHUB_ACTIONS")
    assert main.cmd_run(args) == 0 and calls == ["blocked"]   # 로컬 실행에서는 읽는다


def test_saramin_sector_tags_can_be_ignored_for_non_card_companies():
    html = """<div class="list_item"><div class="job_tit"><a class="str_tit" title="[신한은행] 개인정보보호/컴플라이언스 경력직 채용"
      href="/zf_user/jobs/relay/view?rec_idx=9"><span>x</span></a></div>
      <div class="job_meta"><span class="job_sector"><span>정보보안</span><span>AI(인공지능)</span></span></div></div>"""
    now = datetime(2026, 12, 27, 12, 0)
    assert "AI" in saramin.parse_list(html, "s", "신한은행", now)[0].job_text
    assert saramin.parse_list(html, "s", "신한은행", now, use_sectors=False)[0].job_text == ""
