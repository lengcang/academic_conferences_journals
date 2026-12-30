"""Additional parser unit tests covering ccfddl, se-deadlines, WikiCFP, journals, domestic CN, and industry testing."""

from __future__ import annotations

from collector.sources.ccfddl import _parse_ccfddl_yaml
from collector.sources.domestic_cn import DOMESTIC_TARGETS, parse_domestic_cn_html
from collector.sources.industry_testing import _parse_testing_conferences_yaml
from collector.sources.journals import JOURNAL_CFP_TARGETS, parse_journal_cfp_page
from collector.sources.se_deadlines import _extract_se_deadlines
from collector.sources.wikicfp import parse_wikicfp_table


def test_parse_ccfddl_multi_cycle_yaml() -> None:
    sample_yaml = """
- title: ICSE
  description: International Conference on Software Engineering
  sub: SE
  rank:
    ccf: A
    core: A*
  confs:
    - year: 2028
      id: icse2028
      link: https://conf.researchr.org/home/icse-2028
      timezone: AoE
      date: Apr 29 - May 7, 2028
      place: Waikoloa, Hawaii, USA
      timeline:
        - abstract_deadline: "2027-07-23 23:59:59"
          deadline: "2027-07-30 23:59:59"
          comment: "First Cycle"
        - abstract_deadline: "2027-10-15 23:59:59"
          deadline: "2027-10-22 23:59:59"
          comment: "Second Cycle"
"""
    items = _parse_ccfddl_yaml(sample_yaml, "icse", min_year=2027)
    assert len(items) == 2
    assert items[0].rank["ccf"] == "A"
    assert items[0].abstract_deadline_bjt == "2027-07-24T19:59:59+08:00"
    assert items[1].full_deadline_bjt == "2027-10-23T19:59:59+08:00"


def test_parse_se_deadlines_journal_first() -> None:
    data = [
        {
            "title": "ICSE-JF",
            "full_name": "ICSE 2027 Journal-First Track",
            "year": 2027,
            "link": "https://conf.researchr.org/track/icse-2027/icse-2027-journal-first",
            "deadline": "2027-02-01 23:59:59",
            "timezone": "AoE",
            "sub": ["JF"],
        }
    ]
    items = _extract_se_deadlines(data, min_year=2027)
    assert len(items) == 1
    assert items[0].category == "intl_journal_si"
    assert items[0].track == "Journal-First"
    assert items[0].full_deadline_bjt == "2027-02-02T19:59:59+08:00"


def test_parse_wikicfp_special_issue_and_conf() -> None:
    html = """
    <table>
      <tr>
        <td><a href="/cfp/servlet/event.showcfp?eventid=99911">IST SI 2027</a></td>
        <td>Special Issue on LLM-based Software Testing in Information and Software Technology</td>
      </tr>
      <tr><td>N/A</td><td>Online</td><td>Jun 15, 2027</td></tr>
    </table>
    """
    items = parse_wikicfp_table(html)
    assert len(items) == 1
    assert items[0].category == "intl_journal_si"
    assert items[0].full_deadline_bjt == "2027-06-16T19:59:59+08:00"
    assert "软件测试" in items[0].sub_fields


def test_parse_publisher_journal_cfp() -> None:
    html = """
    <article>
      <h3><a href="/special-issue/ai-testing">AI-Driven Automated Software Testing and Repair</a></h3>
      <p>Manuscript submission deadline: May 20, 2027. Submit via portal.</p>
    </article>
    """
    items = parse_journal_cfp_page(html, JOURNAL_CFP_TARGETS[0])
    assert len(items) == 1
    assert items[0].category == "intl_journal_si"
    assert items[0].rank["ccf"] == "A"
    assert items[0].full_deadline_bjt == "2027-05-21T19:59:59+08:00"


def test_parse_domestic_cn_jos() -> None:
    html = """
    <ul>
      <li><a href="/news/si2027">“面向大模型的软件测试与可信保障”专刊征文通知（截稿日期：2027年6月30日）</a></li>
    </ul>
    """
    items = parse_domestic_cn_html(html, DOMESTIC_TARGETS[0])
    assert len(items) == 1
    assert items[0].category == "domestic_cn"
    assert items[0].full_deadline_bjt == "2027-06-30T23:59:59+08:00"


def test_parse_industry_testing_yaml() -> None:
    raw = """
- name: EuroSTAR 2027
  url: https://conference.eurostarsoftwaretesting.com/
  location: Stockholm, Sweden
  dates: June 15-18, 2027
  cfp: 2027-01-31
"""
    items = _parse_testing_conferences_yaml(raw)
    assert len(items) == 1
    assert items[0].category == "industry_testing"
    assert items[0].full_deadline_bjt == "2027-02-01T19:59:59+08:00"
