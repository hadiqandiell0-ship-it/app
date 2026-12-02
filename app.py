"""
محلل أداء المبيعات الشهري — Monthly Sales Performance Analyzer (v2)
تطبيق Streamlit بواجهة عربية (RTL) ولوحة تحليل كاملة.
"""

from __future__ import annotations

import re
from io import StringIO

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

# ----------------------------------------------------------------------------
# إعدادات عامة
# ----------------------------------------------------------------------------

st.set_page_config(
    page_title="محلل أداء المبيعات الشهري",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="collapsed",
)

MONTHS_AR = [
    "يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
    "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر",
]
MONTHS_EN = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Tajawal:wght@400;500;700;800&display=swap');

html, body, [class*="css"], [data-testid="stAppViewContainer"] {
    font-family: 'Tajawal', 'Segoe UI', system-ui, sans-serif;
}

[data-testid="stAppViewContainer"] { direction: rtl; }
[data-testid="stHeader"] { background: transparent; }
[data-testid="stSidebar"] { direction: rtl; }

.block-container { padding-top: 2.2rem; padding-bottom: 3rem; max-width: 1150px; }

.hero {
    background: linear-gradient(120deg, #0f172a 0%, #123f56 55%, #0e7490 100%);
    border-radius: 22px;
    padding: 30px 34px 26px;
    color: #fff;
    margin-bottom: 22px;
    box-shadow: 0 18px 40px -24px rgba(14, 116, 144, .8);
}
.hero h1 { font-size: 2rem; margin: 0 0 6px; font-weight: 800; letter-spacing: -.2px; }
.hero p  { margin: 0; opacity: .82; font-size: 1rem; }
.hero .pill {
    display: inline-block; margin-top: 14px; padding: 5px 14px;
    border-radius: 999px; background: rgba(255,255,255,.14);
    font-size: .82rem; letter-spacing: .3px;
}

.kpi-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(165px, 1fr)); gap: 12px; margin: 4px 0 18px; }
.kpi {
    background: #ffffff; border: 1px solid #e6ecf1; border-radius: 16px;
    padding: 15px 17px; box-shadow: 0 6px 18px -14px rgba(15,23,42,.55);
}
.kpi .label { font-size: .82rem; color: #64748b; margin-bottom: 6px; font-weight: 500; }
.kpi .value { font-size: 1.5rem; font-weight: 800; color: #0f172a; line-height: 1.25; }
.kpi .sub   { font-size: .78rem; margin-top: 6px; font-weight: 600; }
.kpi .up    { color: #0f766e; }
.kpi .down  { color: #b91c1c; }
.kpi .flat  { color: #64748b; }

.section-title {
    font-size: 1.12rem; font-weight: 700; color: #0f172a;
    margin: 8px 0 10px; padding-right: 12px; border-right: 4px solid #0e7490;
}

.insight {
    background: #f8fafc; border: 1px solid #e6ecf1; border-right: 4px solid #0e7490;
    border-radius: 12px; padding: 11px 15px; margin-bottom: 8px;
    font-size: .95rem; color: #1e293b; line-height: 1.7;
}

.tbl { width: 100%; border-collapse: separate; border-spacing: 0; background: #fff;
    border: 1px solid #e6ecf1; border-radius: 14px; overflow: hidden; font-size: .93rem; }
.tbl th { background: #f1f5f9; color: #475569; font-weight: 600; padding: 10px 14px; text-align: right; }
.tbl td { padding: 10px 14px; border-top: 1px solid #eef2f6; text-align: right; color: #1e293b; }
.tbl td.num { font-variant-numeric: tabular-nums; }
.g-up { color: #0f766e; font-weight: 700; }
.g-down { color: #b91c1c; font-weight: 700; }

div[data-testid="stMetric"] { background: #fff; border: 1px solid #e6ecf1; border-radius: 14px; padding: 10px 14px; }
.stButton > button, .stDownloadButton > button { border-radius: 12px; font-weight: 700; }
</style>
"""

st.markdown(CSS, unsafe_allow_html=True)


# ----------------------------------------------------------------------------
# دوال مساعدة
# ----------------------------------------------------------------------------

_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def parse_sales(raw: str) -> tuple[list[float], list[str]]:
    """يحوّل نص المستخدم إلى قائمة أرقام، ويعيد قائمة الأخطاء إن وجدت."""
    if not raw or not raw.strip():
        return [], ["الرجاء إدخال أرقام المبيعات أولاً."]

    text = raw.translate(_AR_DIGITS)
    text = text.replace("،", ",").replace("؛", ",").replace(";", ",")
    text = text.replace("\n", ",").replace("\t", ",")
    # فواصل الآلاف مثل 12,000 تُفهم كقيمتين؛ لذلك نطلب عدم استخدامها
    parts = [p.strip() for p in text.split(",") if p.strip() != ""]

    values: list[float] = []
    errors: list[str] = []
    for p in parts:
        cleaned = p.replace(" ", "").replace("\u200f", "").replace("\u200e", "")
        if not re.fullmatch(r"-?\d+(\.\d+)?", cleaned):
            errors.append(f"القيمة «{p}» غير رقمية. اكتب الأرقام مفصولة بفواصل، مثال: 1200,1350,1500")
            continue
        v = float(cleaned)
        if v < 0:
            errors.append(f"القيمة «{p}» سالبة. المبيعات لا تكون سالبة.")
            continue
        values.append(v)

    if not errors:
        if len(values) < 2:
            errors.append("أدخل شهرين على الأقل حتى نحسب النمو.")
        elif len(values) > 12:
            errors.append(f"أدخلت {len(values)} قيمة، والحد الأقصى 12 شهراً.")
    return values, errors


def fmt(v: float) -> str:
    return f"{v:,.0f}" if abs(v - round(v)) < 1e-9 else f"{v:,.2f}"


def growth(cur: float, prev: float) -> float | None:
    if prev == 0:
        return None
    return (cur - prev) / prev * 100


def build_dataframe(values: list[float], names: list[str]) -> pd.DataFrame:
    rows = []
    for i, v in enumerate(values):
        rows.append(
            {
                "الفترة": names[i],
                "المبيعات": v,
                "التغير %": (growth(v, values[i - 1]) if i > 0 else None),
                "الفرق عن المتوسط %": ((v - np.mean(values)) / np.mean(values) * 100) if np.mean(values) else 0.0,
            }
        )
    return pd.DataFrame(rows)


def kpi_card(label: str, value: str, sub: str = "", tone: str = "flat") -> str:
    sub_html = f'<div class="sub {tone}">{sub}</div>' if sub else ""
    return f'<div class="kpi"><div class="label">{label}</div><div class="value">{value}</div>{sub_html}</div>'


def stretch(fn, *args, **kwargs):
    """توافق مع إصدارات Streamlit القديمة والجديدة في عرض العناصر."""
    try:
        return fn(*args, width="stretch", **kwargs)
    except TypeError:
        return fn(*args, use_container_width=True, **kwargs)


def tone_for(pct: float | None, good_when_positive: bool = True) -> str:
    if pct is None:
        return "flat"
    if abs(pct) < 0.05:
        return "flat"
    positive = pct > 0
    return "up" if positive == good_when_positive else "down"


# ----------------------------------------------------------------------------
# الواجهة
# ----------------------------------------------------------------------------

st.markdown(
    """
    <div class="hero">
        <h1>محلل أداء المبيعات الشهري</h1>
        <p>حوّل أرقام مبيعاتك إلى صورة واضحة: مؤشرات، نمو شهري، وتوقّع للأشهر القادمة.</p>
        <span class="pill">الإصدار 2.0</span>
    </div>
    """,
    unsafe_allow_html=True,
)

def load_sample() -> None:
    sample_values = [12000.0, 13500.0, 12800.0, 15600.0, 17200.0, 16800.0]
    st.session_state.raw_sales = "12000,13500,12800,15600,17200,16800"
    st.session_state.result = {"values": sample_values, "target": 0.0, "per_month": True}


if "raw_sales" not in st.session_state:
    st.session_state.raw_sales = "12000,13500,12800,15600,17200,16800"
if "result" not in st.session_state:
    st.session_state.result = None

with st.container(border=True):
    left, right = st.columns([3, 2], gap="large")

    with left:
        raw = st.text_input(
            "مبيعات كل شهر (من يناير)، مفصولة بفواصل",
            key="raw_sales",
            placeholder="مثال: 12000,13500,12800,15600",
            help="أدخل من شهرين إلى 12 قيمة. لا تستخدم فواصل الآلاف، اكتب 12000 وليس 12,000.",
        )

    with right:
        c1, c2 = st.columns(2)
        with c1:
            target = st.number_input("هدف شهري (اختياري)", min_value=0.0, value=0.0, step=1000.0)
        with c2:
            per_month = st.checkbox("إظهار نسبة النمو لكل شهر", value=True)

    b1, b2, _ = st.columns([1, 1, 2])
    with b1:
        analyze = stretch(st.button, "تحليل البيانات", type="primary")
    with b2:
        st.button("تجربة مثال", on_click=load_sample)

values, errors = parse_sales(raw)

if analyze:
    if errors:
        st.session_state.result = None
        for e in errors:
            st.error(e)
    elif target > 0 and target > max(values) * 5:
        st.session_state.result = None
        st.warning("الهدف الشهري يبدو كبيراً جداً مقارنة بالأرقام المدخلة. تأكد من الوحدة (شيكل/دينار/دولار).")
    else:
        st.session_state.result = {"values": values, "target": target, "per_month": per_month}

res = st.session_state.result
if not res:
    st.info("أدخل أرقامك ثم اضغط «تحليل البيانات». يمكنك أيضاً تجربة المثال الجاهز.")
    st.stop()

vals: list[float] = res["values"]
n = len(vals)
names = MONTHS_AR[:n]
df = build_dataframe(vals, names)

total = float(np.sum(vals))
avg = float(np.mean(vals))
best_i = int(np.argmax(vals))
worst_i = int(np.argmin(vals))
overall = growth(vals[-1], vals[0])
monthly_growths = [g for g in (growth(vals[i], vals[i - 1]) for i in range(1, n)) if g is not None]
avg_growth = float(np.mean(monthly_growths)) if monthly_growths else 0.0
cv = float(np.std(vals, ddof=1) / avg * 100) if avg and n > 1 else 0.0

# ---------------------------------------------------------------------------
# مؤشرات الأداء
# ---------------------------------------------------------------------------
tone_overall = tone_for(overall)
arrow = "▲" if (overall or 0) > 0.05 else ("▼" if (overall or 0) < -0.05 else "•")
overall_txt = "—" if overall is None else f"{arrow} {abs(overall):.1f}%"

st.markdown(
    '<div class="kpi-grid">'
    + kpi_card("إجمالي المبيعات", fmt(total), f"{n} أشهر", "flat")
    + kpi_card("متوسط الشهر", fmt(avg), "لكل شهر", "flat")
    + kpi_card("أفضل شهر", f"{names[best_i]}", fmt(vals[best_i]), "up")
    + kpi_card("أضعف شهر", f"{names[worst_i]}", fmt(vals[worst_i]), "down")
    + kpi_card("النمو الكلي", f"{overall:.1f}%" if overall is not None else "—",
               f"من {names[0]} إلى {names[-1]}", tone_overall)
    + kpi_card("متوسط النمو الشهري", f"{avg_growth:.1f}%",
               "أداء مستقر" if cv < 10 else ("تذبذب معتدل" if cv < 25 else "تذبذب مرتفع"),
               tone_for(avg_growth))
    + "</div>",
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# الرسم البياني
# ---------------------------------------------------------------------------
st.markdown('<div class="section-title">المبيعات شهراً بشهر</div>', unsafe_allow_html=True)

base = alt.Chart(df).encode(
    x=alt.X("الفترة:N", sort=names, title=None, axis=alt.Axis(labelAngle=0, labelFontSize=13)),
)
bars = base.mark_bar(cornerRadiusTopLeft=7, cornerRadiusTopRight=7).encode(
    y=alt.Y("المبيعات:Q", title=None, axis=alt.Axis(format="~s", grid=True)),
    color=alt.condition(
        alt.datum["المبيعات"] == max(vals),
        alt.value("#0e7490"),
        alt.value("#7cc7d6"),
    ),
    tooltip=[
        alt.Tooltip("الفترة:N", title="الشهر"),
        alt.Tooltip("المبيعات:Q", title="المبيعات", format=",.0f"),
        alt.Tooltip("التغير %:Q", title="التغير %", format=".1f"),
    ],
)
labels = base.mark_text(dy=-8, fontSize=11, color="#334155").encode(
    y="المبيعات:Q", text=alt.Text("المبيعات:Q", format=",.0f")
)
avg_line = alt.Chart(pd.DataFrame({"y": [avg]})).mark_rule(
    color="#f59e0b", strokeDash=[6, 4], strokeWidth=1.6
).encode(y="y:Q")
chart = (bars + labels + avg_line).properties(height=330)
st.altair_chart(chart, use_container_width=True)
st.caption(f"الخط المتقطع يمثّل المتوسط الشهري ({fmt(avg)}).")

# ---------------------------------------------------------------------------
# جدول النمو
# ---------------------------------------------------------------------------
if res["per_month"]:
    st.markdown('<div class="section-title">تفصيل النمو الشهري</div>', unsafe_allow_html=True)
    rows_html = []
    for _, r in df.iterrows():
        g = r["التغير %"]
        if pd.isna(g):
            g_html = '<span style="color:#94a3b8">—</span>'
        else:
            cls = "g-up" if g > 0 else ("g-down" if g < 0 else "")
            g_html = f'<span class="{cls}">{g:+.1f}%</span>'
        d = r["الفرق عن المتوسط %"]
        d_cls = "g-up" if d > 0 else ("g-down" if d < 0 else "")
        rows_html.append(
            f'<tr><td>{r["الفترة"]}</td><td class="num">{fmt(r["المبيعات"])}</td>'
            f'<td class="num">{g_html}</td>'
            f'<td class="num"><span class="{d_cls}">{d:+.1f}%</span></td></tr>'
        )
    st.markdown(
        '<table class="tbl"><thead><tr>'
        '<th>الشهر</th><th>المبيعات</th><th>التغير عن الشهر السابق</th><th>الفرق عن المتوسط</th>'
        '</tr></thead><tbody>' + "".join(rows_html) + "</tbody></table>",
        unsafe_allow_html=True,
    )

# ---------------------------------------------------------------------------
# التحليل والتوقّع
# ---------------------------------------------------------------------------
st.markdown('<div class="section-title">قراءة سريعة</div>', unsafe_allow_html=True)

insights: list[str] = []
if overall is not None:
    if overall > 15:
        insights.append(f"<span style='font-weight:700;color:#0f172a'>اتجاه صاعد قوي:</span> مبيعات {names[-1]} أعلى من {names[0]} بنسبة {overall:.1f}%.")
    elif overall > 0:
        insights.append(f"<span style='font-weight:700;color:#0f172a'>نمو هادئ:</span> ارتفاع بنسبة {overall:.1f}% بين أول وآخر شهر.")
    elif overall > -15:
        insights.append(f"<span style='font-weight:700;color:#0f172a'>تراجع محدود:</span> انخفاض بنسبة {abs(overall):.1f}% بين أول وآخر شهر.")
    else:
        insights.append(f"<span style='font-weight:700;color:#0f172a'>تراجع واضح:</span> مبيعات {names[-1]} أقل من {names[0]} بنسبة {abs(overall):.1f}%.")

insights.append(
    f"<span style='font-weight:700;color:#0f172a'>الاستقرار:</span> معامل التذبذب {cv:.1f}% — "
    + ("أداء ثابت ويمكن الاعتماد عليه في التخطيط." if cv < 10
       else "تقلبات معتدلة، يُفضّل متابعة أسباب الصعود والهبوط." if cv < 25
       else "تقلبات عالية، والأرقام الشهرية غير قابلة للتعميم.")
)
insights.append(
    f"<span style='font-weight:700;color:#0f172a'>الفجوة:</span> أفضل شهر ({names[best_i]}) تجاوز أضعف شهر ({names[worst_i]}) بنسبة "
    f"{(vals[best_i] - vals[worst_i]) / vals[worst_i] * 100:.0f}% — " 
    + ("فرق كبير يستحق فهم سببه." if vals[worst_i] and (vals[best_i] - vals[worst_i]) / vals[worst_i] > 0.4
       else "فرق معقول ضمن النطاق الطبيعي.")
)

if res["target"] > 0:
    tgt = res["target"]
    hit = sum(1 for v in vals if v >= tgt)
    insights.append(
        f"<span style='font-weight:700;color:#0f172a'>الهدف:</span> تحقق في {hit} من {n} أشهر "
        f"({'تحقيق كامل' if hit == n else 'يحتاج متابعة'}). متوسط الفجوة عن الهدف "
        f"{fmt(avg - tgt)} شهرياً."
    )

for i in insights:
    st.markdown(f'<div class="insight">{i}</div>', unsafe_allow_html=True)

# التوقّع الخطي
if n >= 3:
    st.markdown('<div class="section-title">توقّع مبدئي للأشهر القادمة</div>', unsafe_allow_html=True)
    x = np.arange(n, dtype=float)
    slope, intercept = np.polyfit(x, np.asarray(vals, dtype=float), 1)
    future_x = np.arange(n, n + 3, dtype=float)
    forecast = slope * future_x + intercept
    forecast = np.clip(forecast, 0, None)

    fnames = []
    for k in range(n, n + 3):
        fnames.append(MONTHS_AR[k % 12] + (" (تقدير)" if k < 12 else ""))

    fcols = st.columns(3)
    for c, nm, fv in zip(fcols, fnames, forecast):
        with c:
            delta = f"{(fv - vals[-1]) / vals[-1] * 100:+.1f}% عن آخر شهر" if vals[-1] else ""
            st.metric(nm, fmt(round(fv)), delta)

    st.caption("التوقّع خطي بسيط بناءً على اتجاه الأشهر السابقة، وليس ضماناً للأداء القادم.")

# ---------------------------------------------------------------------------
# التصدير
# ---------------------------------------------------------------------------
out = df.copy()
out["التغير %"] = out["التغير %"].apply(lambda v: "" if pd.isna(v) else round(v, 2))
buf = StringIO()
out.to_csv(buf, index=False, encoding="utf-8-sig")
st.download_button(
    "تحميل النتائج (CSV)",
    data=buf.getvalue(),
    file_name="sales_analysis.csv",
    mime="text/csv",
)
