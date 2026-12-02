# 강산 통합 관제실 v9 — 리디자인 · 보완 아이디어 · 속도 진단

- 대상: Lovable 프로젝트 `Kangsan Dashboard` (86d57e65-…)
- 작업 방식: 라이브(main)는 건드리지 않고 **Draft "v9 리디자인 + 속도개선 (Claude)"** 에서 작업 → 확인 후 Accept 시 반영

---

## 1. 디자인 방향 (첨부 9장 분석 결과)

| 레퍼런스 | 채택 요소 |
|---|---|
| Talvo (검정+라임) | 좌측 사이드바 내비, 초대형 숫자 + 3색 세그먼트 바, 반원 게이지, 라임 단일 포인트 컬러 |
| Northwind CRM (글래스) | 반투명 글래스 카드, 팀원 원형 진행률 카드 → **관리자 3인 할일 보드** |
| vitrea (앱 카드) | 내부 앱/외부 링크 카드 — 둥근 아이콘 박스 + 이름 + 설명 |
| Excel/Sales 대시보드 | 점선 그리드, 절제된 축 라벨, KPI 타일 + 증감 칩 |

**컬러 토큰(다크)**: 배경 `#0A0B09` · 카드 `#141611` · 텍스트 `#F2F4EE` · 포인트 라임 `#D4F24A` · 보조 cyan `#5CC8E6` / blue `#7B93FF`

---

## 2. 연결된 앱 현황 & 보완 아이디어

### 2-1. 현재 연결 구조

| 앱 키 | 출처 | 대시보드 표시 | 확인된 문제 |
|---|---|---|---|
| `listings` 매물관리 | Supabase edge `public-stats` | 전체/등록/미갱신 | 브라우저가 직접 호출 + 서버 크론 중복 |
| `property` 전원·단독·상가 | Supabase edge | 3분류 건수 | 소스가 분류 필드 미제공 → **수동값 유지 중** |
| `homepage` 홈페이지 | Supabase edge | 방문수/매물수 | 소스가 **방문수 필드 미제공** → 빈 값 |
| `oceanstay` | Supabase edge | 전체/승인 | – |
| `vibe` AI 인용도 | lovable.app API | 평균 점수 | – |
| `planner` 플래너 | Supabase edge (토큰) | 유튜브 유료가입자 현재/목표 | 공개 통계 401 → DB값 의존 |
| `realtors_*` 협회 | Supabase edge (토큰) | 남/북구 방문·회원 | – |
| YouTube Data API | 서버 함수 | 2개 채널 | 페이지 열 때마다 API 4회 호출 |
| 뉴스/날씨/고시 | 내부 DB(크론 수집) | 리스트 | – |

### 2-2. 즉시 효과 큰 보완 (우선순위 순)

1. **🔴 앱 헬스 로그** — 지금은 동기화 실패 시 `status='warn'`만 남고, 화면은 `'warning'`만 검사해서 **경고가 한 번도 표시되지 않는 버그** 존재(v9 초안에서 수정). 추가로 `sync_log`(app_key, ok, error, ms, at) 테이블을 두고 카드에 "마지막 동기화 3분 전 · 응답 420ms" 표시.
2. **🟠 미갱신 매물 액션 리스트** — 숫자만 보여주는 KPI를 "갱신 필요 매물 TOP 10 + [바로 갱신] 버튼"으로. 새벽 루틴에서 바로 처리 가능.
3. **🟠 매물 파이프라인 퍼널** — 신규 접수 → 광고 등록 → 상담 → 계약. 월간 전환율을 Northwind식 파이프라인 탭으로.
4. **🟡 국토부 실거래가 위젯** — 공공데이터포털 API로 포항 북구/남구 아파트·단독 주간 거래량·평균가 추이. 유튜브/블로그 콘텐츠 소재로 직결.
5. **🟡 유튜브 추이 차트** — 현재 `delta_week` 한 값뿐. `youtube_daily`(date, subs, views) 스냅샷을 크론으로 쌓아 30일 라인 차트 + 쇼츠 조회수 TOP5.
6. **🟡 콘텐츠 업로드 스트릭** — 블로그·유튜브·밴드 업로드 여부를 달력 잔디(GitHub 스타일)로. 새벽 5시 블로그 루틴 연속일 표시.
7. **🟢 AI 아침 브리핑 카드** — 05:00 크론으로 "어제 대비 변화 3줄 요약"(신규 매물, 구독자 증감, 경고 앱) 생성 → 대시보드 최상단 + 단톡방 공유용 텍스트 복사 버튼.
8. **🟢 소스 앱 보강 요청** — `homepage`에 방문수, `property`에 분류 필드, `planner` 공개 통계 토큰 정리 → 수동값 제거.

---

## 3. 속도가 느린 이유 (코드 분석)

| # | 원인 | 위치 | 영향 |
|---|---|---|---|
| 1 | **인증 직렬 대기** — Supabase 2곳 세션 확인 → `link_admin_on_login` RPC → admins 조회가 끝나야 화면 표시. `onAuthStateChange`가 2개라 RPC가 **로드마다 2~3회 중복 호출** | `lib/auth.tsx` | 첫 화면 1~3초 지연 |
| 2 | **캐시 없는 데이터 훅** — `useTable`/`useYouTube`/`useWeather` 등 15개+가 `useState+useEffect`로 각자 조회. 화면 마운트 시 **25개 이상 요청 동시 발사**, 캐시 0 | `hooks/useDashboard.ts` | 매 진입마다 전부 재조회 |
| 3 | **브라우저가 서버 동기화를 돌림** — `AppStatus`가 60초마다 `sync-apps` 실행 → 서버가 외부 8개 앱을 (각 8초 타임아웃) 호출. 이미 DB 크론이 5분마다 같은 작업 수행 중 → **완전 중복**. 탭을 여러 개 열면 배로 증가 | `AppStatus.tsx`, `usePlannerAutoSync` | 서버·외부 앱 부하, 응답 지연 |
| 4 | **동기화 → 실시간 → 재조회 연쇄** — sync가 `apps`를 업데이트 → realtime 이벤트 → refetch, 동시에 60초 interval refetch까지 | `useAppChanges` | 1분마다 중복 쿼리 폭주 |
| 5 | **같은 데이터 2번 조회** — `useListingsKpi`를 KPIs와 Charts가 각각 호출, 각자 60초 폴링 + 외부 edge 함수 직접 호출 | `KPIs.tsx`, `Charts.tsx` | 요청 2배 |
| 6 | **YouTube API 매번 호출** — 페이지 열 때마다 채널당 2회(총 4회) 외부 API | `youtube.functions.ts` | 1~2초 + 쿼터 소모 |
| 7 | **무거운 번들 일괄 로드** — recharts(~400KB), 1,349줄 `Sections.tsx`, 15개 섹션 전부 첫 로드 | `routes/index.tsx` | 모바일 체감 큼 |
| 8 | **폰트 렌더 차단** — Pretendard 전체 static CSS(jsdelivr) + Google Fonts | `__root.tsx` | 첫 글자 표시 지연 |
| 9 | **스크롤 버벅임** — `background-attachment: fixed` + radial-gradient, 전 섹션 fade-in | `styles.css` | 모바일 스크롤 jank |
| 10 | **뉴스 새로고침 = 페이지 전체 리로드** (`window.location.reload()`) | `NewsSection` | 전부 다시 로드 |
| 11 | **탭이 숨겨져도 폴링 계속** (60초, 30초 interval) | 여러 훅 | 백그라운드 낭비 |

## 4. 해결책 (v9 Draft 2단계에 반영)

| 조치 | 기대 효과 |
|---|---|
| 데이터 훅 전부 **React Query 전환** (staleTime 5분, 공유 캐시, 탭 숨김 시 폴링 중지) | 재방문 즉시 표시, 요청 수 1/3 |
| `AppStatus` 60초 sync 루프·플래너 자동 sync **제거** → DB 크론(5분)만 사용, 화면은 realtime 수신만 | 서버 부하·외부 호출 대폭 감소 |
| `link_admin_on_login`은 **사용자당 1회**(sessionStorage), loadAdmin 중복 제거, 로딩 중 스켈레톤 셸 표시 | 첫 화면 체감 1~2초 단축 |
| `useListingsKpi` 단일 쿼리로 공유 | 중복 요청 제거 |
| YouTube 결과 서버/클라이언트 30분 캐시 | API 호출 4회 → 30분당 1회 |
| 차트·유튜브·뉴스·플래너 등 하단 섹션 **지연 로딩**(React.lazy + 화면 진입 시 조회) | 초기 JS·요청 절반 이하 |
| Pretendard **dynamic-subset** + preconnect | 폰트 대기 감소 |
| 고정 배경/과도한 애니메이션 제거 | 스크롤 부드러움 |
| 뉴스 새로고침은 쿼리 무효화로 | 리로드 제거 |

### 추가 확인 권장 (코드 밖)
- Supabase 프로젝트 **리전**: 내부(Lovable Cloud)·외부(`vrhyuvaokmxwkrivyawc`)·연동 앱 7곳이 미국 리전이면 왕복마다 150~250ms. 신규 프로젝트는 **Seoul(ap-northeast-2)** 권장.
- 연동 앱 edge 함수 **콜드 스타트**: 첫 호출 1~3초. 크론이 5분마다 깨우므로 화면에서는 직접 호출하지 않는 것이 핵심.
