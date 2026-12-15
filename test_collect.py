import unittest
from datetime import date
from collect import is_contest, norm_title, merge, scope_of, extract_deadline, same_story

COLS = ["컴퓨터공학과", "경영학과"]


def post(title, college, d="2026-12-01", url=None):
    return {"title": title, "college": college, "date": d, "url": url or f"https://x/{college}/{title}/{d}"}


class Filter(unittest.TestCase):
    def test_keywords(self):
        for t in ["2026 INHA AI 프롬프트 활용 경진대회", "아이디어 공모전 안내", "해커톤 참가자 모집", "AI x SPACE 챌린지", "i-PAC 인증 콘테스트",
                  "[2026 한국정책학회 추계학술대회] 캡스톤 디자인 정책 공모전 모집안내"]:
            self.assertTrue(is_contest(t), t)

    def test_excluded(self):
        for t in ["2026 체육대회 개최", "추계 학술대회 안내", "대회의실 사용 안내", "공모전 결과 발표", "장학금 신청 안내",
                  "쇼츠 영상 공모전 결과 및 시상 안내", "iGEM 경진대회 금메달 수상", "공모전 참가비 지급 신청"]:
            self.assertFalse(is_contest(t), t)


class Board(unittest.TestCase):
    def test_new_badge_stripped(self):
        from collect import parse_board
        row = '<tr><td><a href="/bbs/kr/8/1/artclView.do" class="artclLinkView"><!--[x]--> SW 경진대회 <span class="new">새글</span></a></td><td class="_artclTdRdate">2026.12.15.</td></tr>'
        p = parse_board(row, {"url": "https://www.inha.ac.kr/bbs/kr/8/artclList.do", "college": "본부", "type": "html"})[0]
        self.assertEqual((p["title"], p["date"], p["url"]), ("SW 경진대회", "2026-12-15", "https://www.inha.ac.kr/bbs/kr/8/1/artclView.do"))


    def test_home_page(self):
        from collect import parse_board
        page = '<li> <a href="/ko/ctl_news/news/view/10706"> <em>2026학년도 AI활용 학습 노하우 공모전 안내</em> <span><time datetime="2026-11-10T17:48:33+09:00">x</time></span> </a> </li>'
        p = parse_board(page, {"url": "https://ctlt.inha.ac.kr/", "college": "교수학습개발센터", "type": "home"})[0]
        self.assertEqual((p["title"], p["date"], p["url"], p["body"]),
                         ("2026학년도 AI활용 학습 노하우 공모전 안내", "2026-11-10", "https://ctlt.inha.ac.kr/ko/ctl_news/news/view/10706", False))


class Merge(unittest.TestCase):
    def test_norm_strips_prefix_and_dept(self):
        a = norm_title("[안내][컴퓨터공학과] 2026 SW 경진대회 (재공지)", COLS)
        b = norm_title("[홍보] 2026 SW  경진대회!", COLS)
        self.assertEqual(a, b)

    def test_same_notice_merged(self):
        g = merge([post("[안내] 2026 SW 경진대회", "본부", "2026-12-02"),
                   post("[컴퓨터공학과] 2026 SW 경진대회", "컴퓨터공학과", "2026-12-01")], COLS)
        self.assertEqual(len(g), 1)
        self.assertEqual(g[0]["posts"][0]["date"], "2026-12-01")  # 가장 먼저 올라온 날

    def test_different_year_round_deadline_not_merged(self):
        for a, b in [("2025 SW 경진대회", "2026 SW 경진대회"), ("제3회 해커톤", "제4회 해커톤"),
                     ("공모전 (~12/18)", "공모전 (~12/20)")]:
            self.assertEqual(len(merge([post(a, "본부"), post(b, "경영학과")], COLS)), 2, (a, b))

    def test_far_apart_dates_not_merged(self):
        self.assertEqual(len(merge([post("SW 경진대회", "본부", "2025-12-01"), post("SW 경진대회", "본부", "2026-12-01")], COLS)), 2)


class Scope(unittest.TestCase):
    def test_scope(self):
        self.assertEqual(scope_of(["본부"]), "공통")
        self.assertEqual(scope_of(["컴퓨터공학과", "경영학과"]), "공통")
        self.assertEqual(scope_of(["컴퓨터공학과"]), "컴퓨터공학과")


class Deadline(unittest.TestCase):
    P = date(2026, 12, 1)

    def test_range(self):
        self.assertEqual(extract_deadline(["접수기간: 2026. 12. 1.(화) ~ 2026. 12. 18.(금) 18:00"], self.P), "2026-12-18")

    def test_until_without_year_rolls_over(self):
        self.assertEqual(extract_deadline(["신청 마감: 1월 5일까지"], self.P), "2027-01-05")

    def test_ambiguous_is_null(self):
        self.assertIsNone(extract_deadline(["1차 접수 ~12.10", "2차 접수 ~12.24"], self.P))

    def test_unrelated_period_ignored(self):
        self.assertIsNone(extract_deadline(["실습기간 2027. 1. 4.(월) ~ 2027. 6. 18.(금)"], self.P))


class News(unittest.TestCase):
    def test_same_story(self):
        self.assertTrue(same_story("오픈AI, GPT-6 공개...추론 성능 대폭 향상", "[속보] 오픈AI, GPT-6 공개…추론 성능 향상"))
        self.assertFalse(same_story("오픈AI, GPT-6 공개", "교육부, 2027 대입 개편안 발표"))


if __name__ == "__main__":
    unittest.main()
