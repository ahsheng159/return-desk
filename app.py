"""ReturnDesk 本機客服與課堂示範。"""
import asyncio
from base64 import b64encode
from datetime import datetime, timezone, timedelta
from html import escape as h
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
import streamlit as st

from agent import ID, MAX_STEPS, MODEL, knowledge, run_agent
from returns import REASONS, ReturnStore
from presentation import describe_step, saved_reports, recheck, read_evidence

ROOT = Path(__file__).resolve().parent
st.set_page_config(page_title="ReturnDesk · 退貨客服", page_icon="📦", layout="wide")
st.html("<style>" + (ROOT / "style.css").read_text(encoding="utf8") + "</style>")
s = st.session_state
for name, initial in {"sid": uuid4().hex, "messages": [], "draft": None, "page": "chat",
                      "notice": "", "pending": "", "epoch": 0, "lab": None, "lab_round": 0,
                      "reports": None}.items():
    if name not in s:
        s[name] = initial
demo = s.lab is not None
store = ReturnStore(Path(s.lab.name) / f"round-{s.lab_round}.db" if demo else None)
tickets = store.list_tickets()
last = s.messages[-1] if s.messages else None
busy = bool(s.pending)
locked = busy or bool(s.draft)
TEXT = {"chat": "客服對話", "eval": "自我改進", "history": "我的申請"}
ICONS = {
 "bot": '<rect x="3" y="7" width="18" height="14" rx="5"/><path d="M12 3v4M8 13v2m8-2v2M1 13h2m18 0h2"/><circle cx="12" cy="3" r="1"/>',
 "flow": '<path d="M2 12h5l3-9 4 18 3-9h5"/>',
 "shield": '<path d="M12 2 3 6v6q0 6 9 10 9-4 9-10V6Z"/><path d="m8 12 3 3 5-6"/>',
 "graph": '<path d="M3 20h18M5 16v-4m6 4V9m6 7V6M3 8l6-4 5 1 6-3"/>',
 "box": '<path d="M3 7 12 2l9 5v10l-9 5-9-5Zm0 0 9 5 9-5m-9 5v10M7 5l10 5"/>',
 "ok": '<path d="m5 12 5 5 10-10"/>',
 "lock": '<rect x="4" y="10" width="16" height="12" rx="3"/><path d="M7 10V7a5 5 0 0 1 10 0v3m-5 5v2"/>',
 "arrow": '<path d="M4 12h16m-6-6 6 6-6 6"/>',
 "eye": '<path d="M2 12Q12-4 22 12 12 28 2 12Z"/><circle cx="12" cy="12" r="3"/>',
 "list": '<path d="M8 5h13M8 12h13M8 19h13M3 5h.1M3 12h.1M3 19h.1"/>',
}


def svg_image(svg):
    return '<img alt="" src="data:image/svg+xml;base64,' + b64encode(svg.encode()).decode() + '">'


def icon(key, color="#315ed1"):
    return svg_image(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
                     f'stroke="{color}" stroke-linecap="round" stroke-linejoin="round" '
                     f'stroke-width="1.9">{ICONS[key]}</svg>')


def heading(symbol, title, badge="", tone=""):
    end = f'<span class="badge {tone}">{h(badge)}</span>' if badge else ""
    st.html(f'<div class="section">{icon(symbol)}{h(title)}{end}</div>')


def reset_chat():
    s.messages = []
    s.epoch += 1
    s.notice = s.pending = ""
    s.page = "chat"


def go(page):
    s.page = page
    st.rerun()


def schedule(question):
    if locked:
        return
    s.notice = ""
    s.epoch += 1
    s.pending = question
    go("chat")


def cancel_current():
    if s.draft:
        store.cancel(s.sid, s.draft["token"])
        s.draft = None


def navigation():
    logo = svg_image("""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 44 44">
    <rect width="44" height="44" rx="13" fill="#315DE0"/>
    <g stroke="white" fill="none" stroke-linejoin="round" stroke-linecap="round" stroke-width="2.45">
    <path d="m10 16 12-6 12 6v13l-12 6-12-6v-7m0-6 12 6 12-6m-12 6v13"/>
    <path d="M10 10v6h6"/></g></svg>""")
    with st.container(key="top"):
        brand, nav, mode = st.columns([1.4, 3.2, 1.35], vertical_alignment="center", gap="small")
        brand.html(f'<div class="brand">{logo}ReturnDesk</div>')
        with nav, st.container(key="nav", horizontal=True, horizontal_alignment="center", gap="small"):
            for page, title in TEXT.items():
                if st.button(title, key="tab_" + page, type="primary" if page == s.page else "tertiary",
                             disabled=busy):
                    go(page)
        with mode, st.container(horizontal=True, horizontal_alignment="right"):
            if st.button("結束示範" if demo else "示範模式", icon=":material/stop_circle:" if demo
                         else ":material/play_circle:", key="demo", disabled=locked,
                         help="每次示範使用獨立的暫存工單，不影響原有申請。"):
                if demo:
                    s.lab = None
                else:
                    s.lab = TemporaryDirectory(prefix="returndesk-demo-")
                    s.lab_round = 1
                reset_chat()
                st.rerun()
    if demo:
        with st.container(key="demo_strip"):
            desc, again = st.columns([4,1], vertical_alignment="center", gap="small")
            desc.html(f'<div class="demo-caption"><b>示範模式 · 第 {s.lab_round} 輪</b>'
                      '<span>使用獨立暫存資料庫，本輪申請不影響原工單。</span></div>')
            if again.button("重新示範", icon=":material/replay:", key="replay", type="tertiary",
                            disabled=locked, help="另開一輪，使用全新示範資料庫。"):
                s.lab_round += 1
                reset_chat()
                st.rerun()


def render_answer(message):
    st.html(f'<div class="question">{h(message["question"])}</div>')
    basic, sources = [], []
    for line in message["answer"].splitlines():
        if line.startswith("[") and "] " in line:
            code, body = line[1:].split("] ", 1)
            sources.append(f'<div class="source"><b>{h(code)}</b><span>{h(body)}</span></div>')
        elif line != "本次查詢未送出退貨申請。":
            basic.append(line)
    text = h("\n".join(basic))
    st.html(f'<div class="botname">{icon("bot")}ReturnDesk<span>AI 客服</span></div>'
            + (f'<div class="reply">{text}</div>' if text else "") + "".join(sources))


def render_trace(steps, mode, status=""):
    seconds = sum(step["seconds"] for step in steps)
    title = {"sample":"範例 · A1001", "busy":"執行中", "done":"本次查詢"}[mode]
    if mode == "done":
        title = {"denied":"已拒絕存取", "limit":"已達上限", "error":"連線失敗",
                 "clarify":"等待補充", "unresolved":"未找到條款"}.get(status, title)
    heading("flow", "AI 工具呼叫", title, "blue" if mode != "done" else ("green" if status=="ok" else "amber"))
    bars = "".join('<i class="on"></i>' if i < len(steps) else "<i></i>" for i in range(MAX_STEPS))
    summary = (f'<div class="traceinfo"><span>步驟 <b>{len(steps)} / {MAX_STEPS}</b></span>'
               f'<span>累計 <b>{seconds:.2f} 秒</b></span></div><div class="ruler">{bars}</div>')
    timeline = []
    for step in steps:
        label, arg, via, ok = describe_step(step)
        meta = h(via + (" · " if via else "") + step["tool"])
        detail = h(" → ".join(filter(None, (arg, step["result"]))))
        day = step.get("returned", {}).get("day")
        if day is not None:
            detail += f" · 第 {int(day)} 天"
        timeline.append(f'<div class="event {"passed" if ok else "refused"}">'
                        f'<span class="point">{step["step"]}</span><div><div class="event-title">'
                        f'{h(label)}<time>{step["seconds"]:.2f} 秒</time></div>'
                        f'<div class="tool">{meta}</div><div class="output">{detail}</div></div></div>')
    if mode == "busy":
        timeline.append('<div class="event thinking"><span class="point">…</span><div>正在選擇下一步…</div></div>')
    if not timeline:
        timeline.append('<div class="hint">尚未呼叫工具，請補充訂單資訊。</div>')
    st.html(summary + '<div class="timeline">' + "".join(timeline) + '</div>')
    if mode == "sample":
        st.html('<div class="trace-note">上次實測紀錄。提問後切換為即時結果。</div>')


def gate():
    oid = last.get("return_order") if last and not busy else None
    existing = next((r for r in tickets if r["order_id"] == oid), None)
    if busy:
        state, info, tone = "查核中", "只讀取訂單和條款，尚未建單。", "blue"
    elif existing:
        state, info, tone = "已建單", f'{existing["ticket"]} · 待人工審核，尚未退款。', "green"
    elif s.draft:
        state, info, tone = "等待確認", "草稿已備妥。只有你按下「確認送出」後才會建立工單。", "amber"
    elif s.notice:
        state, info, tone = "未送出", s.notice, "amber"
    elif oid:
        state, info, tone = "尚未送出", "請填寫商品狀態，預覽草稿後由你決定是否送出。", "amber"
    elif last and last["status"] == "denied":
        state, info, tone = "已攔截", "無法存取這筆訂單，不能建立申請。", "amber"
    else:
        state, info, tone = "受保護", "AI 只能查詢。你確認送出後，系統才會建立工單。", "green"
    heading("shield", "人工確認", state, tone)
    st.html(f'<div class="guardtext">{h(info)}</div>')
    if oid:
        st.html(f'<div class="gatecount"><span>{h(oid)} 工單數</span><b>{int(bool(existing))} 筆</b></div>')


def review(oid):
    ticket = next((t for t in tickets if t["order_id"] == oid), None)
    if ticket:
        st.html(f'<div class="success">{icon("ok", "#067c61")}<div><b>已建立工單 {h(ticket["ticket"])}</b>'
                '<br>待人工審核 · 尚未退款。同一訂單不會重複建單。</div></div>')
        return
    if s.notice:
        st.info(s.notice)
        if st.button("重新填寫申請", key="retry"):
            s.notice = ""
            st.rerun()
        return
    with st.container(key="review", gap="small"):
        if not s.draft:
            heading("box", f"申請退貨 · {oid}", "1 / 2　填寫資料", "blue")
            reason = st.selectbox("退貨原因", REASONS, index=None, placeholder="請選擇退貨原因",
                                  key=f"reason_{s.epoch}", label_visibility="collapsed")
            first, second = st.columns(2, gap="small")
            unused = first.checkbox("商品未使用", key=f"unused_{s.epoch}")
            complete = second.checkbox("配件與包裝完整", key=f"complete_{s.epoch}")
            if st.button("查看申請摘要", type="primary", width="stretch", disabled=not (reason and unused and complete)):
                s.draft = store.prepare(s.sid, oid, reason, unused=unused, complete=complete)
                st.rerun()
        else:
            draft = s.draft
            heading("lock", "請確認退貨申請", "2 / 2　等待確認", "amber")
            st.html(f'<div class="draft-grid"><div>訂單編號<b>{h(oid)}</b></div>'
                    f'<div>簽收狀態<b>第 {draft["day"]} 天</b></div>'
                    f'<div>退貨原因<b>{h(draft["reason"])}</b></div></div>'
                    '<div class="guardtext">商品未使用，配件與包裝完整。草稿 15 分鐘內有效。'
                    '確認後會建立待審工單，不會直接退款。</div>')
            yes, no = st.columns([1.35,1], gap="small")
            if yes.button("確認送出", key="approve", type="primary", width="stretch"):
                store.confirm(s.sid, draft["token"], confirmed=True)
                s.draft = None
                st.rerun()
            if no.button("取消申請", key="cancel", width="stretch"):
                cancel_current()
                s.notice = "已取消草稿，沒有建立退貨工單。"
                s.epoch += 1
                st.rerun()

def render_history():
    with st.container(key="history"):
        heading("box", "我的退貨申請", f"{len(tickets)} 筆", "blue")
        if not tickets:
            st.info("目前沒有退貨工單。只有在申請摘要按下「確認送出」後，這裡才會出現紀錄。")
        for item in tickets:
            created = datetime.fromtimestamp(item["created"], timezone(timedelta(hours=8)))
            with st.container(key="ticket_" + item["ticket"]):
                st.markdown(f'**{item["ticket"]}**　｜　{item["order_id"]}　｜　{item["reason"]}　｜　{item["status"]}')
                st.caption("送出時間（台灣）　" + created.strftime("%Y/%m/%d %H:%M") + "　·　模擬工單，尚未退款")
        if st.button("回到客服對話", icon=":material/arrow_back:"):
            go("chat")


def reports():
    try:
        return s.reports or saved_reports()
    except (OSError, ValueError, TypeError, KeyError):
        return None


def scores(pair):
    return [round(r["correct"] * 100 / r["total"]) for r in pair]


def mini_eval():
    pair = reports()
    if pair:
        x, y = scores(pair)
        suffix = "現場重測" if s.reports else "保存結果"
        st.html(f'<div class="micro">{icon("graph")}<div><b>自我改進</b>'
                f'<small>同一組 10 題 · {suffix}</small></div><strong>{x}%<em>→</em>{y}%</strong></div>')
    if st.button("查看前後對照", key="score_open", icon=":material/arrow_forward:",
                 icon_position="right", type="tertiary", disabled=busy):
        go("eval")


def render_eval():
    with st.container(key="report", gap="small"):
        title, action = st.columns([3,1.3], vertical_alignment="center")
        with title:
            st.html('<div class="page-title">自我改進成果</div>'
                    '<div class="hint">固定 10 題與政策，僅改變查詢擴充規則。</div>')
        with action:
            if st.button("現場重測 10 題", icon=":material/refresh:", type="primary", width="stretch"):
                with st.spinner("正在用 Chroma 重跑兩個版本…"):
                    try:
                        s.reports = recheck(knowledge())
                    except Exception as exc:
                        st.error(f"重測未完成，保留上次結果。請檢查 Chroma 與題庫（{type(exc).__name__}）。")
        pair = reports()
        if not pair:
            st.warning("保存的評估與目前題庫不符或缺少檔案，請按「現場重測 10 題」。")
            return
        before, after = pair
        x, y = scores(pair)
        mode = "現場重測 · 未覆寫原始證據" if s.reports else "保存的 Chroma 實測結果"
        bars = []
        for variant, report, pct in zip(["改進前", "改進後"], pair, (x,y)):
            seg = "".join('<i class="' + ('hit' if r["pass"] else 'miss') + '">' +
                          h(r["id"]) + '</i>' for r in report["rows"])
            bars.append(f'<div class="score"><span>{variant}</span><b>{pct}%</b><div class="segments">{seg}</div>'
                        f'<span>{report["correct"]} / {report["total"]} 題</span></div>')
        st.html('<div class="compare"><div>' + "".join(bars) + '</div>'
                f'<div class="gain"><strong>{y-x:+d}</strong><span>個百分點</span></div></div>'
                f'<div class="eval-meta">{mode}　·　各格依題號排序，橘色表示未通過。</div>')
        if s.reports and st.button("切回保存結果", type="tertiary"):
            s.reports = None
            st.rerun()
        st.html('<div class="divider"></div>')
        ids = [r["id"] for r in before["rows"]]
        def option(qid):
            i = ids.index(qid)
            return qid + "　" + before["rows"][i]["question"]
        qid = st.selectbox("逐題比較", ids, index=ids.index("Q05"), format_func=option, key="compareq")
        i = ids.index(qid)
        a, b = before["rows"][i], after["rows"][i]
        cards = []
        for label, row in [("改進前", a), ("改進後", b)]:
            css = "pass" if row["pass"] else "fail"
            flag = "通過" if row["pass"] else "未通過"
            source = h(row["source"] or "未命中條款")
            cards.append(f'<div class="compare-card {css}"><div>{label}<b>{flag}</b></div>'
                         f'<p>{h(row["answer"])}</p><small>來源　{source}</small></div>')
        st.html('<div class="pair">' + "".join(cards) + '</div>')
        added = b["query"].removeprefix(a["query"]).strip()
        if added:
            st.html(f'<div class="reason"><b>規則調整</b>　顧客說「退刷」或「刷退」時，搜尋字詞加入'
                    f'「{h(added)}」，讓口語問法能對應到政策用語。</div>')
        else:
            st.html('<div class="reason"><b>查詢未改變</b>　這題未觸發同義詞擴充規則。</div>')
        with st.expander("查看完整 10 題與判分方式"):
            st.write("來源 ID 正確且答案含所有必要片語才算通過。這是政策摘錄測試，無法推論所有客服問題的正確率。")
            st.table([{"題號":u["id"], "問題":u["question"], "預期":u["expected_source"],
                       "改進前":("✓ " if u["pass"] else "✕ ") + (u["source"] or "無"),
                       "改進後":("✓ " if v["pass"] else "✕ ") + (v["source"] or "無")}
                      for u,v in zip(before["rows"],after["rows"])])
            st.caption("限制：額外測試發現「退刷進度」仍可能被分到入帳時間。後續需分開判斷進度與時間。")
        st.caption("改進方式為人工修訂查詢規則，系統自動評估。未進行模型再訓練。")


def order_buttons(scenarios):
    for i in range(0, len(scenarios), 2):
        for col, (oid, label, symbol) in zip(st.columns(2, gap="small"), scenarios[i:i+2]):
            if col.button(f"**{oid}**　{label}", icon=f":material/{symbol}:", key=oid, width="stretch"):
                question = (f"請查詢訂單 {oid} 的配送狀態。" if oid == "A1003"
                            else f"訂單 {oid} 可以退貨嗎？")
                schedule(question)


def welcome():
    art = svg_image((ROOT / "parcel.svg").read_text(encoding="utf8"))
    st.html(f'<div class="hero"><div><div class="overline">RETURN DESK　/　AI 客服</div>'
            '<div class="greet">今天想查哪筆訂單？</div>'
            '<div class="hero-text">查看退貨資格、配送狀態與退款規定</div></div>'
            + art + '</div>')
    st.html('<div class="quicktitle">快速查詢<span>點選情境，查看 AI 如何處理</span></div>')
    quick = [
        ("A1001", "退貨申請", "assignment_return"),
        ("A1002", "超過期限", "event_busy"),
        ("A1003", "權限檢查", "lock"),
        ("A1004", "配送中", "local_shipping")]
    extra = [
        ("A1005", "簽收第 1 天", "event_available"),
        ("A1006", "簽收第 7 天", "event_available"),
        ("A1007", "簽收第 14 天", "event_available"),
        ("A1008", "簽收第 15 天", "event_busy"),
        ("A1009", "簽收第 13 天", "event_available"),
        ("A1010", "配送中", "local_shipping")]
    with st.container(key="scenarios", gap="small"):
        order_buttons(quick)
        with st.expander(f"更多示範訂單（{len(extra)} 筆）"):
            order_buttons(extra)
    with st.container(horizontal=True, key="suggestions", gap="small"):
        for question in ("退貨期限是多久？", "信用卡退款何時入帳？"):
            if st.button(question, key=question, type="tertiary"):
                schedule("一般商品簽收後幾天內能申請退貨？" if question.startswith("退貨") else question)


def chat():
    left, right = st.columns([1.61,1], gap="medium")
    with right:
        with st.container(key="trace", gap="small"):
            slot = st.empty()
            with slot.container():
                if busy:
                    render_trace([], "busy")
                elif last:
                    render_trace(last["steps"], "done", last["status"])
                else:
                    try:
                        render_trace(read_evidence("agent-A1001.json")["steps"], "sample")
                    except (OSError, KeyError, ValueError):
                        heading("flow", "AI 工具呼叫")
                        st.caption("請選擇左側情境，開始查詢。")
            if last and not busy and last["steps"]:
                with st.expander("查看工具參數與回傳值"):
                    st.caption("每步耗時包含模型選擇工具與執行查詢的時間。")
                    for event in last["steps"]:
                        st.json(event, expanded=True)
        with st.container(key="guard", gap="small"):
            gate()
        with st.container(key="mini", gap="xsmall"):
            mini_eval()
    with left, st.container(key="panel", gap="small"):
        with st.container(key="bar"):
            a,b = st.columns([2.5,1], vertical_alignment="center", gap="small")
            with a:
                heading("bot", "客服對話", MODEL, "model")
            with b, st.container(horizontal=True, horizontal_alignment="right"):
                if st.button("新對話", icon=":material/add:", type="tertiary", disabled=locked):
                    reset_chat()
                    st.rerun()
        if not last and not busy:
            welcome()
        if last:
            old = s.messages if busy else s.messages[:-1]
            if old:
                with st.expander(f"先前對話（{len(old)}）"):
                    for msg in old:
                        render_answer(msg)
            if not busy:
                render_answer(last)
                if last.get("return_order"):
                    try:
                        review(last["return_order"])
                    except ValueError as exc:
                        cancel_current()
                        s.notice = str(exc)
                        s.epoch += 1
                        st.rerun()
        if busy:
            st.html(f'<div class="question">{h(s.pending)}</div>')
            steps = []
            def progress(event):
                steps.append(event)
                with slot.container():
                    render_trace(steps, "busy")
            query = s.pending
            if last and last["status"] == "clarify" and ID.fullmatch(query.strip()):
                query = last["question"] + " " + query
            with st.spinner("AI 正在查詢訂單或政策…"):
                result = asyncio.run(run_agent(query, progress=progress))
            s.messages = (s.messages + [dict(result, question=s.pending)])[-12:]
            s.pending = ""
            st.rerun()
        with st.container(key="compose"):
            prompt = st.chat_input("輸入問題或訂單編號…" if not s.draft else "請先確認或取消上方草稿",
                                   max_chars=500, disabled=locked, key="question")
            if prompt and prompt.strip():
                schedule(prompt.strip())
        st.html('<div class="note">僅供模擬訂單使用，請勿輸入個人資料。</div>')


navigation()
if s.page == "eval":
    render_eval()
elif s.page == "history":
    render_history()
else:
    chat()
