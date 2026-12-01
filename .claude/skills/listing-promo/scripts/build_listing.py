#!/usr/bin/env python3
"""강산부동산 매물안내 빌더.

사용법:
  python3 build_listing.py listing.json --check            # 법정 명시사항 검증만
  python3 build_listing.py listing.json --out out/ [--png]  # 검증 + 카드 HTML(+PNG) 생성

가격 단위: 만원 (price / deposit / monthly)
"""
import argparse
import base64
import mimetypes
import html
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OFFICE_PATH = HERE.parent / "assets" / "office.json"
PYEONG = 3.3058
PLACEHOLDER = "__입력필요__"

OFFICE_REQUIRED = {
    "name": "중개사무소 명칭",
    "address": "중개사무소 소재지",
    "phone": "중개사무소 연락처",
    "reg_no": "중개사무소 등록번호",
    "ceo": "개업공인중개사 성명",
}
LISTING_REQUIRED = {
    "address": "소재지",
    "type": "중개대상물 종류",
    "deal": "거래 형태",
    "move_in": "입주가능일",
}
BUILDING_REQUIRED = {
    "total_floors": "총 층수",
    "approval_date": "사용승인일",
    "direction": "방향",
    "parking": "주차대수",
    "maintenance_fee": "관리비",
}
HOUSING_TYPES = ("아파트", "빌라", "다세대", "연립", "오피스텔", "원룸", "투룸",
                 "단독", "다가구", "전원주택", "주택")
LAND_TYPES = ("토지", "대지", "전", "답", "임야")


def empty(v):
    return v is None or v == "" or (isinstance(v, str) and PLACEHOLDER in v)


def fmt_won(manwon):
    """만원 단위 정수 -> '2억 3,500만원'."""
    if manwon is None:
        return ""
    manwon = int(manwon)
    eok, rest = divmod(manwon, 10000)
    parts = []
    if eok:
        parts.append(f"{eok}억")
    if rest:
        parts.append(f"{rest:,}만원")
    elif eok:
        parts[-1] += "원"
    return " ".join(parts) if parts else "0원"


def price_text(L):
    deal = L.get("deal", "")
    if deal == "매매":
        return f"매매 {fmt_won(L.get('price'))}"
    if deal == "전세":
        return f"전세 {fmt_won(L.get('deposit') or L.get('price'))}"
    if deal in ("월세", "단기"):
        return f"보증금 {fmt_won(L.get('deposit'))} / 월 {fmt_won(L.get('monthly'))}"
    return f"{deal} {fmt_won(L.get('price'))}"


def area_text(m2):
    if not m2:
        return ""
    return f"{m2:g}㎡({m2 / PYEONG:.1f}평)"


def fee_text(fee):
    if not fee:
        return ""
    if isinstance(fee, (int, float)):
        return f"월 {int(fee):,}원"
    s = f"월 {int(fee.get('total', 0)):,}원"
    items = fee.get("items") or {}
    if items:
        s += " (" + ", ".join(f"{k} {int(v):,}" for k, v in items.items()) + ")"
    if fee.get("note"):
        s += f" ※{fee['note']}"
    return s


def check(L, O):
    rows = []  # (항목, ok, 메모)
    for k, label in OFFICE_REQUIRED.items():
        rows.append((f"[사무소] {label}", not empty(O.get(k)), "office.json"))

    t = L.get("type", "")
    is_land = any(t.startswith(x) for x in LAND_TYPES)
    is_house = any(x in t for x in HOUSING_TYPES)

    for k, label in LISTING_REQUIRED.items():
        rows.append((label, not empty(L.get(k)), ""))

    deal = L.get("deal")
    if deal == "매매":
        rows.append(("가격(매매가)", not empty(L.get("price")), "만원"))
    elif deal == "전세":
        rows.append(("가격(전세보증금)", not empty(L.get("deposit") or L.get("price")), "만원"))
    else:
        rows.append(("가격(보증금/월세)", not empty(L.get("deposit")) and not empty(L.get("monthly")), "만원"))

    if is_land:
        rows.append(("토지면적(㎡)", not empty(L.get("land_m2")), ""))
    else:
        area_ok = not empty(L.get("area_exclusive_m2")) or not empty(L.get("total_floor_m2"))
        rows.append(("면적(전용 또는 건물 통매매 시 연면적, ㎡)", area_ok, ""))
        for k, label in BUILDING_REQUIRED.items():
            rows.append((label, not empty(L.get(k)), ""))
        if is_house:
            rows.append(("방 수", not empty(L.get("rooms")), ""))
            rows.append(("욕실 수", not empty(L.get("baths")), ""))

    fee = L.get("maintenance_fee")
    if isinstance(fee, dict) and fee.get("basis") == "정액" and (fee.get("total") or 0) >= 100000:
        rows.append(("관리비 항목별 세분 표시(정액 10만원↑)", bool(fee.get("items")), "고시 기준"))

    return rows


def print_report(rows):
    print("| 항목 | 결과 | 비고 |\n|---|---|---|")
    for label, ok, memo in rows:
        print(f"| {label} | {'✅' if ok else '❌ 누락'} | {memo} |")
    missing = [r[0] for r in rows if not r[1]]
    print()
    print("결과: 통과" if not missing else f"결과: 누락 {len(missing)}건 → " + ", ".join(missing))
    return not missing


def location_text(L):
    """소재지 + 단지명. 단지명이 이미 동 이름을 포함하면(홍보용 제목 등) 주소만 표시."""
    addr = str(L.get("address") or "").strip()
    name = str(L.get("complex") or "").strip()
    last = addr.split()[-1] if addr else ""
    return addr if not name or (last and last in name) else f"{addr} {name}"


def spec_rows(L):
    e = lambda v: "" if v is None else str(v)
    rows = [
        ("소재지", location_text(L)),
        ("종류/거래", f"{e(L.get('type'))} / {e(L.get('deal'))}"),
    ]
    if L.get("land_m2") and not L.get("total_floor_m2"):
        rows.append(("토지면적", area_text(L["land_m2"])))
    if L.get("area_exclusive_m2"):
        sup = f" · 공급 {area_text(L['area_supply_m2'])}" if L.get("area_supply_m2") else ""
        rows.append(("면적", f"전용 {area_text(L['area_exclusive_m2'])}{sup}"))
    if L.get("total_floor_m2"):
        land = f" · 대지 {area_text(L['land_m2'])}" if L.get("land_m2") else ""
        rows.append(("면적", f"연면적 {area_text(L['total_floor_m2'])}{land}"))
    if L.get("total_floors"):
        rows.append(("층", f"{e(L.get('dong_floor'))}".strip() or f"총 {L['total_floors']}층"))
    for k, label in (("approval_date", "사용승인"), ("direction", "방향")):
        if L.get(k):
            rows.append((label, e(L[k])))
    if L.get("rooms") is not None:
        rows.append(("방/욕실", f"{L.get('rooms')} / {L.get('baths')}"))
    for k, label in (("parking", "주차"), ("move_in", "입주")):
        if L.get(k):
            rows.append((label, e(L[k])))
    if L.get("maintenance_fee"):
        rows.append(("관리비", fee_text(L["maintenance_fee"])))
    return rows


CSS = """
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:'Noto Sans KR',sans-serif;background:#fff;color:#111827}
.card{width:%(w)spx;height:%(h)spx;display:flex;flex-direction:column;overflow:hidden;background:#fff}
.top{flex-shrink:0;background:#1a6fdb;color:#fff;padding:%(pad)spx}
.badge{display:inline-block;background:#fff;color:#1a6fdb;font-weight:700;border-radius:8px;padding:6px 16px;font-size:%(fs_s)spx}
.title{font-family:'Noto Serif KR',serif;font-weight:900;font-size:%(fs_t)spx;margin-top:18px;line-height:1.25}
.price{font-weight:900;font-size:%(fs_p)spx;color:#ffd84d;margin-top:10px}
.body{flex:1;min-height:0;overflow:hidden;padding:%(pad)spx;display:flex;flex-direction:column;gap:%(gap)spx}
.hl{list-style:none;display:flex;flex-direction:column;gap:10px}
.hl li{font-size:calc(%(fs_h)spx * var(--k,1));font-weight:700;padding-left:40px;position:relative}
.hl li:before{content:'✔';position:absolute;left:0;color:#1a6fdb}
table{width:100%%;border-collapse:collapse;font-size:calc(%(fs_s)spx * var(--k,1))}
td{border-bottom:1px solid #dde2ec;padding:7px 6px;vertical-align:top}
td:first-child{color:#6b7280;width:24%%;white-space:nowrap}
.foot{flex-shrink:0;background:#111827;color:#fff;padding:%(pad_f)spx %(pad)spx;font-size:%(fs_f)spx;line-height:1.6}
.foot b{font-size:%(fs_s)spx}
.id{float:right;color:#9ca3af}
.hero{position:relative;flex-shrink:0;height:%(hero)spx;background:#1a6fdb center/cover no-repeat;color:#fff}
.hero:after{content:'';position:absolute;inset:0;background:linear-gradient(180deg,rgba(0,0,0,0) 30%%,rgba(0,0,0,.82) 100%%)}
.hero .cap{position:absolute;left:%(pad)spx;right:%(pad)spx;bottom:%(pad_f)spx;z-index:1}
.hero .title,.hero .price{text-shadow:0 2px 12px rgba(0,0,0,.55)}
.hero .title{margin-top:12px}
"""

SIZES = {
    "square": dict(hero=560, w=1080, h=1350, pad=52, pad_f=26, gap=22, fs_s=26, fs_t=58, fs_p=72, fs_h=34, fs_f=22),
    "a4": dict(hero=400, w=794, h=1123, pad=40, pad_f=20, gap=20, fs_s=17, fs_t=40, fs_p=50, fs_h=23, fs_f=14),
}


def photo_src(photo):
    """대표사진: 로컬 파일은 data URI로 내장(HTML 단독 공유 가능), URL은 그대로 사용."""
    if not photo:
        return None
    photo = str(photo)
    if photo.startswith(("http://", "https://", "data:")):
        return photo
    p = Path(photo).expanduser()
    if not p.is_file():
        print(f"⚠️ 대표사진 파일을 찾을 수 없어 사진 없이 만듭니다: {p}")
        return None
    mime = mimetypes.guess_type(p.name)[0] or "image/jpeg"
    return f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode()


FIT_JS = """<script>(function(){function fit(){var b=document.querySelector('.body'),k=1,r=document.documentElement;
r.style.setProperty('--k',1);while(b.scrollHeight>b.clientHeight+1&&k>0.62){k-=0.03;r.style.setProperty('--k',k);}}
fit();if(document.fonts)document.fonts.ready.then(fit);})();</script>"""


def render(L, O, size, photo=None):
    s = SIZES[size]
    esc = html.escape
    region = " ".join(str(L.get("address", "")).split()[-1:])  # 마지막 행정동
    title = f"{region} {L.get('type', '')} {L.get('deal', '')}"
    hl = "".join(f"<li>{esc(h)}</li>" for h in (L.get("highlights") or [])[:4])
    rows = "".join(f"<tr><td>{esc(k)}</td><td>{esc(v)}</td></tr>" for k, v in spec_rows(L))
    foot = (f"<b>{esc(O['name'])}</b> · 대표 공인중개사 {esc(O['ceo'])}<span class='id'>매물번호 {esc(str(L.get('id', '')))}</span><br>"
            f"{esc(O['address'])} · ☎ {esc(O['phone'])}"
            + (f" / {esc(O['mobile'])}" if not empty(O.get('mobile')) else "")
            + f"<br>등록번호 {esc(O['reg_no'])}")
    cap = (f"<span class=\"badge\">{esc(L.get('deal', ''))} · {esc(L.get('type', ''))}</span>"
           f"<div class=\"title\">{esc(L.get('complex') or title)}</div>"
           f"<div class=\"price\">{esc(price_text(L))}</div>")
    src = photo_src(photo or L.get("cover_photo"))
    head = (f'<div class="hero" style="background-image:url(\'{esc(src)}\')"><div class="cap">{cap}</div></div>'
            if src else f'<div class="top">{cap}</div>')
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<title>{esc(title)} 매물안내</title>
<link href="https://fonts.googleapis.com/css2?family=Noto+Serif+KR:wght@900&family=Noto+Sans+KR:wght@400;700;900&display=swap" rel="stylesheet">
<style>{CSS % s}</style></head><body><div class="card">
{head}
<div class="body"><ul class="hl">{hl}</ul><table>{rows}</table></div>
<div class="foot">{foot}</div></div>{FIT_JS}</body></html>"""


NODE_SHOT = """
const {chromium}=require('playwright');
(async()=>{const [u,o,w,h,d]=process.argv.slice(1);
const b=await chromium.launch();
const p=await b.newPage({viewport:{width:+w,height:+h},deviceScaleFactor:+d});
await p.goto(u);await p.waitForTimeout(800);await p.screenshot({path:o});await b.close();})();
"""


def to_png(html_path, png_path, size):
    s = SIZES[size]
    scale = 2 if size == "a4" else 1
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:  # Python 패키지가 없으면 Node Playwright 사용
        import subprocess
        subprocess.run(["node", "-e", NODE_SHOT, html_path.resolve().as_uri(), str(png_path),
                        str(s["w"]), str(s["h"]), str(scale)], check=True)
        return
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": s["w"], "height": s["h"]}, device_scale_factor=scale)
        pg.goto(html_path.resolve().as_uri())
        pg.wait_for_timeout(800)
        pg.screenshot(path=str(png_path), full_page=False)
        b.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("listing")
    ap.add_argument("--office", default=str(OFFICE_PATH))
    ap.add_argument("--check", action="store_true", help="검증만 수행")
    ap.add_argument("--out", help="카드 출력 폴더")
    ap.add_argument("--png", action="store_true", help="PNG도 렌더링(Playwright)")
    ap.add_argument("--photo", help="대표사진 경로 또는 URL (listing.json의 cover_photo보다 우선)")
    ap.add_argument("--force", action="store_true", help="누락이 있어도 카드 생성(초안용)")
    a = ap.parse_args()

    L = json.loads(Path(a.listing).read_text(encoding="utf-8"))
    O = json.loads(Path(a.office).read_text(encoding="utf-8"))

    ok = print_report(check(L, O))
    print(f"\n가격 표기: {price_text(L)}")
    if L.get("area_exclusive_m2"):
        print(f"면적 표기: 전용 {area_text(L['area_exclusive_m2'])}")
    if L.get("maintenance_fee"):
        print(f"관리비 표기: {fee_text(L['maintenance_fee'])}")

    if a.check or not a.out:
        sys.exit(0 if ok else 1)
    if not ok and not a.force:
        print("\n누락 항목이 있어 카드 생성을 중단합니다. (초안이 필요하면 --force)")
        sys.exit(1)

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for size in SIZES:
        hp = out / f"card_{size}.html"
        hp.write_text(render(L, O, size, a.photo), encoding="utf-8")
        print(f"생성: {hp}")
        if a.png:
            pp = hp.with_suffix(".png")
            to_png(hp, pp, size)
            print(f"생성: {pp}")


if __name__ == "__main__":
    main()
