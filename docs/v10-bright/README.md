# v10 밝은 테마 적용 파일

| 파일 | 넣을 곳 | 방법 |
|---|---|---|
| `v10-bright.css` | `src/styles.css` | 파일 **맨 끝에 그대로 붙여넣기** (기존 내용 삭제 X) |
| `theme.tsx` | `src/lib/theme.tsx` | 파일 전체 교체 (기본 테마 = 밝은 테마) |
| `src/routes/__root.tsx` | 글꼴 링크 2개 | 아래처럼 교체 |

```tsx
// 교체 전 (2개)
{ rel: "stylesheet", href: "https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard.css" },
{ rel: "stylesheet", href: "https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;700&display=swap" },

// 교체 후 (1개) — 필요한 글자만 받아서 더 빠름
{ rel: "stylesheet", href: "https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css" },
```

`styles.full.css` = v9 초안 styles.css + v10 블록을 합친 완성본(전체 교체용).
