# widget

인하대 공모전·대회 공지 + AI·에듀테크·교육 뉴스를 모아 `docs/feed.json`으로 공개합니다(GitHub Pages).

- `boards.json` 수집 대상 게시판 목록 (1단계 결과)
- `collect.py` 수집기 (표준 라이브러리만 사용), `test_collect.py` 테스트
- `state.json` 게시판별 이전 데이터·id·마감일 캐시 (실패 시 이전 데이터 유지용)
- `.github/workflows/feed.yml` 매일 06시대(KST) 실행, Actions 탭에서 수동 실행 가능

로컬 실행: `python collect.py` / 테스트: `python -m unittest test_collect`
