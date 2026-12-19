"use strict";
const $ = (id) => document.getElementById(id),
  data = JSON.parse($("data").textContent);
const { cfg, session, signature, info } = data,
  base = data.items;
const icons = {
  upload: "M12 16V3m-5 5 5-5 5 5M4 15v5h16v-5",
  download: "M12 3v13m-5-5 5 5 5-5M4 15v5h16v-5",
  flag: "M5 21V4q4-3 8 0t7 0v10q-3 3-7 0t-8 0",
  undo: "M4 10a8 8 0 1 1 2 8M4 4v6h6",
  check: "m4 12 5 5L20 6",
  done: "M21 12a9 9 0 1 1-9-9 9 9 0 0 1 9 9m-13 0 3 3 5-6",
  cloud: "M7 18H6a5 5 0 0 1-1-10 7 7 0 0 1 13 1 4.5 4.5 0 0 1 0 9h-1m-9-4 3 3 5-6",
  search: "M17 10a7 7 0 1 1-7-7 7 7 0 0 1 7 7m-2 5 6 6",
  filter: "M3 5h18l-7 8v6l-4 2v-8Z",
  sliders: "M4 7h5m4 0h7M4 17h9m4 0h3M9 5h4v4H9Zm4 10h4v4h-4Z",
  book: "M12 6q-5-3-10-1v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14",
  x: "M6 6l12 12M6 18 18 6",
  plus: "M12 5v14M5 12h14",
  left: "m15 5-7 7 7 7",
  right: "m9 5 7 7-7 7",
  down: "m5 9 7 7 7-7",
  info: "M21 12a9 9 0 1 1-9-9 9 9 0 0 1 9 9m-9 4v-5m0-3v.1",
  alert: "M12 3 2 20h20Zm0 6v4m0 3v.3",
  list: "M4 6h16M4 12h16M4 18h16",
  note: "M5 3h14v13l-5 5H5Zm9 18v-5h5M9 8h6m-6 4h4",
  temple: "m2 9 10-6 10 6H2Zm3 3v6m5-6v6m4-6v6m5-6v6M3 21h18",
};
const icon = (k) =>
  '<svg class="icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="' +
  icons[k] +
  '"/></svg>';
document.querySelectorAll("[data-i]").forEach((n) => n.insertAdjacentHTML("afterbegin", icon(n.dataset.i)));
for (let n = 0; n < 34; n++) {
  const x = 300 + n * 4.3,
    y = x < 330 ? 145 - (x - 300) * 0.9 : x < 380 ? 119 + 3 * Math.sin(n) : 120 - (x - 380) * 0.55;
  $("trees").insertAdjacentHTML(
    "beforeend",
    '<use href="#tree" transform="translate(' +
      x +
      " " +
      y +
      ") scale(" +
      (0.3 + ((n * 7) % 11) * 0.06) +
      ')"/>',
  );
}
const category = {
  "Cultural knowledge": "文化常识",
  time: "时间推理",
  Space: "空间推理",
  Biology: "生物知识",
  "Physical Knowledge": "物理知识",
  Chemistry: "化学知识",
};
const subs = {
  Festival: "节日",
  Sports: "运动",
  Religion: "宗教",
  Construction: "建筑",
  Plant: "植物",
  Animal: "动物",
  Art: "艺术",
  Celebrity: "人物与作品",
  Life: "生活",
  "Horizontal time": "时间关联",
  "Longitudinal time": "季节与年代",
  "geographical location": "地理位置",
  "Attribute inference": "属性推理",
  "perspective scaling": "近大远小",
  "different view": "观察视角",
  State: "状态",
  Behavior: "行为",
  Mechanics: "力学",
  Thermodynamics: "热力学",
  Optics: "光学",
  "Physical Properties": "物理性质",
  Combustion: "燃烧",
  "Metal Corrosion": "金属腐蚀",
  "Solution Chemical Reaction": "溶液反应",
};
const labels = {
  structure: "结构",
  photo: "摄影感",
  space: "空间",
  physics: "物理合理性",
  light: "光影与材质",
  artifacts: "局部瑕疵控制",
  composition: "构图",
  color: "色彩",
  expression: "表现力",
  detail: "有效细节",
  unity: "整体统一",
};
const groups = { core: "核心要求", secondary: "次要要求" },
  dims = { realism: "真实性", aesthetic: "美观度" };
const storeKey = "wise-review-v2-" + signature + (session ? "-server" : ""),
  num = (i) => String(i + 1).padStart(2, "0");
const blank = (b) => ({ ...structuredClone(b), checked: false, flag: false, memo: "" });
const enabled = (v, k) => (k === "photo" ? v.photo : !v.exclude.includes(k));
const cleaned = (v) => ({
  ...v,
  core: v.core.map((s) => s.trim()),
  secondary: v.secondary.map((s) => s.trim()),
});
function error(v) {
  const all = [...v.core, ...v.secondary].map((s) => s.trim());
  if (!v.core.length) return "至少保留一项核心要求";
  if (all.includes("")) return "请填写或删除空白评分点";
  if (new Set(all).size !== all.length) return "评分点重复，请合并或改写";
  for (const [k, t] of Object.entries(dims))
    if (!Object.keys(cfg[k]).some((p) => p !== "photo" && enabled(v, p))) return t + "至少保留一项非摄影指标";
  return "";
}
function parse(src) {
  if (src.signature !== signature || !Array.isArray(src.items) || src.items.length !== base.length)
    throw Error("清单版本或题数不匹配");
  return base.map((b, i) => {
    const raw = src.items[i],
      v = blank(b);
    if (!raw || ["id", "prompt", "explanation"].some((k) => raw[k] !== b[k]))
      throw Error("第 " + (i + 1) + " 题的原文或顺序不匹配");
    for (const k of ["photo", "checked", "flag", "memo", "core", "secondary", "exclude"]) {
      if (raw[k] === undefined && ["checked", "flag", "memo"].includes(k)) continue;
      if (
        Array.isArray(v[k])
          ? !Array.isArray(raw[k]) || raw[k].some((x) => typeof x !== "string")
          : typeof raw[k] !== typeof v[k]
      )
        throw Error("字段格式不正确");
      v[k] = raw[k];
    }
    if (v.exclude.some((k) => !Object.hasOwn(labels, k)) || v.exclude.length !== new Set(v.exclude).size)
      throw Error("不适用项无效");
    if (v.exclude.includes("photo")) {
      v.photo = false;
      v.exclude = v.exclude.filter((k) => k !== "photo");
    }
    if (v.flag || error(v)) v.checked = false;
    return v;
  });
}
let items = base.map(blank),
  idx = 0,
  tab = 0,
  reviewer = "",
  locked = !!session?.final,
  rev = session?.rev;
let timer,
  queue = Promise.resolve(true),
  version = 0,
  synced = 0,
  conflict = false,
  blocked = false,
  localOK = true;
const current = () => items[idx],
  count = () => items.filter((v) => v.checked).length;
const pack = (final = false) => ({
  signature,
  items: final ? items.map(cleaned) : items,
  reviewed: final,
  reviewer,
  cursor: idx,
});
function restore(src) {
  const result = parse(src);
  items = result;
  reviewer = typeof src.reviewer === "string" ? src.reviewer : "";
  idx =
    Number.isInteger(src.cursor) && items[src.cursor]
      ? src.cursor
      : Math.max(
          0,
          items.findIndex((v) => !v.checked),
        );
}
function stamp(message, warning = false) {
  $("save").innerHTML = icon(warning ? "alert" : session ? "cloud" : "done");
  $("save").append(message);
  $("save").classList.toggle("error", warning);
  $("save").title = message;
}
let startError = "";
try {
  if (session) {
    if (session.state) restore(session.state);
  } else {
    const stored = localStorage.getItem(storeKey),
      old = JSON.parse(localStorage.getItem("wise-" + signature) || "null");
    if (stored) restore(JSON.parse(stored));
    else if (old) restore({ signature, items: base.map((b) => old[b.id] || b) });
  }
} catch (e) {
  if (!session && e.name === "SecurityError") {
    localOK = false;
  } else {
    startError = "旧进度无法读取，已暂停自动保存。请先备份，再导入有效的进度文件。";
    blocked = true;
  }
}
window.addEventListener("beforeunload", (e) => {
  if (!locked && version !== synced && (session || !localOK)) {
    e.preventDefault();
    e.returnValue = true;
  }
});
function save() {
  if (locked || blocked) return;
  const payload = JSON.stringify(pack()),
    v = ++version;
  try {
    localStorage.setItem(storeKey, payload);
    localOK = true;
  } catch {
    localOK = false;
  }
  if (!session) {
    stamp(localOK ? "已保存到浏览器" : "请导出备份", !localOK);
    return;
  }
  if (conflict) return;
  stamp("正在保存…");
  queue = queue.then(async () => {
    if (conflict) return false;
    if (v !== version) return true;
    try {
      const r = await fetch("/draft", {
        method: "POST",
        headers: headers(),
        body: payload,
        keepalive: new Blob([payload]).size < 64000,
        signal: AbortSignal.timeout(10000),
      });
      if (r.status === 409) conflict = true;
      if (!r.ok) throw Error();
      rev = (await r.json()).rev;
      synced = v;
      if (v === version) stamp("已自动保存");
      return true;
    } catch {
      stamp(conflict ? "进度冲突，请备份" : "未同步，请备份", true);
      return false;
    }
  });
}
function headers() {
  return { "X-Review-Token": session.token, "If-Match": rev, "Content-Type": "application/json" };
}
function notify(t) {
  clearTimeout(timer);
  $("toast").textContent = t;
  $("toast").hidden = false;
  timer = setTimeout(() => ($("toast").hidden = true), 3200);
}
function modal(title, body, buttons = []) {
  $("dlgTitle").textContent = title;
  $("content").innerHTML = body;
  $("dlgButtons").replaceChildren();
  for (const [label, fn, primary, disabled] of buttons) {
    const b = document.createElement("button");
    b.textContent = label;
    b.className = primary ? "primary" : "";
    b.disabled = !!disabled;
    b.onclick = () => fn(b);
    $("dlgButtons").append(b);
  }
  if (!$("dialog").open) $("dialog").showModal();
}
const closeDialog = () => $("dialog").close();
$("close").onclick = closeDialog;
$("menu").onclick = () => document.body.classList.add("open");
$("shade").onclick = () => document.body.classList.remove("open");
$("category").add(new Option("全部类别", ""));
for (const [k, v] of Object.entries(category)) $("category").add(new Option(v, k));
$("filter").onclick = () => {
  $("filters").hidden = !$("filters").hidden;
  refresh();
};
function match(v, i, mode = tab) {
  const q = $("q").value.trim().toLowerCase(),
    cat = $("category").value,
    [title, zh, c, s] = info[v.id];
  if ((cat && c !== cat) || ($("issue").checked && !v.note)) return false;
  if (
    q &&
    !(q.startsWith("#")
      ? String(v.id) === q.slice(1)
      : [
          v.id,
          num(i),
          title,
          zh,
          category[c],
          subs[s],
          v.prompt,
          v.explanation,
          v.note,
          v.memo,
          ...v.core,
          ...v.secondary,
        ]
          .join(" ")
          .toLowerCase()
          .includes(q))
  )
    return false;
  return [true, !v.checked && !v.flag, v.flag, v.checked][mode];
}
function visible() {
  return items.map((v, i) => (match(v, i) ? i : -1)).filter((i) => i >= 0);
}
function refresh(scroll = false) {
  const n = count();
  $("count").innerHTML = "<b>" + n + "</b> / 100";
  $("fill").style.width = n + "%";
  $("filter").classList.toggle("active", !$("filters").hidden || !!$("category").value || $("issue").checked);
  $("tabs").replaceChildren();
  ["全部", "未审", "复核", "已审"].forEach((t, k) => {
    const b = document.createElement("button");
    b.textContent = t + " " + items.filter((v, i) => match(v, i, k)).length;
    b.className = tab === k ? "active" : "";
    b.onclick = () => {
      tab = k;
      refresh(true);
    };
    $("tabs").append(b);
  });
  const list = $("list"),
    old = list.scrollTop;
  list.replaceChildren();
  for (const i of visible()) {
    const v = items[i],
      b = document.createElement("button");
    b.className = "item" + (i === idx ? " active" : "");
    const state = v.checked ? "已审核" : v.flag ? "待复核" : "未审核";
    b.title = "#" + v.id + " · " + state + (v.note ? " · 有歧义" : "");
    b.setAttribute("aria-label", num(i) + " " + info[v.id][0] + " " + b.title);
    b.innerHTML =
      '<span class="num">' +
      num(i) +
      '</span><span class="name"></span>' +
      (v.note ? '<span class="warning" title="原题有歧义">' + icon("alert") + "</span>" : "") +
      (v.checked
        ? '<span class="ok">' + icon("done") + "</span>"
        : v.flag
          ? '<span class="warning">' + icon("flag") + "</span>"
          : '<span class="dot"></span>');
    b.querySelector(".name").textContent = info[v.id][0];
    b.onclick = () => go(i);
    list.append(b);
  }
  if (!list.childElementCount) {
    list.innerHTML =
      '<div class="empty">没有符合条件的题目</div><button style="margin:auto">清除筛选</button>';
    list.lastChild.onclick = () => {
      resetFilter();
      refresh(true);
    };
  }
  list.scrollTop = old;
  if (scroll) list.querySelector(".active")?.scrollIntoView({ block: "nearest" });
  const v = current();
  $("status").textContent = v.checked ? "已审核" : v.flag ? "待复核" : "未审核";
  $("status").className = v.checked ? "done" : v.flag ? "marked" : "";
  $("flag").classList.toggle("active", v.flag);
  $("flag").innerHTML = icon("flag") + (v.flag ? "取消复核" : "稍后复核");
  $("memoStatus").textContent = v.memo.trim() ? "已记录" : "选填";
  $("approve").innerHTML =
    icon(v.checked ? "done" : "check") +
    (locked ? "已提交" : v.checked ? "撤销通过" : count() === 99 ? "通过并完成" : "通过并继续");
  $("prev").disabled = neighbor(-1) < 0;
  $("next").disabled = neighbor(1) < 0;
}
function resetFilter() {
  tab = 0;
  $("q").value = "";
  $("category").value = "";
  $("issue").checked = false;
}
$("q").oninput = $("category").onchange = $("issue").onchange = () => refresh(true);
function neighbor(d) {
  const a = visible();
  return (d === 1 ? a : a.reverse()).find((i) => (i - idx) * d > 0) ?? -1;
}
function go(i) {
  if (i < 0 || i >= items.length) return;
  idx = i;
  document.body.classList.remove("open");
  render();
  save();
}
$("prev").onclick = () => go(neighbor(-1));
$("next").onclick = () => go(neighbor(1));
function continueReview() {
  const order = items.map((_, n) => (idx + n + 1) % items.length);
  const todo = (i) => !items[i].checked && i !== idx;
  let next = order.find((i) => todo(i) && match(items[i], i) && (tab === 2 || !items[i].flag));
  if (next === undefined) {
    next = order.find((i) => todo(i) && !items[i].flag) ?? order.find(todo);
    if (next !== undefined && !match(items[next], next)) {
      resetFilter();
      notify("已切回全部题目，继续审核剩余项");
    }
  }
  if (next !== undefined) go(next);
  else if (count() === items.length) exportDialog();
  else if (current().flag) notify("仅剩当前题待复核");
}

const percent = (x) => Number(x.toFixed(2)) + "%";
function autosize(el) {
  el.style.height = "0";
  el.style.height = el.scrollHeight + "px";
}
function change() {
  current().checked = false;
  refresh();
  save();
}
function renderGroups() {
  const v = current();
  $("groups").replaceChildren();
  for (const [k, label] of Object.entries(groups)) {
    const group = document.createElement("div");
    group.className = "card " + k;
    const weight = v.secondary.length ? cfg.groups[k] : k === "core" ? 100 : 0;
    group.innerHTML =
      '<div class="line"><h3>' +
      label +
      '</h3><span class="badge">' +
      weight +
      '%</span></div><div class="fields"></div>';
    $("groups").append(group);
    const fields = group.querySelector(".fields");
    if (!v[k].length)
      fields.innerHTML =
        '<div class="tip">' +
        (k === "core" ? "至少填写一项核心要求" : "暂无次要要求，核心要求占 100%") +
        "</div>";
    v[k].forEach((s, j) => {
      const row = document.createElement("div");
      row.className = "field";
      row.innerHTML =
        '<textarea rows="1" placeholder="填写一个可观察的评分点"></textarea><span class="wt">' +
        percent(weight / v[k].length) +
        '</span><button class="plain" title="删除此项">' +
        icon("x") +
        "</button>";
      fields.append(row);
      const field = row.firstChild,
        del = row.lastChild;
      field.setAttribute("aria-label", label + (j + 1));
      field.value = s;
      field.readOnly = locked;
      del.setAttribute("aria-label", "删除" + label + (j + 1));
      del.disabled = locked;
      field.oninput = () => {
        v[k][j] = field.value;
        row.classList.remove("invalid");
        autosize(field);
        change();
      };
      field.onkeydown = (e) => {
        if (e.key === "Enter" && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.isComposing && !locked) {
          e.preventDefault();
          add(j + 1);
        }
      };
      del.onclick = () => {
        v[k].splice(j, 1);
        renderGroups();
        change();
      };
    });
    const add = (j) => {
      v[k].splice(j, 0, "");
      renderGroups();
      change();
      $("groups")
        .querySelectorAll("." + k + " textarea")
        [j].focus();
    };
    const btn = document.createElement("button");
    btn.className = "add";
    btn.innerHTML = icon("plus") + "添加" + label;
    btn.disabled = locked;
    btn.onclick = () => add(v[k].length);
    group.append(btn);
  }
  resize();
}
function resize() {
  document.querySelectorAll(".field textarea").forEach(autosize);
}
window.addEventListener("resize", resize);
function renderOptions() {
  const v = current();
  $("options").replaceChildren();
  let total = 0,
    on = 0;
  for (const [key, label] of Object.entries(dims)) {
    const group = document.createElement("div");
    group.innerHTML = "<h3>" + label + "</h3>";
    $("options").append(group);
    const weights = Object.entries(cfg[key]),
      den = weights.reduce((s, [k, w]) => s + (enabled(v, k) ? w : 0), 0);
    for (const [k, w] of weights) {
      const checked = enabled(v, k);
      total++;
      on += Number(checked);
      const line = document.createElement("label");
      line.className = "opt";
      line.innerHTML =
        '<input type="checkbox">' +
        labels[k] +
        '<span class="grow"></span><span class="wt">' +
        (checked ? percent((w * 100) / den) : "不适用") +
        "</span>";
      const box = line.firstChild;
      box.checked = checked;
      box.disabled = locked;
      box.onchange = () => {
        if (k === "photo") v.photo = box.checked;
        else if (box.checked) v.exclude = v.exclude.filter((x) => x !== k);
        else if (!weights.some(([other]) => other !== "photo" && other !== k && enabled(v, other))) {
          box.checked = true;
          notify(label + "至少保留一项非摄影指标");
          return;
        } else v.exclude.push(k);
        renderOptions();
        change();
      };
      group.append(line);
    }
  }
  $("enabled").textContent = "已启用 " + on + " / " + total + " 项";
}
function render() {
  const v = current(),
    [, zh, c, s] = info[v.id];
  $("position").innerHTML = "第 <b>" + num(idx) + "</b> 题 <small>/ 100</small>";
  $("origin").textContent = "#" + v.id;
  $("type").innerHTML = "<span>" + icon("temple") + category[c] + "</span> " + (subs[s] || s);
  $("prompt").textContent = v.prompt;
  $("zh").textContent = zh;
  $("answer").textContent = v.explanation;
  $("alert").hidden = !v.note;
  $("alert").innerHTML = icon("alert") + "<b>重点核对</b>";
  $("alert").append(v.note);
  $("memo").value = v.memo;
  $("memo").readOnly = locked;
  $("notes").open = !!v.memo;
  for (const id of ["flag", "restore", "approve", "load"]) $(id).disabled = locked;
  $("hint").textContent = locked ? "已锁定" : "Ctrl + Enter";
  renderGroups();
  renderOptions();
  refresh(true);
  $("scroll").scrollTop = 0;
}
$("memo").oninput = () => {
  current().memo = $("memo").value;
  refresh();
  save();
};
$("flag").onclick = () => {
  const v = current();
  v.flag = !v.flag;
  change();
  if (v.flag) continueReview();
};
$("restore").onclick = () =>
  modal("恢复这道题的初稿？", "仅重置本题的评分点和适用项，撤销通过状态。保留备注和复核标记。", [
    ["取消", closeDialog],
    [
      "恢复初稿",
      () => {
        const { memo, flag } = current();
        items[idx] = { ...blank(base[idx]), memo, flag };
        render();
        save();
        closeDialog();
      },
      true,
    ],
  ]);
$("approve").onclick = () => {
  const v = current();
  if (v.checked) {
    change();
    return;
  }
  const msg = error(v);
  if (msg) {
    const fields = [...document.querySelectorAll(".field textarea")],
      seen = new Set();
    fields.forEach((f) => {
      const s = f.value.trim();
      f.parentElement.classList.toggle("invalid", !s || seen.has(s));
      seen.add(s);
    });
    document.querySelector(".invalid textarea,.core:has(.tip) button.add")?.focus();
    notify(msg);
    return;
  }
  items[idx] = { ...cleaned(v), checked: true, flag: false };
  refresh();
  save();
  continueReview();
};
document.addEventListener("keydown", (e) => {
  if ($("dialog").open || e.isComposing) return;
  if (e.key === "Escape") {
    document.body.classList.remove("open");
    return;
  }
  if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
    e.preventDefault();
    $("approve").click();
    return;
  }
  if (e.target.closest("input,textarea,select,button") || e.ctrlKey || e.altKey || e.metaKey) return;
  if (e.key === "ArrowRight") $("next").click();
  if (e.key === "ArrowLeft") $("prev").click();
});
$("rules").onclick = () =>
  modal(
    "评分规则",
    "<p>五组共用同一清单。对照英文原题和 WISE 官方解释，保留画面中可辨认的要求。中文译文仅供阅读。遇到歧义可写备注并标记复核。</p><p><b>图文一致性 · 40%</b><br>核心要求占 70%，次要要求占 30%，各组内均分。没有次要要求时，核心占 100%。按回车新增一项，Shift + 回车换行。</p><p><b>真实性 · 30%　美观度 · 30%</b><br>展开下方设置，取消不适用的指标。各维度分别归一化。</p><p>裁判为每项打 0、0.5 或 1 分，三维各折算为 5 分。单图百分制得分为 20 × (0.4 × 一致性 + 0.3 × 真实性 + 0.3 × 美观度)。每张图只评一次。</p><p>左右键翻题，Ctrl / ⌘ + Enter 通过或撤销。修改评分项后需要重新通过。备注不会发给模型。</p>",
    [["知道了", closeDialog, true]],
  );
function download(name, src) {
  const a = document.createElement("a");
  a.download = name;
  a.href = URL.createObjectURL(new Blob([JSON.stringify(src, null, 2)], { type: "application/json" }));
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 20000);
}
const backup = () => download("wise100-progress.json", pack());
function exportDialog() {
  const ready = count() === 100,
    flagged = items.filter((v) => v.flag).length;
  if (locked) {
    modal(
      "清单已提交",
      "100 道题已全部审核。最终文件 reviewed.json 已保存在本机评测目录。尚未启动正式评测。",
      [
        ["关闭", closeDialog],
        ["下载最终清单", () => download("reviewed.json", pack(true)), true],
      ],
    );
    return;
  }
  const actions = [["下载进度备份", backup]];
  const tip =
    "<p>已审核 <b>" +
    count() +
    " / 100</b>　待复核 " +
    flagged +
    "　未审 " +
    (100 - count() - flagged) +
    "</p>";
  if (!ready) {
    actions.push([
      "继续审核",
      () => {
        closeDialog();
        resetFilter();
        const i = items.findIndex((v) => !v.checked && !v.flag);
        go(i < 0 ? items.findIndex((v) => !v.checked) : i);
      },
      true,
    ]);
    modal(
      "导出清单",
      tip + "<p>进度文件可在其他浏览器导入。完成全部题目后，才能导出用于评测的最终清单。</p>",
      actions,
    );
    return;
  }
  actions.push([
    session ? "确认提交" : "导出最终清单",
    async (btn) => {
      const who = $("who").value.trim(),
        msg = $("submitMsg");
      if (!who) {
        msg.textContent = "请填写审核人或代号";
        $("who").focus();
        return;
      }
      if (items.some((v) => !v.checked || v.flag || error(v))) {
        msg.textContent = "请检查未通过的评分点";
        return;
      }
      reviewer = who;
      items = items.map(cleaned);
      save();
      const final = pack(true);
      if (session) {
        btn.disabled = true;
        $("close").disabled = true;
        $("dialog").oncancel = (e) => e.preventDefault();
        try {
          if (blocked || !(await queue)) throw Error();
          const r = await fetch("/submit", {
            method: "POST",
            headers: headers(),
            body: JSON.stringify(final),
          });
          if (!r.ok) throw Error();
          locked = true;
          stamp("已提交");
          render();
          exportDialog();
        } catch {
          msg.textContent = "未确认提交成功，请先下载进度备份，再刷新核对本机保存状态。";
        } finally {
          btn.disabled = false;
          $("close").disabled = false;
          $("dialog").oncancel = null;
        }
      } else {
        download("reviewed.json", final);
        closeDialog();
        notify("已导出 reviewed.json，尚未启动评测");
      }
    },
    true,
  ]);
  modal(
    "完成审核",
    tip +
      "<p>" +
      (session
        ? "提交后将生成 reviewed.json 并锁定本机看板。"
        : "导出 reviewed.json 后，请将文件放入评测目录。") +
      "此操作不会调用 API 或启动评测。</p><p><label for='who'>审核人或代号</label><input id='who' maxlength='80' placeholder='请填写审核人'></p><div class='danger' id='submitMsg' role='alert'></div>",
    actions,
  );
  $("who").value = reviewer;
}
$("export").onclick = exportDialog;
$("load").onclick = () => $("file").click();
$("file").onchange = async () => {
  const file = $("file").files[0];
  $("file").value = "";
  if (!file) return;
  try {
    if (file.size >= 2000000) throw Error("文件过大");
    const src = JSON.parse(await file.text()),
      incoming = parse(src);
    modal(
      "导入进度",
      "文件内已审核 " +
        incoming.filter((v) => v.checked).length +
        " 题。导入会覆盖当前进度，可先下载当前备份。",
      [
        ["备份当前进度", backup],
        [
          "确认导入",
          () => {
            restore(src);
            blocked = false;
            resetFilter();
            render();
            save();
            closeDialog();
            notify("进度已导入");
          },
          true,
        ],
      ],
    );
  } catch (e) {
    notify("无法导入，请核对文件格式、题号和版本");
  }
};
if (!session) $("load").title = "导入进度";
render();
if (startError) {
  stamp("进度异常", true);
  modal("请检查进度", startError);
} else
  stamp(locked ? "已提交" : session ? "本机自动保存" : localOK ? "浏览器自动保存" : "请导出备份", !localOK);
