const $ = (id) => document.getElementById(id),
  esc = (v) =>
    String(v ?? "").replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";");
let me,
  session,
  last,
  selectedOrder = "",
  epoch = 0;
let noticeTimer;
function clearNotice() {
  clearTimeout(noticeTimer);
  $("notice").hidden = true;
  $("notice").textContent = "";
}
function warn(s) {
  clearNotice();
  $("notice").textContent = s;
  $("notice").hidden = false;
  noticeTimer = setTimeout(clearNotice, 3200);
}
async function api(path, body, snapshot, notify = true) {
  const visit = epoch;
  const headers = { Authorization: me?.token || "" },
    form = body instanceof FormData;
  if (snapshot) headers["X-Policy-Snapshot"] = snapshot;
  if (!form) headers["Content-Type"] = "application/json";
  const res = await fetch("/api/" + path, {
    method: body ? "POST" : "GET",
    headers,
    body: form ? body : JSON.stringify(body),
  });
  const obj = await res.json();
  if (!res.ok) {
    const msg = typeof obj.detail == "string" ? obj.detail : "请检查输入";
    if (notify && visit === epoch) warn(msg);
    throw Error(msg);
  }
  return obj;
}
function reset() {
  clearNotice();
  document.querySelector("dialog.ticket")?.close();
  epoch++;
  session = crypto.randomUUID();
  last = null;
  $("feed").innerHTML =
    '<div class="welcome"><i>✳</i><h2>今天，买家想了解什么？</h2><p>先提问，再按提示补充订单号。点击回答下方的引用，即可核对原文。</p></div>';
  $("source").textContent =
    "回答引用政策后，点击条款查看适用日期、具体条件和例外。";
  $("q").value = "";
  $("send").disabled = false;
  $("send").textContent = "发送 ↑";
}
async function login() {
  if ($("policy-dialog").open) $("policy-dialog").close();
  $("policy-pair").disabled = true;
  reset();
  const e = epoch;
  report = [];
  me = null;
  $("order").innerHTML = $("scope").innerHTML = $("detail").textContent = "";
  $("send").disabled = true;
  $("manage").innerHTML = $("lab").innerHTML = "";
  const data = await api("login/" + $("role").value, {});
  if (e !== epoch) return;
  me = data;
  $("policy-pair").disabled = me.orders.length < 2;
  $("send").disabled = false;
  document
    .querySelectorAll("nav button")
    .forEach((b, i) => (b.hidden = i > 0 && !me.user.ops));
  $("manage").innerHTML = $("lab").innerHTML = "";
  $("scope").innerHTML = me.user.scopes
    .map((s) => {
      const [a, b] = s.split("/");
      return (
        '<option value="' +
        s +
        '">' +
        me.shops[a] +
        " · " +
        me.cats[b] +
        "</option>"
      );
    })
    .join("");
  $("mode").textContent = "●  " + Object.values(me.mode).join("  ·  ");
  orders();
  tab(0);
}
function orders(id = "") {
  $("order").innerHTML =
    '<option value="">暂未关联</option>' +
    me.orders
      .filter((o) => o.shop + "/" + o.cat === $("scope").value)
      .map(
        (o) =>
          '<option value="' +
          o.id +
          '">' +
          o.id +
          " · " +
          o.item +
          " · " +
          o.size +
          "</option>",
      )
      .join("");
  $("order").value = id;
  selectedOrder = $("order").value;
  detail();
}
function detail() {
  const o = me.orders.find((x) => x.id === $("order").value);
  $("detail").textContent = o
    ? "购买 " + o.bought + "  /  签收 " + o.received
    : "可选择订单，或在对话中输入订单号。";
}
function tab(i, trace = "") {
  if (i !== 2) labVisit++;
  ["desk", "manage", "lab"].forEach((x, j) => ($(x).hidden = i !== j));
  document
    .querySelectorAll("nav button")
    .forEach((b, j) => b.classList.toggle("on", i === j));
  $("title").textContent = ["客服问答台", "知识管理台", "检索与评测台"][i];
  if (i === 1) managePage();
  if (i === 2) labPage(trace);
}
function scope() {
  const [shop, cat] = $("scope").value.split("/");
  return { shop, cat, order: $("order").value, session };
}
let citationRequest = 0;
async function source({answer, key}) {
  const e = epoch, turn = ++citationRequest, panel = $("source");
  const active = () => e === epoch && turn === citationRequest;
  panel.textContent = "正在按原回答核对订单和条款…";
  try {
    const path = "answers/" + encodeURIComponent(answer) + "/source/" + encodeURIComponent(key);
    const data = await api(path, undefined, null, false);
    if (!active()) return;
    const p = data.policy;
    const basis = { bought: "购买日", received: "签收日", applied: "申请日" }[p.basis];
    const label = data.order ? data.order + " · " + basis : "一般咨询 · 模拟业务日";
    const changed = data.order !== $("order").value || data.shop + "/" + data.cat !== $("scope").value;
    panel.innerHTML =
      "<b>原回答 · " + esc(label) + " " + esc(data.date) + "</b><br>" +
      esc(me.shops[data.shop]) + " · " + esc(me.cats[data.cat]) +
      (changed ? "<br><strong>与当前接待信息不同，请勿套用。</strong>" : "") +
      "<h3>" + esc(p.title) + "</h3><em>" + esc(p.id) + "</em> " + esc(p.source) +
      "<mark>" + esc(p.body) + "</mark>按" + basis + "适用<br>" +
      esc(p.start) + " 至 " + (p.end ? esc(p.end) + " 前" : "长期有效") +
      (p.parts ? "<details><summary>逐行或逐页核对</summary>" +
        p.parts.map(([pos, text]) => "<p><em>" + esc(pos) + "</em> " + esc(text) + "</p>").join("") + "</details>" : "");
  } catch (error) {
    if (!active()) return;
    panel.textContent = error.message || "未能核对条款，请重新提问。";
  }
  panel.scrollIntoView({ block: "nearest", behavior: "smooth" });
}
function bubble(html, mine = false) {
  $("feed").insertAdjacentHTML(
    "beforeend",
    '<div class="bubble ' + (mine ? "mine" : "") + '">' + html + "</div>",
  );
  $("feed").scrollTop = $("feed").scrollHeight;
  return $("feed").lastElementChild;
}
function returnWindow(w) {
  if (!w) return "";
  const status = w.remaining === 0 ? "今天截止" :
    w.remaining < 0 ? `已超期 ${-w.remaining} 天` : `距截止 ${w.remaining} 天`;
  return `<section class="window${w.remaining < 0 ? " late" : ""}" aria-label="退货期限核算">
    <div><strong>退货期限 · ${esc(w.days)} 天</strong><b>${esc(status)}</b></div>
    <ol>${[["订单签收",w.received],["模拟今日",w.as_of],["截止日（含）",w.deadline]]
      .map(([title,day]) => `<li>${title}<time>${esc(day)}</time></li>`).join("")}</ol>
    <span>仅核算时间，商品状态仍须符合下方条款。</span>
  </section>`;
}
function relatedLookup(r) {
  const note = r.route === "订单" ? "模拟订单记录 · 不预测完成时间" : "通用时效 · 不代表本单进度";
  return `<div class="related-lookup"><span>${note}</span>
    <button type="button" data-choice="${esc(r.related.query)}">${esc(r.related.label)} →</button></div>`;
}
function clearChoices() {
  $("feed").querySelectorAll(".choices, .tracking-next, .related-lookup").forEach(el => el.remove());
}
async function send(q, preserveDraft = false) {
  if (!q.trim() || $("send").disabled) return;
  const e = epoch;
  clearNotice();
  citationRequest++;
  $("source").textContent = "点击回答中的条款查看原文。";
  document.querySelector(".welcome")?.remove();
  $("send").disabled = true;
  clearChoices();
  if (!preserveDraft) $("q").value = "";
  const pending = bubble("正在核对问题…", true);
  $("send").textContent = "核对中…";
  try {
    const r = await api("ask", { q, ...scope() });
    if (e !== epoch) return;
    pending.textContent = r.masked_input ?? q;
    if (r.masked_input) {
      const note = document.createElement("small");
      note.textContent = "※ 已隐藏识别出的联系方式";
      pending.append(note);
    }
    last = r.trace;
    const o = me.orders.find((x) => x.id === r.order);
    if (o) {
      $("scope").value = o.shop + "/" + o.cat;
      orders(o.id);
    } else if (!r.order && $("order").value) {
      orders("");
    }
    citationRequest++;
    $("source").textContent = "点击回答中的条款查看原文。";
    bubble(
      "<em>" +
        r.route +
        "</em> " +
        esc(r.order) +
        "<p>" +
        esc(r.text) +
        "</p>" +
        esc(r.reason) +
        (r.choices?.length ? '<div class="choices">' +
          r.choices.map(c => '<button type="button" data-choice="' + esc(c) + '">' +
            esc(c) + (r.choice_topics?.[c] ? ' · ' + esc(r.choice_topics[c]) : '') + '</button>').join("") + '</div>' : "") +
        (r.next_query ? '<div class="tracking-next"><button type="button" data-choice="' +
          esc(r.next_query) + '">'
          + (r.next_kind === "policy" ? "继续问 · " : "继续查") + esc(r.next_query) + ' →</button></div>' : "") +
        (r.related ? relatedLookup(r) : "") +
        returnWindow(r.return_window) +
        r.refs
          .map(
            (p) =>
              '<button class="ref" data-answer="' + esc(r.id) + '" data-key="' +
              esc(p.id) +
              '">§ ' +
              esc(p.title) +
              " · v" +
              p.version +
              " ↗</button>",
          )
          .join("") +
        (r.handoff
          ? "<details><summary>转人工摘要</summary><p>已知订单　" + esc(r.order || "尚未提供") +
            "<br>适用范围　" + esc(me.shops[r.handoff.known.shop]) + " · " + esc(me.cats[r.handoff.known.cat]) +
            "<br>商品规格　" + esc(r.handoff.known.size || "待确认") +
            "<br>签收日期　" + esc(r.handoff.known.received || "待确认") +
            "<br>可见条款　" + esc(r.handoff.candidates.join("、") || "暂无") +
            "<br>待核实　" + esc(r.handoff.check) + "</p></details>" +
            '<button type="button" data-handoff="' + esc(r.id) + '">核对并生成交接单</button>'
          : "") +
        (r.trace ? "<small>" + r.trace.ms["总计"] + " ms</small>" : ""),
    );
  } catch (err) {
    if (e === epoch) {
      pending.textContent = "本次提问未完成";
      bubble(esc(err.message || "请求失败，请稍后重试"));
    }
  } finally {
    if (e === epoch) {
      $("send").disabled = false;
      $("send").textContent = "发送 ↑";
    }
  }
}
async function handoff(button) {
  const visit = epoch, key = button.dataset.handoff;
  button.disabled = true;
  try {
    const read = () => api("handoff/" + encodeURIComponent(key));
    const ticket = await read();
    if (visit !== epoch || !button.isConnected) return;
    const panel = document.createElement("dialog");
    panel.className = "ticket";
    panel.setAttribute("aria-label", "人工交接单");
    panel.innerHTML = `<div class="row"><h2>人工交接单</h2><button type="button" data-close>关闭</button></div>
      <p>仅含必要订单信息和待核实事项，未附买家原话。</p>
      <pre tabindex="0"></pre>
      <button type="button" data-copy>再次核对并复制</button>
      <small role="status">仅复制到本机，不会发送给他人。</small>`;
    const text = panel.querySelector("pre"), copy = panel.querySelector("[data-copy]");
    const notice = panel.querySelector("small");
    text.textContent = ticket.text;
    panel.querySelector("[data-close]").onclick = () => panel.close();
    panel.onclose = () => panel.remove();
    copy.onclick = async () => {
      copy.disabled = true;
      try {
        const checked = await read();
        if (!panel.open || visit !== epoch) return;
        if (checked.text !== ticket.text) throw Error("信息已变化，请重新提问");
        try {
          await navigator.clipboard.writeText(checked.text);
          notice.textContent = "已复制交接单，请在转交前复核。";
        } catch {
          const range = document.createRange();
          range.selectNodeContents(text);
          const selection = window.getSelection();
          selection.removeAllRanges();
          selection.addRange(range);
          notice.textContent = "浏览器未允许复制，已选中内容，请手动复制。";
        }
      } catch (error) {
        text.textContent = "";
        copy.hidden = true;
        notice.textContent = error.message || "核对失败，请重新提问";
      } finally {
        copy.disabled = false;
      }
    };
    document.body.append(panel);
    panel.showModal();
  } catch (error) {
    if (visit === epoch) warn(error.message || "生成失败，请重新提问");
  } finally {
    button.disabled = false;
  }
}
$("feed").onclick = (e) => {
  if (e.target.dataset.handoff) return handoff(e.target);
  if (e.target.dataset.choice) return send(e.target.dataset.choice, true);
  if (e.target.dataset.key) source(e.target.dataset);
};
$("compose").onsubmit = (e) => {
  e.preventDefault();
  send($("q").value);
};
$("q").onkeydown = (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    send($("q").value);
  }
};
for (const s of [
  "这单拆封了还能退吗？",
  "退货运费谁承担",
  "我的退款到账了吗？",
]) {
  const b = document.createElement("button");
  b.textContent = s;
  b.onclick = () => send(s);
  $("prompts").append(b);
}
$("role").onchange = login;
function clearSelection(keepQuestion = false) {
  clearNotice();
  // Preserve an unanswered request only when attaching its first order.
  // A delayed answer for a previous selection must not seed this session.
  if (!keepQuestion || $("send").disabled) session = crypto.randomUUID();
  clearChoices();
  epoch++;
  last = null;
  $("send").disabled = false;
  $("send").textContent = "发送 ↑";
  $("source").textContent = "接待信息已变化，请重新查询适用条款。";
}
$("scope").onchange = () => { clearSelection(); orders(); };
$("order").onchange = () => {
  const next = $("order").value;
  clearSelection(!selectedOrder && !!next);
  selectedOrder = next;
  detail();
};
window.addEventListener("DOMContentLoaded", login);

let pairRequest = 0;
const pairDialog = $("policy-dialog");
const pairLabels = {
  same_policy: "适用同一条款，分别核对订单日期",
  same_text: "条款编号不同，正文相同",
  different: "两笔订单适用的正文不同",
  incomplete: "有条款需要人工核实，暂不比较正文",
};
function pairSide(side) {
  const o = side.order;
  const heading = `<h3>${esc(o.id)} · ${esc(me.shops[o.shop])}</h3>
    <div class="muted">${esc(o.item)} · ${esc(o.size)}</div>`;
  if (side.state !== "ok") {
    const reason = {missing:"缺少适用条款", conflict:"同时匹配多个条款", blocked:"文档内容需复核"};
    return `<article>${heading}<p class="pair-alert">${reason[side.state]}，请转交专员。</p></article>`;
  }
  const p = side.policy;
  const basis = {bought:"购买日",received:"签收日",applied:"申请日"}[p.basis];
  return `<article>${heading}
    <div class="pair-meta">依据${basis}　${esc(side.basis_date)}</div>
    <em>${esc(p.id)}</em>　<b>${esc(p.title)}</b>
    <p class="pair-body">${side.parts.map(part => part.changed ?
      "<mark>" + esc(part.text) + "</mark>" : esc(part.text)).join("")}</p>
    ${returnWindow(side.return_window)}
    <small>生效于 ${esc(p.start)}${p.end ? " · " + esc(p.end) + " 起失效" : ""}</small>
    <small>${esc(p.source)}</small>
  </article>`;
}
function deadlineDifference(result) {
  const delta = result.deadline_difference;
  if (!delta) return "";
  const [first, second] = result.sides.map(side => esc(side.order.id));
  const gap = (n, later, earlier, equal) =>
    n === 0 ? equal : (n > 0 ? later : earlier) + " " + Math.abs(n) + " 天";
  const dateGap = n => gap(n, "晚", "早", "同一天");
  return `<section class="deadline-gap">
    <strong>${first} 与 ${second} 相比</strong>
    <div><span>签收日</span><b>${dateGap(delta.received_days)}</b></div>
    <div><span>退货期限</span><b>${gap(delta.term_days, "长", "短", "相同")}</b></div>
    <div><span>截止日</span><b>${dateGap(delta.deadline_days)}</b></div>
    <small>签收日加上各自的退货期限得到截止日。能否退货还需核实商品状态。</small>
  </section>`;
}
async function loadPair() {
  const ticket = ++pairRequest;
  const target = $("pair-result");
  const left = $("pair-left").value, right = $("pair-right").value;
  if (left === right) {
    target.textContent = "请选择两笔不同的订单。";
    return;
  }
  target.textContent = "正在核对条款…";
  try {
    const query = new URLSearchParams({left,right,topic:$("pair-topic").value});
    const result = await api("order-policies?" + query);
    if (ticket !== pairRequest || !pairDialog.open) return;
    target.innerHTML = `<p><b>${esc(result.title)}　·　${pairLabels[result.comparison]}</b></p>
      ${deadlineDifference(result)}
      <div class="pair-grid">${result.sides.map(pairSide).join("")}</div>`;
  } catch (error) {
    if (ticket === pairRequest) target.textContent = error.message;
  }
}
$("policy-pair").onclick = () => {
  const list = me.orders.map(o => `<option value="${esc(o.id)}">${esc(o.id)} · ${esc(me.shops[o.shop])} · ${esc(o.size)}</option>`).join("");
  $("pair-left").innerHTML = $("pair-right").innerHTML = list;
  const current = me.orders.find(o => o.id === $("order").value) || me.orders[0];
  $("pair-left").value = current.id;
  const other = me.orders.filter(o => o.id !== current.id);
  $("pair-right").value = (other.find(o => o.cat === current.cat) || other[0]).id;
  $("pair-topic").innerHTML = Object.entries(me.topics).map(([key,label]) =>
    `<option value="${esc(key)}">${esc(label)}</option>`).join("");
  pairDialog.showModal();
  loadPair();
};
for (const key of ["left","right","topic"]) $("pair-" + key).onchange = loadPair;
$("pair-update").onclick = loadPair;
$("pair-close").onclick = () => pairDialog.close();
pairDialog.onclose = () => {
  if (pairDialog.open) return;
  pairRequest++;
  for (const key of ["left","right","topic","result"]) $("pair-" + key).replaceChildren();
};
