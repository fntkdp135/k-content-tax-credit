# -*- coding: utf-8 -*-
"""
K-콘텐츠 세액공제 심층 진단 솔루션
------------------------------------------------------------------
조세특례제한법 제25조의6 (영상콘텐츠 제작비용에 대한 세액공제)
· 동법 시행령 제22조의10 · 시행규칙 제13조의9 기준
적용기한: 2028. 12. 31.까지 발생한 제작비용

대형 회계법인 TAX 부서 지원용 포트폴리오 프로젝트

실행 방법
  pip install streamlit plotly
  streamlit run app.py
"""

import re

import streamlit as st
import streamlit.components.v1 as components
import plotly.graph_objects as go

# ══════════════════════════════════════════════════════════════
# 0. 법령 상수 (조특법 §25의6)
# ══════════════════════════════════════════════════════════════
SUNSET_DATE = "2028년 12월 31일"

# 기업 규모별 (기본공제율, 추가공제율)  — 2024. 1. 1. 이후 발생분
DEDUCTION_RATES = {
    "중소기업": {"basic": 0.15, "extra": 0.15},
    "중견기업": {"basic": 0.10, "extra": 0.10},
    "대기업":   {"basic": 0.05, "extra": 0.10},
}

# 배우 5인 출연료 합계 상한 비율 (초과분은 대상 제작비용에서 제외)
ACTOR_FEE_CAP_RATIO = 0.30

# 추가공제 적격 요건 5가지 (시행령 §22의10④, 시행규칙 §13의9)
EXTRA_REQUIREMENTS = [
    {
        "key": "req_domestic_shoot",
        "label": "➊ 촬영 단계 제작비의 80% 이상을 국내에서 지출",
        "help": "촬영에 쓴 돈(로케이션, 세트, 장비 렌탈 등) 중 국내에서 지출한 금액이 "
                "80% 이상이어야 합니다. 해외 촬영 비중이 20%를 넘으면 요건에서 탈락합니다.",
        "fix": "국내 로케이션·국내 렌탈/장비 업체 활용 비중을 높여 국내지출 비율을 80% 이상으로 끌어올려야 합니다. "
               "해외 촬영분은 국외 사용 제작비로 별도 관리하여 분모/분자 산정 근거를 남기십시오.",
    },
    {
        "key": "req_staff_wage",
        "label": "➋ 작가·주요스태프 인건비의 80% 이상을 내국인에게 지급",
        "help": "작가와 주요 스태프(연출·촬영·편집 등)에게 준 인건비 총액 중 "
                "내국인에게 지급한 금액이 80% 이상이어야 합니다.",
        "fix": "작가·연출·촬영·편집 등 주요 스태프 계약을 내국인 중심으로 재편하고, "
               "인건비 원천징수 자료와 계약서를 인별로 매칭해 내국인 지급비율 산식을 입증하십시오.",
    },
    {
        "key": "req_actor_wage",
        "label": "➌ 배우 출연료의 80% 이상을 내국인에게 지급",
        "help": "배우에게 준 출연료 총액 중 내국인 배우에게 지급한 금액이 80% 이상이어야 합니다. "
                "외국인 배우 출연료는 20%를 넘길 수 없습니다.",
        "fix": "외국인 배우 캐스팅 비중이 높다면 출연료 총액 기준 20% 이내로 관리해야 합니다. "
               "외국인 배우 출연료는 국내원천소득 원천징수 자료로 별도 구분 집계하십시오.",
    },
    {
        "key": "req_post_production",
        "label": "➍ 후반작업(편집·VFX·CG·사운드) 비용을 국내에서 지출",
        "help": "촬영이 끝난 뒤 하는 후반작업 — 편집, VFX·CG, 색보정(DI), 사운드 믹싱 등 — 에 쓴 돈 중 "
                "국내 업체에 지급한 비율이 기준 이상이어야 합니다. "
                "후반작업을 해외 스튜디오에 맡기면 놓치기 쉬운 요건입니다. "
                "(2024. 3. 22. 시행규칙 개정으로 새로 생긴 항목)",
        "fix": "VFX·CG·색보정·사운드믹싱 등 후반작업을 해외 스튜디오에 외주 중이라면 국내 업체로 전환 검토가 필요합니다. "
               "신설 항목이므로 별지 제8호의7서식 부표 작성 시 누락되지 않도록 유의하십시오.",
    },
    {
        "key": "req_copyright",
        "label": "➎ 저작권 3개 이상 보유 (공동보유 시 수익 50% 이상 배분)",
        "help": "복제권·공연권·방송권·전송권·배포권·2차적저작물작성권, 이 6개 권리 중 3개 이상을 "
                "제작사가 가지고 있어야 합니다. 다른 회사와 공동으로 보유한 권리는, "
                "그 권리로 벌어들인 수익의 50% 이상을 배분받는 경우에만 '보유'한 것으로 인정됩니다.",
        "fix": "OTT·방송사와의 계약에서 전권 양도(Buy-out) 조건이라면 요건 충족이 불가합니다. "
               "계약 협상 단계에서 최소 3개 권리를 유보하거나, 공동보유 시 수익배분율을 50% 이상으로 명시해야 합니다.",
    },
]

CONTENT_TYPES = {
    "방송프로그램 (드라마·애니메이션·다큐멘터리·오락)": "「방송법」에 따른 방송프로그램",
    "영화": "「영화 및 비디오물의 진흥에 관한 법률」에 따른 영화",
    "OTT 비디오물": "등급분류를 받고 온라인 동영상 서비스를 통해 시청에 제공된 비디오물",
}


# ══════════════════════════════════════════════════════════════
# 1. 페이지 설정 & 프리미엄 테마
# ══════════════════════════════════════════════════════════════
st.set_page_config(
    page_title="K-콘텐츠 세액공제 심층 진단 솔루션",
    page_icon="🎬",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Streamlit은 <html lang="en">을 기본으로 내보내기 때문에, 크롬이 이 페이지를 영어로 오인해
# 한국어 본문(예: 중소기업→"건축", 근거→"내일")을 자동번역해 버린다.
# 언어를 ko로 선언하고 notranslate를 걸어 번역 개입을 차단한다.
components.html(
    """
    <script>
      const doc = window.parent.document;
      doc.documentElement.lang = "ko";
      doc.documentElement.setAttribute("translate", "no");
      doc.documentElement.classList.add("notranslate");
      if (!doc.querySelector('meta[name="google"]')) {
        const m = doc.createElement("meta");
        m.name = "google";
        m.content = "notranslate";
        doc.head.appendChild(m);
      }
    </script>
    """,
    height=0,
)

st.markdown(
    """
    <style>
    .stApp {
        background: linear-gradient(160deg, #0b1220 0%, #111c33 45%, #0d1729 100%);
        color: #e8edf7;
    }
    .main .block-container { padding-top: 2.2rem; padding-bottom: 3rem; max-width: 1500px; }
    h1, h2, h3, h4 { color: #f2f6ff !important; letter-spacing: -0.6px; }
    hr { border-color: rgba(120,150,210,0.25) !important; }

    /* 브랜드 헤더 */
    .brand-badge {
        display:inline-block; padding:5px 14px; border-radius:999px;
        background:rgba(64,123,255,0.15); border:1px solid rgba(94,150,255,0.45);
        color:#8fb6ff; font-size:0.78rem; font-weight:600; letter-spacing:0.6px;
        margin-bottom:12px;
    }
    .brand-sub { color:#93a4c4; font-size:0.95rem; margin-top:-4px; }

    /* 패널 카드 */
    .panel {
        background: rgba(255,255,255,0.035);
        border: 1px solid rgba(125,160,225,0.20);
        border-radius: 16px; padding: 18px 22px; margin-bottom: 14px;
    }
    .panel-title {
        font-size:1.02rem; font-weight:700; color:#cfe0ff;
        margin-bottom:2px; letter-spacing:-0.3px;
    }
    .panel-value { font-size:1.85rem; font-weight:800; color:#ffffff; letter-spacing:-1px; }
    .panel-note { font-size:0.83rem; color:#8fa2c2; margin-top:6px; line-height:1.55; }
    .flag-warn { color:#ffc46b; font-weight:600; }
    .flag-ok   { color:#5fd39b; font-weight:600; }

    /* KPI 메트릭 */
    div[data-testid="stMetric"] {
        background: linear-gradient(150deg, rgba(38,63,120,0.55), rgba(22,36,68,0.55));
        border: 1px solid rgba(110,155,240,0.30);
        border-radius: 16px; padding: 20px 22px;
        box-shadow: 0 6px 22px rgba(0,0,0,0.30);
    }
    div[data-testid="stMetricLabel"] p { color:#9db6e4 !important; font-weight:600; font-size:0.9rem; }
    div[data-testid="stMetricValue"] { color:#ffffff !important; font-weight:800; letter-spacing:-1.2px; }
    div[data-testid="stMetricDelta"] { font-weight:600; }

    /* 하이라이트 KPI (총 절세) */
    .kpi-hero div[data-testid="stMetric"] {
        background: linear-gradient(150deg, rgba(30,105,215,0.75), rgba(18,60,140,0.75));
        border: 1px solid rgba(140,190,255,0.55);
        box-shadow: 0 8px 30px rgba(30,90,200,0.35);
    }

    /* 입력 위젯 */
    label, .stCheckbox label p, .stRadio label p { color:#c8d6ef !important; }
    div[data-testid="stWidgetLabel"] p { color:#c8d6ef !important; font-weight:600; }
    .stProgress > div > div > div > div { background: linear-gradient(90deg,#3b82f6,#22d3ee); }
    .stCaption, .stCaption p { color:#8194b5 !important; }

    /* 요건 충족 현황 행 */
    .req-row { display:flex; align-items:center; gap:6px; padding:7px 0;
               border-bottom:1px solid rgba(125,160,225,0.12); font-size:0.92rem; }
    .req-row:last-child { border-bottom:none; }
    .req-label { flex:1; color:#d3e0f5; }
    .chip { flex:none; padding:3px 12px; border-radius:999px;
            font-size:0.78rem; font-weight:700; letter-spacing:0.3px; }
    .chip-ok { background:rgba(34,197,94,0.18); color:#5fd39b; border:1px solid rgba(34,197,94,0.45); }
    .chip-no { background:rgba(239,68,68,0.15); color:#ff8b8b; border:1px solid rgba(239,68,68,0.40); }
    </style>
    """,
    unsafe_allow_html=True,
)


def won(amount: float) -> str:
    """원 단위 금액을 '1,234,567원 (약 123.5억원)' 형태로 표기."""
    base = f"{int(round(amount)):,}원"
    if abs(amount) >= 100_000_000:
        return f"{base} (약 {amount / 100_000_000:,.2f}억원)"
    if abs(amount) >= 10_000:
        return f"{base} (약 {amount / 10_000:,.0f}만원)"
    return base


def eok(amount: float) -> str:
    """억원 단위 축약 표기 (metric 값용)."""
    if abs(amount) >= 100_000_000:
        return f"{amount / 100_000_000:,.2f} 억원"
    if abs(amount) >= 10_000:
        return f"{amount / 10_000:,.0f} 만원"
    return f"{int(round(amount)):,} 원"


def _reformat_currency(key: str) -> None:
    """입력값에서 숫자만 남긴 뒤 3자리 콤마를 다시 입혀 세션에 되돌려 놓는다."""
    digits = re.sub(r"[^0-9]", "", st.session_state.get(key) or "")
    st.session_state[key] = f"{int(digits):,}" if digits else "0"


def currency_input(label: str, key: str, default: int, help: str = None) -> int:
    """3자리 콤마가 자동으로 표시되는 원 단위 금액 입력 위젯.

    st.number_input은 printf 포맷(%d)만 지원해 천단위 구분기호를 넣을 수 없으므로
    text_input + on_change 콜백으로 콤마 서식을 유지한다.
    """
    if key not in st.session_state:
        st.session_state[key] = f"{default:,}"
    st.text_input(label, key=key, on_change=_reformat_currency, args=(key,), help=help)
    digits = re.sub(r"[^0-9]", "", st.session_state[key] or "")
    return int(digits) if digits else 0


# ══════════════════════════════════════════════════════════════
# 2. 헤더
# ══════════════════════════════════════════════════════════════
st.markdown('<div class="brand-badge">TAX ADVISORY · MEDIA &amp; ENTERTAINMENT</div>',
            unsafe_allow_html=True)
st.title("🎬 K-콘텐츠 세액공제 심층 진단 솔루션")
st.markdown(
    '<p class="brand-sub">조세특례제한법 제25조의6 &nbsp;|&nbsp; 영상콘텐츠 제작비용에 대한 세액공제 '
    f'&nbsp;|&nbsp; 적용기한 {SUNSET_DATE}</p>',
    unsafe_allow_html=True,
)
st.divider()

col_input, col_result = st.columns([1, 1.28], gap="large")

# ══════════════════════════════════════════════════════════════
# 3. 좌측 — 입력 폼
# ══════════════════════════════════════════════════════════════
with col_input:
    st.subheader("📋 진단 정보 입력")

    st.markdown("##### 1. 기업 및 콘텐츠 구분")
    company_size = st.radio(
        "기업 규모",
        list(DEDUCTION_RATES.keys()),
        horizontal=True,
        help="조특법상 중소기업 → 중견기업 → 대기업 순으로 공제율이 낮아집니다.",
    )
    content_type = st.selectbox("영상콘텐츠 종류", list(CONTENT_TYPES.keys()))
    st.caption(f"적용 법령상 근거: {CONTENT_TYPES[content_type]}")

    st.markdown("")
    st.markdown("##### 2. 제작비용 (원 단위)")
    total_cost = currency_input(
        "총 제작비용",
        key="in_total_cost",
        default=10_000_000_000,
        help="국고보조금 사용액·국외 사용분 등 법정 제외항목을 이미 차감한 금액을 입력하십시오. "
             "숫자만 입력하면 3자리마다 콤마가 자동으로 표시됩니다.",
    )
    st.caption(f"↳ {eok(total_cost)}")

    actor_fee = currency_input(
        "상위 5인 배우 출연료 합계액",
        key="in_actor_fee",
        default=2_500_000_000,
        help="출연료가 가장 많은 배우 5인의 출연료 합계액. "
             "총 제작비용의 30%를 초과하면 초과분이 공제대상에서 제외됩니다.",
    )
    st.caption(f"↳ {eok(actor_fee)}")

    if total_cost > 0:
        st.caption(f"현재 배우 5인 출연료 비중: **{actor_fee / total_cost * 100:.2f}%** (기준 30%)")

    st.markdown("")
    st.markdown("##### 3. 추가공제 요건 체크리스트")
    st.caption("아래 5가지 요건을 **모두** 충족해야 추가공제가 적용됩니다.")

    checks = {}
    for req in EXTRA_REQUIREMENTS:
        checks[req["key"]] = st.toggle(req["label"], value=False, help=req["help"])


# ══════════════════════════════════════════════════════════════
# 4. 세액공제 계산 엔진
# ══════════════════════════════════════════════════════════════
# (1) 배우 5인 출연료 30% 초과분 차감
actor_cap = total_cost * ACTOR_FEE_CAP_RATIO
excess_actor_fee = max(0.0, actor_fee - actor_cap)
eligible_cost = max(0.0, total_cost - excess_actor_fee)
actor_ratio = (actor_fee / total_cost * 100) if total_cost else 0.0
cap_exceeded = excess_actor_fee > 0

# (2) 공제율 결정
rates = DEDUCTION_RATES[company_size]
basic_rate = rates["basic"]
extra_rate_max = rates["extra"]

unmet = [r for r in EXTRA_REQUIREMENTS if not checks[r["key"]]]
extra_qualified = len(unmet) == 0
applied_extra_rate = extra_rate_max if extra_qualified else 0.0

# (3) 공제액 산출
basic_credit = eligible_cost * basic_rate
extra_credit = eligible_cost * applied_extra_rate
total_credit = basic_credit + extra_credit
final_rate = basic_rate + applied_extra_rate
max_possible_rate = basic_rate + extra_rate_max
potential_gain = eligible_cost * (max_possible_rate - final_rate)


# ══════════════════════════════════════════════════════════════
# 5. 우측 — 결과 대시보드
# ══════════════════════════════════════════════════════════════
with col_result:
    st.subheader("📊 세액공제 진단 결과")

    # ── 대상 제작비용 재계산 패널 ──────────────────────────────
    if cap_exceeded:
        cap_line = (
            f'<span class="flag-warn">⚠ 배우 5인 출연료 한도 초과 — '
            f'{won(excess_actor_fee)} 이 공제대상에서 제외되었습니다.</span><br>'
            f'출연료 비중 {actor_ratio:.2f}% (한도 30% = {won(actor_cap)})'
        )
    else:
        cap_line = (
            f'<span class="flag-ok">✔ 배우 5인 출연료 한도 이내 — 차감액 없음</span><br>'
            f'출연료 비중 {actor_ratio:.2f}% (한도 30% = {won(actor_cap)})'
        )

    st.markdown(
        f"""
        <div class="panel">
            <div class="panel-title">최종 세액공제 대상 제작비용</div>
            <div class="panel-value">{won(eligible_cost)}</div>
            <div class="panel-note">
                총 제작비용 {won(total_cost)} − 배우 출연료 초과분 {won(excess_actor_fee)}<br>
                {cap_line}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # ── KPI 3종 ───────────────────────────────────────────────
    m1, m2 = st.columns(2)
    m1.metric(
        f"기본공제액 ({company_size} {basic_rate:.0%})",
        eok(basic_credit),
        help="세액공제 대상 제작비용 × 기업규모별 기본공제율",
    )
    m2.metric(
        f"추가공제액 ({applied_extra_rate:.0%})",
        eok(extra_credit),
        delta=("5대 요건 충족" if extra_qualified else f"{len(unmet)}개 요건 미충족"),
        delta_color=("normal" if extra_qualified else "inverse"),
        help=f"5대 요건 모두 충족 시 {extra_rate_max:.0%}p 가산",
    )

    st.markdown('<div class="kpi-hero">', unsafe_allow_html=True)
    st.metric(
        "💰 총 예상 절세 금액 (법인세 세액공제)",
        eok(total_credit),
        delta=f"적용 공제율 {final_rate:.0%} · 최대 {max_possible_rate:.0%}",
        delta_color="off",
    )
    st.markdown("</div>", unsafe_allow_html=True)

    # ── 공제율 시각화 ─────────────────────────────────────────
    st.markdown("")
    st.markdown(f"**적용 공제율 — {final_rate * 100:.0f}% / 법정 최대 {max_possible_rate * 100:.0f}%**")
    st.progress(min(final_rate / max_possible_rate, 1.0) if max_possible_rate else 0.0)

    gauge = go.Figure(
        go.Indicator(
            mode="gauge+number",
            value=final_rate * 100,
            number={"suffix": "%", "font": {"size": 40, "color": "#ffffff"}},
            gauge={
                "axis": {
                    "range": [0, 30],
                    "tickwidth": 1,
                    "tickcolor": "#7d92b8",
                    "tickfont": {"color": "#93a4c4", "size": 11},
                },
                "bar": {"color": "#3b82f6", "thickness": 0.72},
                "bgcolor": "rgba(255,255,255,0.04)",
                "borderwidth": 0,
                "steps": [
                    {"range": [0, basic_rate * 100], "color": "rgba(59,130,246,0.18)"},
                    {"range": [basic_rate * 100, max_possible_rate * 100],
                     "color": "rgba(34,211,238,0.13)"},
                ],
                "threshold": {
                    "line": {"color": "#22d3ee", "width": 4},
                    "thickness": 0.85,
                    "value": max_possible_rate * 100,
                },
            },
        )
    )
    gauge.update_layout(
        height=230,
        margin=dict(l=25, r=25, t=15, b=10),
        paper_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#e8edf7"),
    )
    st.plotly_chart(gauge, use_container_width=True)
    st.caption(
        f"청록색 기준선 = {company_size} 법정 최대 공제율 {max_possible_rate:.0%} "
        f"(기본 {basic_rate:.0%} + 추가 {extra_rate_max:.0%}p)"
    )

    # ── 요건 충족 현황 ────────────────────────────────────────
    with st.expander(f"🔎 추가공제 요건 충족 현황  ({5 - len(unmet)} / 5)", expanded=True):
        for req in EXTRA_REQUIREMENTS:
            ok = checks[req["key"]]
            badge = (
                '<span class="chip chip-ok">충족</span>' if ok
                else '<span class="chip chip-no">미충족</span>'
            )
            st.markdown(
                f'<div class="req-row">{"✅" if ok else "❌"}&nbsp;&nbsp;'
                f'<span class="req-label">{req["label"]}</span>{badge}</div>',
                unsafe_allow_html=True,
            )


# ══════════════════════════════════════════════════════════════
# 6. 하단 — 세무 컨설팅 코멘트
# ══════════════════════════════════════════════════════════════
st.divider()
st.subheader("🧭 Tax Advisory Comment — 실무 컨설팅 의견")

c_left, c_right = st.columns([1.35, 1], gap="large")

with c_left:
    if extra_qualified:
        st.success(
            f"**추가공제 요건 5가지를 모두 충족**하였습니다. "
            f"{company_size} 기준 법정 최대 공제율인 **{max_possible_rate:.0%}가** 적용되어 "
            f"총 **{won(total_credit)}의** 법인세 세액공제가 예상됩니다.\n\n"
            "다만 요건 충족 사실은 신고 시 **입증책임이 납세자에게** 있으므로, "
            "조특법 시행규칙 별지 제8호의7서식 및 부표에 기재할 국내지출 비율·내국인 인건비 비율 산식과 "
            "저작권 보유 계약서를 사전에 정비해 두시기 바랍니다."
        )
    else:
        st.warning(
            f"**추가공제 {len(unmet)}개 요건 미충족**으로 현재 기본공제율 {basic_rate:.0%}만 적용됩니다.\n\n"
            f"아래 항목을 보완하여 5가지 요건을 모두 충족하면 공제율이 "
            f"**{final_rate:.0%} → {max_possible_rate:.0%}로** 상승하여, "
            f"추가로 **{won(potential_gain)}의** 절세가 가능합니다."
        )
        for i, req in enumerate(unmet, start=1):
            st.markdown(f"**보완과제 {i}. {req['label']}**")
            st.markdown(f"&nbsp;&nbsp;&nbsp;↳ {req['fix']}")

    if cap_exceeded:
        st.error(
            f"**[배우 출연료 한도 초과]** 상위 5인 배우 출연료 합계액이 총 제작비용의 "
            f"**{actor_ratio:.2f}%로** 법정 한도 30%를 초과했습니다. "
            f"초과분 **{won(excess_actor_fee)}이** 공제대상 제작비용에서 제외되어, "
            f"공제율 {final_rate:.0%} 기준 약 **{won(excess_actor_fee * final_rate)}의** "
            "세액공제 손실이 발생합니다.\n\n"
            "→ 캐스팅 예산 재배분(출연료 비중 30% 이내 조정) 또는 총 제작비용 규모 조정을 통해 "
            "한도 내에서 관리하는 것이 유리합니다. 출연료 지급 시점·회차별 정산 구조를 활용한 "
            "과세연도 분산도 검토 대상입니다."
        )
    else:
        st.info(
            f"**[배우 출연료 한도]** 상위 5인 출연료 비중이 {actor_ratio:.2f}%로 한도 30% 이내입니다. "
            f"현재 여유분은 **{won(actor_cap - actor_fee)}이며,** 추가 캐스팅 시 이 범위 내에서 "
            "집행해야 공제대상 제작비용의 감소를 피할 수 있습니다."
        )

with c_right:
    st.info(
        f"**⏳ 일몰(적용기한) 안내**\n\n"
        f"본 세액공제는 **{SUNSET_DATE}까지 발생한 제작비용**에 대하여 적용됩니다.\n\n"
        "2025년 세법개정으로 종전 2025년 말 일몰이 **3년 재연장**된 것으로, "
        "차기 개정 시 추가 연장 여부는 확정되지 않았습니다.\n\n"
        "→ 다년간 진행되는 대형 프로젝트는 **제작비 발생 시점을 기한 내로 관리**하고, "
        "회차·시즌별 정산 일정을 세무 관점에서 미리 설계할 필요가 있습니다."
    )
    st.warning(
        "**📌 적용 전 필수 확인사항**\n\n"
        "① **제작자 요건**: 작가 계약 / 주요 출연자 계약 / 주요 스태프 2개 분야 이상 계약 / "
        "제작비 집행·관리 의사결정 중 **3개 이상**을 담당해야 합니다.\n\n"
        "② **제외항목**: 국가·지자체·공공기관·지방공기업 출연금 사용액, 국외 사용 제작비 등은 "
        "대상 제작비용에서 제외됩니다.\n\n"
        "③ **중복적용**: 통합투자세액공제 등 타 공제·감면과의 중복적용 배제 규정을 함께 검토해야 합니다."
    )

st.divider()
st.caption(
    "본 시뮬레이션은 조세특례제한법 제25조의6, 동법 시행령 제22조의10, 시행규칙 제13조의9 조문에 근거한 "
    "참고용 산출 결과이며, 실제 신고 시에는 개별 제작비 항목의 적격성 검토 및 최저한세·농어촌특별세 "
    "영향을 포함한 전문가 검증이 필요합니다.  © 2026 K-Content Tax Credit Diagnostic Solution"
)
