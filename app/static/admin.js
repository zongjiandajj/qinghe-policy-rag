function coverageSummary(c) {
  if (c.state === "mixed") return "条款日期依据不同，请按每笔订单分别核对。";
  return `操作后有 ${c.gaps} 段缺少条款，${c.conflicts} 段存在冲突。` +
    (c.unsampled_changes ? `另有 ${c.unsampled_changes} 段变化未被模拟订单覆盖。` : "");
}
function coveragePanel(c) {
  if (c.state === "mixed") return "";
  const labels = { gap: "缺少条款", conflict: "条款冲突", covered: "唯一条款" };
  const ids = (list) => list.map(esc).join("、") || "无适用条款";
  return `<section class="coverage" aria-label="政策生效时间线">
    <b>按日期核对条款</b><small>从首个生效日开始，包含起日，不含截止日。</small>
    ${c.periods.map(p => `<div class="period ${p.state}">
      <div><strong>${esc(p.start)}${p.end ? " 至 " + esc(p.end) + " 前" : " 起"}</strong>
        <span>${labels[p.state]}</span></div>
      <div>${ids(p.before)}${p.changed ? " → " + ids(p.after) : "（不变）"}</div>
      <small>${p.sample_count ? "对应 " + p.sample_count + " 笔模拟订单" : "此日期段没有模拟订单"}</small>
    </div>`).join("")}
  </section>`;
}
function deadlineLine(change) {
  if (!change) return "";
  const { before, after, transition } = change;
  const date = w => {
    if (!w) return "无法确定";
    const n = w.remaining;
    const text = n < 0 ? "超期 " + (-n) + " 天" : n ? "剩 " + n + " 天" : "今天截止";
    return esc(w.deadline) + "（" + text + "）";
  };
  const rule = w => w.allow ? "可仅拆外包装" : "须未拆封";
  const updated = before && after && before.allow !== after.allow;
  const badge = { expired: "转为超期", restored: "回到期限内" }[transition];
  return `<div class="return-impact">
    ${badge ? `<b class="${transition}">${badge}</b> ` : ""}截止日　${date(before)}${transition !== "unchanged" ? " → " + date(after) : "（不变）"}
    ${updated ? `<small>包装要求　${rule(before)} → ${rule(after)}</small>` : ""}
  </div>`;
}
function historyPanel(history) {
  const rows = history.rows.map(r => `<div>
    <span>${esc(r.route)} · ${esc(r.before)} → ${r.after.length ? r.after.map(esc).join("、") : "无适用条款"}</span>
    <button data-history="${esc(r.id)}">查看记录 ${esc(r.id)}</button>
  </div>`).join("");
  return `<details class="impact-history">
    <summary>近期引用需复核 · ${history.rows.length} 条</summary>
    <small>检查当前账号最近 ${history.scanned} 条记录（最多 25 条，含重跑）。只列出仍引用当前版本且本次操作将改变适用条款的答复。相同问题可能有多条记录。</small>
    ${rows}
  </details>`;
}
function impactSummary(data) {
  const r = data.returns;
  const counts = r ? ` 转为超期 ${r.expired} 笔，回到期限内 ${r.restored} 笔，包装要求变化 ${r.packaging_changed} 笔，无法比较 ${r.unknown} 笔。` : "";
  return `模拟订单 ${data.rows.length} 笔，变化 ${data.changed} 笔，其中缺少条款 ${data.gaps} 笔、条款冲突 ${data.conflicts} 笔。${coverageSummary(data.coverage)}${counts}`;
}
function impactPanel(data) {
  const basis = { bought: "购买日", received: "签收日", applied: "申请日" };
  const labels = { changed: "引用变化", unchanged: "不变", gap: "缺少条款", conflict: "条款冲突" };
  const ids = (list) => list.map(esc).join("、") || "无适用条款";
  return `<div class="impact">
    <b>${data.operation === "publish" ? "发布" : "撤回"}影响 · 按${basis[data.basis]}</b>
    <p>${impactSummary(data)}</p>
    ${historyPanel(data.history)}
    ${coveragePanel(data.coverage)}
    <b>逐笔核对</b>
    ${data.returns ? "<small>截止当天仍在期限内。退货还须核对商品状态与条款中的其他条件。</small>" : ""}
    ${data.rows.map((r) => `<div class="impact-row">
      <div><b>${esc(r.order)}</b>　${esc(r.date)}</div>
      <span>${ids(r.before)}${r.status === "unchanged" ? "" : " → " + ids(r.after)}</span>
      <strong class="${r.status}">${labels[r.status]}</strong>
      ${deadlineLine(r.returns)}
    </div>`).join("")}
    <small>缺少条款或同主题冲突时，问答会转人工。预览不会修改数据。</small>
  </div>`;
}
const opt = (v, title) =>
  '<option value="' + esc(v) + '">' + esc(title) + "</option>";
const pretty = (x) => "<pre>" + esc(JSON.stringify(x, null, 2)) + "</pre>";
const state = {
  draft: "待审核",
  approved: "待发布",
  live: "已发布",
  withdrawn: "已撤回",
  pending: "等待同步",
  done: "已同步",
  failed: "失败",
};
let report = [];
async function managePage(focus = "") {
  const e = epoch,
    d = await api("manage");
  if (e !== epoch) return;
  const jobs = d.jobs.sort((a, b) => b.at - a.at);
  const docs = d.docs.sort(
    (a, b) =>
      Number(b.id === focus) - Number(a.id === focus) ||
      Number(a.status === "live") - Number(b.status === "live"),
  );
  const scopes = me.user.scopes
    .map((x) => {
      const [s, c] = x.split("/");
      return opt(x, me.shops[s] + " · " + me.cats[c]);
    })
    .join("");
  $("manage").innerHTML = `<div class="cols"><div><article class="pad">
 <div class="row"><h2>政策版本</h2><em>${docs.length} 条</em><button onclick="managePage()">刷新</button>
 <button id="pause">${d.paused ? "恢复同步" : "暂停同步"}</button></div>
 <p class="muted">当前有 ${jobs.filter((j) => j.state !== "done").length} 项未同步。撤回会立即阻止引用，已撤回版本不能重新发布。</p>
 <div class="row"><input id="find" placeholder="按编号、标题或正文筛选"><select id="mscope" style="width:auto">${opt("", "全部范围") + scopes}</select></div><div id="versions"></div></article></div>
 <div><article class="pad"><h2>导入新版本</h2><p class="muted">一份文件对应一个父条款。编号相同即换版，正文需包含全部例外。</p>
 <form id="upload">
 <label>授权范围<select name="scope">${scopes}</select></label>
 <label>主题<select name="topic">${Object.entries(d.topics)
   .map(([k, v]) => opt(k, v))
   .join("")}</select></label>
 <label>编号后缀<input required name="code" value="03" pattern="[A-Z0-9]{2,12}"></label>
 <label>条款标题<input name="title" required value="优惠叠加规则"></label>
 <label>适用时间<select name="basis"><option value="bought">购买日</option><option value="received">签收日</option><option value="applied">申请日</option></select></label>
 <label>生效日<input type="date" name="start" value="2026-12-13" required></label>
 <label>商品规格<select name="size"><option value="">不限</option><option>大号</option><option>小号</option><option>标准装</option></select></label>
 <label>标准问法（选填）<input name="faq" placeholder="优惠券可以叠加吗"></label>
 <label>Markdown / PDF / Excel<input name="file" type="file" accept=".md,.pdf,.xlsx" required></label>
 <button class="primary">解析并预览</button></form></article>
 <article class="pad"><h3>同步任务</h3><div class="tasks">${jobs.map((j) => `<div class="entry"><b>${esc(j.id)}</b><p>${state[j.state]} · 尝试 ${j.attempts} 次 ${esc(j.error)}</p><button data-job="${esc(j.id)}">重试 / 补偿</button></div>`).join("")}</div></article></div></div>`;
  function draw() {
    const filter = $("find").value.toLowerCase(),
      sc = $("mscope").value;
    $("versions").innerHTML =
      docs
        .filter(
          (p) =>
            (!sc || sc === p.shop + "/" + p.cat) &&
            (p.id + p.title + p.body).toLowerCase().includes(filter),
        )
        .map((p) => {
          const act = {
            draft: ["review", "审核通过"],
            approved: ["publish", "发布"],
            live: ["withdraw", "撤回"],
          }[p.status];
          return `<div class="entry"><div class="row"><em>${state[p.status]}</em><b>${esc(p.title)}</b> ${esc(p.id)}
   ${act ? '<button data-impact="' + esc(p.id) + '" aria-expanded="false">影响预览</button>' : ""}
   ${act ? '<button class="' + (act[0] === "withdraw" ? "danger" : "") + '" data-op="' + act[0] + '" data-id="' + esc(p.id) + '">' + act[1] + "</button>" : ""}</div>
   <p class="muted">${me.shops[p.shop]} · ${me.cats[p.cat]} · ${p.start} 至 ${p.end ? p.end + " 前" : "长期"} · ${esc(p.source)}</p>
   <p>${esc(p.body)}</p><div class="preview" aria-live="polite"></div><details ${focus === p.id ? "open" : ""}><summary>父条款、${Object.keys(p.chunks).length} 个子片段与版本差异</summary>
   ${pretty({ 父条款: p.id, 问法: p.faq, 片段: p.chunks, 来源: p.parts || p.source, 差异: p.diff })}</details></div>`;
        })
        .join("") || "无匹配条款";
  }
  $("find").oninput = $("mscope").onchange = draw;
  draw();
  $("pause").onclick = async () => {
    await api("sync/" + (d.paused ? "resume" : "pause"), {});
    managePage();
  };
  $("manage").onclick = async (ev) => {
    const button = ev.target.closest("button");
    if (!button || e !== epoch) return;
    if (button.dataset.history) return tab(2, button.dataset.history);
    const { id, op, job, impact } = button.dataset;
    if (!op && !job && !impact) return;
    button.disabled = true;
    try {
      if (job) {
        await api("sync/" + encodeURIComponent(job), {});
      } else {
        const panel = button.closest(".entry").querySelector(".preview");
        if (impact && panel.hasChildNodes()) {
          panel.replaceChildren();
          delete panel.dataset.stamp;
          button.setAttribute("aria-expanded", "false");
          return;
        }
        let data;
        if (impact || op !== "review") {
          data = await api("impact/" + encodeURIComponent(impact || id));
          if (e !== epoch || !button.isConnected) return;
          const stale = panel.dataset.stamp && panel.dataset.stamp !== data.stamp;
          panel.innerHTML = impactPanel(data);
          panel.dataset.stamp = data.stamp;
          button.closest(".entry").querySelector("[data-impact]").setAttribute("aria-expanded", "true");
          if (impact) return;
          if (stale || data.operation !== op) {
            warn("政策已变化，请核对最新预览再操作");
            return;
          }
        }
        const note = data ? impactSummary(data) + "\n" : "";
        if (!confirm(note + "确认" + button.textContent + " " + id + "？")) return;
        await api(op + "/" + encodeURIComponent(id), {}, data?.stamp);
      }
      if (e === epoch) await managePage(id);
    } catch (err) {
      if (e === epoch) warn(err.message);
    } finally {
      button.disabled = false;
    }
  };
  $("upload").elements.topic.value = "promo";
  $("upload").onsubmit = async (ev) => {
    ev.preventDefault();
    const f = new FormData(ev.target),
      meta = Object.fromEntries(f);
    [meta.shop, meta.cat] = meta.scope.split("/");
    delete meta.file;
    delete meta.scope;
    f.set("meta", JSON.stringify(meta));
    const p = await api("import", f);
    await managePage(p.id);
    window.scrollTo(0, 0);
  };
}
const rankMethods = {
  dense: "单路稠密", hybrid: "双路融合", literal: "BM25 原问", expanded: "BM25 主题扩展",
};
function evidenceBudget(items) {
  const reference = items[0].benchmark;
  if (!reference) return "";
  return `<section class="evidence-budget" aria-label="候选条款数量实验">
    <div class="row"><strong>取几条能找齐依据？</strong>
    <label>每侧最多取 <select id="candidate-limit">${[1,2,3,4,5].map(k => opt(k, k + " 条")).join("")}</select></label></div>
    <div class="budget-pair" id="budget-result" aria-live="polite"></div>
    <small>只在题目、订单和适用政策与合成样本相符时展示。各阶段显示该条款最佳片段的名次，入选按去重后的条款排名。切换数量不重跑检索。</small>
  </section>`;
}
function evidencePath(path, k) {
  const names = {lexical:"词法", dense:"稠密", sparse:"稀疏", fusion:"融合", rerank:"重排"};
  const stages = Object.entries(path.stages);
  const trail = stages.map(([stage, rank]) =>
    names[stage] + (rank ? " #" + rank : " 未见")).join(" · ");
  const rank = path.parent_rank;
  let note;
  if (rank) {
    note = rank <= k ? "入选第 " + rank + " 条" :
      rank > 5 ? "父条款第 " + rank + " 位，超出前五" : "需取到第 " + rank + " 条";
  } else if ("lexical" in path.stages) {
    note = "无正分片段";
  } else if ("fusion" in path.stages && !path.stages.fusion && (path.stages.dense || path.stages.sparse)) {
    note = "单路可见，融合未入选";
  } else {
    note = path.stages.fusion || path.stages.dense ? "重排列表未见" : "召回列表未见";
  }
  return `<div class="target-path"><strong>${esc(path.id)}</strong><span>${esc(note)}</span><small>${esc(trail)}</small></div>`;
}
function budgetResult(items, k) {
  return items.map(side => {
    const targets = side.benchmark.target;
    const ids = side.candidates.slice(0, k).map(x => x.id);
    const missing = targets.filter(id => !ids.includes(id));
    return `<div><b>${rankMethods[side.mode]} · 命中 ${targets.length - missing.length} / ${targets.length}</b>
      <p>入选 ${ids.length} 条 · ${missing.length ? "尚缺 " + missing.map(esc).join("、") : "已找齐"}</p>
      ${side.target_paths.map(path => evidencePath(path, k)).join("")}</div>`;
  }).join("");
}
function contrastSummary([left, right]) {
  const rows = new Map();
  const lexical = left.mode === "literal";
  const hints = right.lexical_terms || [];
  for (const side of [left,right]) {
    side.candidates.forEach((item, i) => {
      if (!rows.has(item.id)) rows.set(item.id, {title:item.title});
      rows.get(item.id)[side.mode] = { ...item, rank:i + 1 };
    });
  }
  const excerpt = (mode, hit) => hit ?
    `<section><b>${rankMethods[mode]} · ${esc(hit.chunk)} · ${esc(hit.score)}</b>
      <p>${hit.text == null ? "片段未通过内容检查，已隐藏。" : esc(hit.text)}</p></section>` :
    `<section>${rankMethods[mode]}未进入前五</section>`;
  return `<article class="pad contrast"><h3>候选条款对照 · ${esc(left.order)}</h3>
    <p>${esc(left.question)}</p>
    ${lexical ? `<p class="muted">${hints.length ? "补充检索词　" + hints.map(esc).join("、") : "未补充检索词，两侧沿用原问。"}</p>` : ""}
    ${lexical ? `<p class="muted">排除非正分片段　原问 ${left.excluded_chunks} 个 · 扩展后 ${right.excluded_chunks} 个</p>` : ""}
    ${evidenceBudget([left, right])}
    <p class="muted">每侧最多取五个不同的父条款。展开可核对首个命中片段及分数。排名变化不能单独判定答案质量。</p>
    <div class="rank-line rank-head"><b>条款</b><span>${rankMethods[left.mode]}</span><span>${rankMethods[right.mode]}</span><span>右侧变化</span></div>
    ${Array.from(rows, ([id, row]) => {
      const a = row[left.mode], b = row[right.mode];
      const delta = a && b ? a.rank - b.rank : 0;
      const label = !a ? "进入前五" : !b ? "离开前五" :
        delta > 0 ? "上升 " + delta : delta < 0 ? "下降 " + -delta : "持平";
      return `<details><summary class="rank-line"><b>${esc(row.title)}<small>${esc(id)}</small></b>
        <span>${a?.rank ?? "—"}</span><span>${b?.rank ?? "—"}</span>
        <span class="${label === "持平" ? "muted" : "moved"}">${label}</span></summary>
        <div class="rank-pair">${excerpt(left.mode,a)}${excerpt(right.mode,b)}</div></details>`;
    }).join("") || "<p>两路检索都没有返回可展示的候选条款。</p>"}
  </article>`;
}
function traceCard(t) {
  const names = {
    faq: "标准问法 · BM25",
    lexical: "词法检索",
    dense: "稠密召回",
    sparse: "稀疏召回",
    fusion: "加权融合",
    rerank: "交叉重排",
    parents: "父条款",
    verified: "引用核验",
  };
  return `<article class="pad"><div class="row"><em>${esc(t.route || rankMethods[t.mode])}</em><b>${esc(t.question)}</b> ${esc(t.order)}</div><p class="muted">${esc(t.reason || t.id)}</p>
 <div class="metrics">${Object.entries(t.ms)
   .map(([k, v]) => "<div>" + esc(k) + "<b>" + v + " ms</b></div>")
   .join("")}</div>
 <div class="steps">${[["标准问法", t.faq],["向量", t.calls.vector],["重排", t.calls.cross],["生成", t.ms["生成"] !== undefined],["核验", t.verified]].map(([name,on]) => `<span class="${on ? "ran" : ""}">${name} · ${on ? (name==="生成" && !t.calls.model ? "离线提取" : "已执行") : "未执行"}</span>`).join("")}</div>
 <details><summary>授权过滤、适用条件及调用计数</summary>${pretty({ 条件: t.filters, 分流主题: t.topics, 词法扩展: t.lexical_terms, 快照: t.snapshot, 表达式: t.filter_expr, 调用: t.calls, 稠密权重: t.weight })}</details>
 ${Object.entries(names)
   .map(([k, name]) => {
     const x = t[k];
     return (
       "<details " +
       (x && ["rerank", "verified"].includes(k) ? "open" : "") +
       "><summary>" +
       name +
       "　" +
       (x ? x.length + " 项" : "未执行") +
       "</summary>" +
       (x
         ? x
             .map(
               (r, i) =>
                 '<div class="rank"><span>' +
                 (i + 1) +
                 "</span>" +
                 esc(Array.isArray(r) ? r[0] : r) +
                 "<b>" +
                 esc(Array.isArray(r) ? r[1] : "") +
                 "</b></div>",
             )
             .join("")
         : "") +
       "</details>"
     );
   })
   .join("")}</article>`;
}
function routeSummary(logs) {
  const counts = new Map();
  for (const t of logs) counts.set(t.route, (counts.get(t.route) || 0) + 1);
  return `<div class="row route-select">
    <button data-route="" class="on">全部 · ${logs.length}</button>
    ${Array.from(counts, ([k, n]) =>
      `<button data-route="${esc(k)}">${esc(k)} · ${n}</button>`).join("")}
    <small>当前身份最近 25 条可见问答，含重跑记录</small>
  </div>`;
}
function replaySummary({ before, after, changes }) {
  const answer = { same: "答复相同", changed: "答复已变化", unknown: "原记录缺少答复摘要" };
  const ids = (values) => values.map(esc).join("、") || "无";
  return `<article class="pad replay-summary">
    <h3>原记录与本次重跑</h3>
    <div class="row"><em>${esc(before.route)} → ${esc(after.route)}</em>
    <b>${answer[changes.answer]}</b>
    <span>新增引用　${ids(changes.added)}</span>
    <span>移除引用　${ids(changes.removed)}</span></div>
    <p class="muted">用当前权限与政策重新处理原问题，跳过答案缓存。摘要只比较答复正文，路由与引用单独核对。</p>
  </article>`;
}
function bindLifecycle(valid) {
  const example = $("coupon-example"), body = $("coupon-body");
  const notes = {
    "原版生效": "两笔订单都适用第 1 版。缓存命中后，只有原登录可以打开引用。",
    "审核未发布": "第 2 版仍在审核。A101 的缓存和原引用继续使用第 1 版。",
    "换版后": "第 2 版从 12 月 13 日生效。A101 在这之后购买，原引用失效。A090 仍适用第 1 版。",
    "撤回后": "撤回第 2 版没有延长第 1 版的有效期。A101 缺少适用条款，转人工。A090 仍可使用原引用。"
  };
  const describe = r => {
    if (r.status) return ["HTTP " + r.status, r.detail || r.policy + " · 购买日 " + r.date];
    if (r.answer) return ["重跑 → " + r.route, [
      r.removed.length ? "移除 " + r.removed.join("、") : "",
      r.added.length ? "新增 " + r.added.join("、") : "",
      r.answer === "changed" ? "答复变化" : "答复不变"
    ].filter(Boolean).join(" · ")];
    return [r.route, [r.refs.join("、"),r.text].filter(Boolean).join(" · ")];
  };
  let loading = false, loaded = false;
  example.ontoggle = async () => {
    if (!example.open || loaded || loading) return;
    loading = true;
    body.textContent = "正在读取固定示例…";
    try {
      const data = await api("lifecycle", undefined, null, false);
      if (!valid()) return;
      const phases = [...new Set(data.rows.map(r => r.phase))];
      body.innerHTML = `<div class="row"><b>${esc(data.question)}</b>
        <span class="muted">离线合成记录 · 已通过 ${data.passed} / ${data.total} 步</span></div>
        <p>按购买日判断 · A090 在 2026-11-26 购买，A101 在 2026-12-15 购买。查看示例不会改动当前政策和对话。</p>
        <div class="coupon-steps" aria-label="选择政策阶段">${phases.map((phase,i) =>
          `<button type="button" data-stage="${i}">${i+1}　${esc(phase)}</button>`).join("")}</div>
        <div id="coupon-rows" aria-live="polite"></div>`;
      const buttons = [...body.querySelectorAll("button")];
      function choose(i) {
        buttons.forEach((b,j) => b.setAttribute("aria-pressed",String(i===j)));
        const phase = phases[i];
        $("coupon-rows").innerHTML = `<p>${esc(notes[phase])}</p>` +
          data.rows.map((row,index) => {
            if (row.phase !== phase) return "";
            const [status, text] = describe(row.observed);
            return `<div class="coupon-check"><span>${String(index+1).padStart(2,"0")}　${esc(row.step)}</span>
              <b>${esc(status)}</b><span>${esc(text)}</span></div>`;
          }).join("");
      }
      buttons.forEach((b,i) => b.onclick=() => choose(i));
      choose(2);
      loaded = true;
    } catch {
      if (valid()) body.textContent = "换版示例暂不可用。可关闭重试，或继续回放自己的记录。";
    } finally {
      loading = false;
    }
  };
}

let labVisit = 0;
async function labPage(traceId = "") {
  const visit = ++labVisit, e = epoch, logs = await api("log");
  const valid = () => visit === labVisit && e === epoch;
  if (!valid()) return;
  let sequence = 0;
  $("lab").innerHTML =
    `<article class="pad"><div class="row"><input id="cq" style="flex:1;min-width:200px" value="${esc(last?.question || "这单拆封了还能退吗？")}"><select id="co" style="width:auto">${me.orders.map((o) => opt(o.id, o.id + " · " + o.item)).join("")}</select><button id="compare" class="primary">同题检索对照</button><button id="export">导出 JSON</button></div>
 <p class="muted">两侧使用同一份授权条款，跳过 FAQ 和生成。${me.mode.search === "BGE-M3" ? "比较单路稠密与双路融合，使用相同的候选预算和重排器。" : "比较原问和补充主题词后的 BM25 排序。试选 B201，输入“多久交给快递，街道填错了还有救吗”。"}</p>
 <details id="coupon-example"><summary>换版示例 · 为什么同一张券在两笔订单上结果不同？</summary>
   <div id="coupon-body"></div></details>
 ${routeSummary(logs)}
 <div class="row"><select id="records" aria-label="选择历史记录" style="flex:1"></select><button id="replay">回放原记录</button><button id="again">按当前政策重跑</button></div>
 </article><div id="differences" aria-live="polite"></div><div id="results"></div>`;
  bindLifecycle(valid);
  const show = (items, diff = null) => {
    report = items;
    $("export").disabled = !items.length;
    $("differences").innerHTML = diff ? replaySummary(diff) : items.length === 2 ? contrastSummary(items) : "";
    const limit = $("candidate-limit");
    if (limit) {
      limit.onchange = () => {
        $("budget-result").innerHTML = budgetResult(items, Number(limit.value));
      };
      limit.onchange();
    }
    $("results").className = items.length === 2 ? "dual" : "";
    $("results").innerHTML =
      items.map((t, i) => {
        const card = traceCard(t);
        return diff ? `<div class="replay-card"><h3>${i ? "本次重跑" : "原始记录"}</h3>${card}</div>` : card;
      }).join("") || '<p class="muted">暂无记录，请先提问。</p>';
  };
  const current = () => logs.find(t => t.id === $("records").value);
  function restore() {
    sequence++;
    const trace = current();
    show(trace ? [trace] : []);
    if (trace) {
      $("cq").value = trace.question;
      $("co").value = trace.order || me.orders[0]?.id || "";
    }
  }
  function filter(route, preferred) {
    const subset = logs.filter(t => !route || t.route === route);
    $("records").innerHTML = subset.map(t =>
      opt(t.id, t.route + " / " + (t.order || "无订单") + " / " + t.question + " " + t.reason)
    ).join("");
    if (subset.some(t => t.id === preferred)) $("records").value = preferred;
    for (const b of document.querySelectorAll("[data-route]")) {
      b.classList.toggle("on", b.dataset.route === route);
      b.setAttribute("aria-pressed", String(b.dataset.route === route));
    }
    $("again").disabled = $("replay").disabled = !subset.length;
    restore();
  }
  for (const b of document.querySelectorAll("[data-route]"))
    b.onclick = () => filter(b.dataset.route);
  $("records").onchange = $("replay").onclick = restore;
  $("again").onclick = async () => {
    const r = current(), request = ++sequence, button = $("again");
    if (!r) return;
    button.disabled = true;
    try {
      const diff = await api("replay/" + encodeURIComponent(r.id), {});
      if (valid() && request === sequence) show([diff.before, diff.after], diff);
    } catch (err) {
      if (valid() && request === sequence) warn(err.message);
    } finally {
      button.disabled = false;
    }
  };
  $("compare").onclick = async () => {
    const b = $("compare"), request = ++sequence;
    b.disabled = true;
    b.textContent = "检索中…";
    try {
      const rs = await api("compare", {
        q: $("cq").value,
        order: $("co").value,
      });
      if (valid() && request === sequence) show(rs);
    } catch (err) {
      if (valid() && request === sequence) warn(err.message);
    } finally {
      b.disabled = false;
      b.textContent = "同题检索对照";
    }
  };
  $("export").onclick = () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(
      new Blob([JSON.stringify(report, null, 2)], { type: "application/json" }),
    );
    a.download = "qinghe-trace.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  };
  if (traceId && !logs.some(t => t.id === traceId)) {
    logs.length = 0;
    warn("该记录已不在可查看的最近 25 条中，请重新预览。");
  }
  filter("", traceId || last?.id);
}
