import { $, el, icon, message, updateTrace, showPlan, welcome, statusLabel, format } from "./render.js";

const mobile = matchMedia("(max-width: 800px)");
const viewport = $("viewport");
const messages = $("messages");
const field = $("prompt");
const approval = $("approval");
const library = $("library");
let state;
let busy = false;
let sending = false;
let confirmation;
let token = location.hash.slice(1);
if (token) history.replaceState(null, "", location.pathname);
try {
  if (token) sessionStorage.setItem("agent-token", token);
  else token = sessionStorage.getItem("agent-token");
} catch { /* 关闭浏览器存储时仍可使用启动链接 */ }

async function request(path, data = {}) {
  if (!token) throw new Error("缺少本地连接凭据。请从启动程序打开工作台。");
  const response = await fetch("/api/" + path, {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: "Bearer " + token },
    body: JSON.stringify(data),
    cache: "no-store",
    redirect: "error",
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.message || "请求失败，HTTP " + response.status);
  }
  return response;
}
async function api(path, data) {
  return (await request(path, data)).json();
}

function notice(text = "") {
  $("notice").querySelector("span").textContent = text;
  $("notice").hidden = !text;
}
$("notice").querySelector("button").onclick = () => notice();

function sidebar(visible) {
  document.body.classList.toggle("open", visible);
  document.body.classList.toggle("collapsed", !visible);
  document.querySelector("main").inert = visible && mobile.matches;
}
$("show").onclick = () => sidebar(true);
$("hide").onclick = $("shade").onclick = () => sidebar(false);
mobile.onchange = () => sidebar(!mobile.matches);

function actions() {
  const locked = !state || busy;
  for (const id of ["new", "models", "reports", "earlier"]) $(id).disabled = locked;
  $("sessions").inert = locked;
  $("suggestions").inert = locked;
  field.disabled = !state || (busy && !sending);
  field.readOnly = sending;
  $("send").disabled = !sending && (locked || !field.value.trim());
  $("send").setAttribute("aria-label", sending ? "停止生成" : "发送消息");
  $("send").replaceChildren(icon(sending ? "stop" : "up"));
}
field.oninput = () => {
  if (!sending) $("send").disabled = busy || !field.value.trim();
};
field.onkeydown = event => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing && event.keyCode !== 229) {
    event.preventDefault();
    if (!sending) $("composer").requestSubmit();
  }
};
document.onkeydown = event => {
  if (approval.open || library.open) return;
  if (event.key === "Escape" && document.body.classList.contains("open") && mobile.matches) {
    sidebar(false);
    return;
  }
  if (!(event.metaKey || event.ctrlKey)) return;
  if (event.key.toLowerCase() === "k") {
    event.preventDefault();
    sidebar(true);
    $("filter").focus();
  } else if (event.key.toLowerCase() === "j") {
    event.preventDefault();
    $("new").click();
  }
};

function renderSessions() {
  const query = $("filter").value.trim().toLowerCase();
  const matches = state.sessions.filter(s => [s.title, s.project].join(" ").toLowerCase().includes(query));
  const buttons = matches.map(session => {
    const button = el("button");
    button.append(icon("message"), el("span", session.title || "新建会话"));
    button.title = [session.project, session.title].filter(Boolean).join(" / ");
    if (session.id === state.session_id) button.setAttribute("aria-current", "page");
    button.onclick = () => change("load", session.id);
    return button;
  });
  $("sessions").replaceChildren(...(buttons.length ? buttons : [el("p", query ? "没有匹配的会话" : "还没有历史会话")]));
}
$("filter").oninput = () => { if (state) renderSessions(); };

function atBottom() {
  return viewport.scrollHeight - viewport.scrollTop - viewport.clientHeight < 48;
}
function bottom() {
  viewport.scrollTop = viewport.scrollHeight;
  $("latest").hidden = true;
}
$("latest").onclick = bottom;
viewport.onscroll = () => { $("latest").hidden = atBottom() || !messages.childElementCount; };

function render(next) {
  state = next;
  $("title").textContent = state.title || "新建会话";
  $("models").replaceChildren(...state.models.map(name => new Option(name, name)));
  $("models").value = state.model;
  $("reports").hidden = !state.career;
  $("workspace").textContent = state.sessions.find(s => s.id === state.session_id)?.project || (state.career ? "求职工作区" : "本地工作区");
  $("warnings").textContent = state.warnings.join("\n");
  $("warnings").hidden = !state.warnings.length;
  renderSessions();
  showPlan(state.plan);
  $("earlier").hidden = !state.before;
  messages.replaceChildren(...state.messages.map(message));
  $("welcome").hidden = Boolean(state.messages.length);
  if (!$("welcome").hidden) welcome(state.career);
  bottom();
}

const drafts = new Map();
async function change(action, value) {
  if (busy) return;
  busy = true;
  notice();
  actions();
  try {
    if (state) drafts.set(state.session_id, field.value);
    const next = await api("state", { action, value });
    if (action === "load" || action === "new") {
      $("filter").value = "";
      $("plan").open = false;
      if (mobile.matches) sidebar(false);
    }
    render(next);
    field.value = drafts.get(state.session_id) || "";
  } catch (error) {
    notice(error.message);
    if (state) $("models").value = state.model;
    else {
      const retry = el("button", "重新连接", "secondary");
      retry.onclick = () => change();
      $("sessions").replaceChildren(retry);
    }
  } finally {
    busy = false;
    $("activity").textContent = state ? "" : "连接失败，请刷新页面重试";
    actions();
    if (!state) $("sessions").inert = false;
    if (action && !mobile.matches) field.focus();
  }
}
$("new").onclick = () => change("new");
$("models").onchange = () => change("model", $("models").value);
$("earlier").onclick = async () => {
  if (busy || !state.before) return;
  busy = true;
  actions();
  try {
    const page = await api("history", { before: state.before });
    const height = viewport.scrollHeight;
    messages.prepend(...page.messages.map(message));
    state.before = page.before;
    $("earlier").hidden = !page.before;
    viewport.scrollTop += viewport.scrollHeight - height;
  } catch (error) {
    notice(error.message);
  } finally {
    busy = false;
    actions();
  }
};

function ask(event) {
  confirmation = event.id;
  approval.querySelector("strong").textContent = event.name;
  approval.querySelector("pre").textContent = event.detail;
  approval.querySelector("p").hidden = true;
  $("approve").disabled = $("reject").disabled = false;
  approval.showModal();
}
async function decide(allow) {
  if (!approval.open || $("approve").disabled) return;
  const id = confirmation;
  $("approve").disabled = $("reject").disabled = true;
  try {
    await api("confirm", { id, allow });
    if (id === confirmation) approval.close();
  } catch (error) {
    if (id !== confirmation) return;
    const alert = approval.querySelector("p");
    alert.textContent = error.message;
    alert.hidden = false;
    $("approve").disabled = $("reject").disabled = false;
  }
}
$("reject").onclick = () => decide(false);
$("approve").onclick = () => decide(true);
approval.oncancel = event => { event.preventDefault(); decide(false); };

async function* lines(response) {
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let remainder = "";
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      const parts = (remainder + value).split("\n");
      remainder = parts.pop();
      for (const line of parts) if (line.trim()) yield JSON.parse(line);
    }
    if (remainder.trim()) yield JSON.parse(remainder);
  } finally {
    await reader.cancel().catch(() => {});
  }
}

async function stream(prompt) {
  const traces = new Map();
  let textNode;
  let frame;
  let pending = "";
  function flush() {
    cancelAnimationFrame(frame);
    frame = null;
    if (!pending) return;
    const follow = atBottom();
    if (!textNode) {
      const row = message({ role: "assistant", content: "" });
      textNode = document.createTextNode("");
      row.querySelector(".body").append(textNode);
      messages.append(row);
    }
    textNode.appendData(pending);
    pending = "";
    if (follow) bottom();
  }
  try {
    const response = await request("chat", { prompt });
    for await (const event of lines(response)) {
      if (event.type === "text") {
        pending += event.content;
        if (!frame) frame = requestAnimationFrame(flush);
        continue;
      }
      flush();
      const follow = atBottom();
      if (event.type === "tool") {
        textNode = null;
        const trace = message({ role: "tool", name: event.name, status: "running" });
        traces.set(event.id, trace);
        messages.append(trace);
        $("activity").textContent = "正在调用 " + event.name;
      } else if (event.type === "result") {
        const trace = traces.get(event.id);
        if (trace) updateTrace(trace, event);
        else messages.append(message({ ...event, role: "tool" }));
        $("activity").textContent = "正在整理结果…";
      } else if (event.type === "plan") showPlan(event.plan);
      else if (event.type === "confirm") ask(event);
      else if (event.type === "error") throw new Error(event.message);
      else if (event.type === "done") return event.status;
      if (follow) bottom();
    }
    throw new Error("响应流已中断，请核对会话及工具结果。");
  } finally {
    flush();
  }
}

async function cancel() {
  $("send").disabled = true;
  $("activity").textContent = "正在停止…";
  try {
    await api("cancel");
  } catch (error) {
    if (sending) {
      notice(error.message);
      $("send").disabled = false;
    }
  }
}

$("composer").onsubmit = async event => {
  event.preventDefault();
  if (sending) return cancel();
  const prompt = field.value;
  if (busy || !state || !prompt.trim()) return;
  busy = sending = true;
  $("welcome").hidden = true;
  messages.append(message({ role: "user", content: prompt }));
  field.value = "";
  drafts.delete(state.session_id);
  notice();
  $("activity").textContent = "正在处理…";
  actions();
  bottom();
  try {
    const status = await stream(prompt);
    if (status === "cancelled") field.value = prompt;
    if (["budget_exhausted", "step_limit_reached", "cancelled"].includes(status)) notice(statusLabel(status));
  } catch (error) {
    field.value = prompt;
    notice(error.message);
  } finally {
    approval.close();
    confirmation = undefined;
    sending = false;
    actions();
    try {
      render(await api("state"));
    } catch (error) {
      notice("会话同步失败，请刷新页面核对结果。" + error.message);
    }
    busy = false;
    $("activity").textContent = "";
    actions();
    if (!mobile.matches) field.focus();
  }
};

let reportRequest = 0;
async function reports(id) {
  const sequence = ++reportRequest;
  const target = $("documents");
  target.textContent = "正在读取报告…";
  if (!library.open) library.showModal();
  try {
    const data = await api("reports", { id });
    if (sequence !== reportRequest || !library.open) return;
    target.replaceChildren();
    if (id) {
      const back = el("button", "← 返回报告列表");
      back.onclick = () => reports();
      const label = el("span", data.stale ? "已过期，相关事实已变更" : statusLabel(data.status));
      label.dataset.tone = data.stale ? "warn" : "ok";
      target.append(back, el("strong", data.title), label, format(data.content));
    } else {
      if (!data.reports.length) target.textContent = "还没有报告。可以先在对话中诊断简历。";
      for (const report of data.reports) {
        const button = el("button", report.title);
        const label = el("span", report.stale ? "已过期" : statusLabel(report.status));
        if (report.stale) label.dataset.tone = "warn";
        button.append(label);
        button.onclick = () => reports(report.id);
        target.append(button);
      }
    }
  } catch (error) {
    if (sequence === reportRequest) target.textContent = error.message;
  }
}
$("reports").onclick = () => reports();
$("exit").onclick = () => library.close();
change();
