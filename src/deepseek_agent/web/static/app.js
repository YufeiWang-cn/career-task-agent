import {
  $, el, icon, message, updateTrace, showPlan, welcome, statusLabel, format,
  approvalPreview, shrinkApproval, closeReader, relabelMessages,
} from "./render.js";
import { setLanguage, staticLabels, tr, ui } from "./language.js";

const mobile = matchMedia("(max-width: 800px)");
const viewport = $("viewport");
const messages = $("messages");
const field = $("prompt");
const approval = $("approval");
const library = $("library");
const applyLabels = staticLabels(document);
let hintKey = "saveHint";
function saveHint(key = "saveHint") {
  hintKey = key;
  $("save-hint").textContent = ui[key];
}
let state;
let busy = false;
let activeRequest = null;
let stoppingRequest = null;
let needsSelection = false;
let confirmation;
let token = location.hash.slice(1);
if (token) history.replaceState(null, "", location.pathname);
try {
  if (token) sessionStorage.setItem("agent-token", token);
  else token = sessionStorage.getItem("agent-token");
} catch { /* 关闭浏览器存储时仍可使用启动链接 */ }

async function request(path, data = {}) {
  if (!token) throw new Error(ui.noToken);
  const response = await fetch("/api/" + path, {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: "Bearer " + token },
    body: JSON.stringify(data),
    cache: "no-store",
    redirect: "error",
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw Object.assign(new Error(error.message || ui.httpError + response.status), {
      status: response.status, copyId: error.copy_id, sessionId: error.session_id,
    });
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

function offerCopy(id, title) {
  state.copy_id = id;
  delete state.save_id;
  $("recovery-title").textContent = title;
  needsSelection = false;
  notice();
  if (mobile.matches) sidebar(false);
}

function requireSelection(text) {
  needsSelection = true;
  $("filter").value = "";
  renderSessions();
  sidebar(true);
  notice(text + ui.selectAgain);
}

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
  const sending = Boolean(activeRequest);
  const stopping = sending && stoppingRequest === activeRequest;
  $("reader-stop").hidden = !sending;
  $("reader-stop").disabled = !sending || stopping;
  $("new").disabled = locked;
  $("language").disabled = locked;
  $("recovery").hidden = !state?.copy_id || needsSelection;
  $("save-copy").disabled = locked || $("recovery").hidden;
  const hideRetry = !state?.save_id || Boolean(state.copy_id) || needsSelection;
  if ($("unsaved").hidden !== hideRetry) {
    const follow = atBottom();
    $("unsaved").hidden = hideRetry;
    if (follow && messages.childElementCount) bottom();
    else viewport.onscroll();
  }
  $("retry-save").disabled = locked || hideRetry;
  for (const id of ["models", "reports", "earlier"]) $(id).disabled = locked || needsSelection;
  $("sessions").inert = locked;
  $("suggestions").inert = locked || needsSelection;
  field.disabled = !state || (busy && !sending);
  field.readOnly = sending;
  $("send").disabled = stopping || (!sending && (locked || !canSubmit()));
  $("send").setAttribute("aria-label", sending ? ui.stop : ui.send);
  $("send").replaceChildren(icon(sending ? "stop" : "up"));
}
function canSubmit() {
  return Boolean(state && !state.copy_id && !needsSelection && field.value.trim());
}
field.oninput = () => {
  if (!activeRequest) $("send").disabled = busy || !canSubmit();
};
field.onkeydown = event => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing && event.keyCode !== 229) {
    event.preventDefault();
    if (!activeRequest) $("composer").requestSubmit();
  }
};
document.onkeydown = event => {
  if (approval.open || library.open || $("reader").open) return;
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

function chatTitle(id, title) {
  if (state.default_title && id === state.session_id) return tr("新会话", "New chat");
  return title || ui.newChat;
}

function renderSessions() {
  const query = $("filter").value.trim().toLowerCase();
  const matches = state.sessions.filter(s =>
    [chatTitle(s.id, s.title), s.project].join(" ").toLowerCase().includes(query));
  const buttons = matches.map(session => {
    const button = el("button");
    const title = chatTitle(session.id, session.title);
    button.append(icon("message"), el("span", title));
    button.title = [session.project, title].filter(Boolean).join(" / ");
    if (session.id === state.session_id) button.setAttribute("aria-current", "page");
    button.onclick = () => change("load", session.id);
    return button;
  });
  if (needsSelection) {
    // 其他标签页可能已切换到未保存的对话。只读取工作台现状，避免先写入再切换。
    const current = el("button", ui.activeChat, "secondary");
    current.onclick = () => change();
    buttons.unshift(current);
  }
  const empty = state.sessions_unavailable ? ui.listUnavailable : query ? ui.noMatch : ui.noHistory;
  $("sessions").replaceChildren(...(buttons.length ? buttons : [el("p", empty)]));
}
$("filter").oninput = () => { if (state) renderSessions(); };

function renderMetadata() {
  $("title").textContent = chatTitle(state.session_id, state.title);
  const current = state.sessions.find(s => s.id === state.session_id);
  $("workspace").textContent = current?.project || (state.career ? ui.careerWorkspace : ui.localWorkspace);
  $("warnings").textContent = state.warnings.join("\n");
  $("warnings").hidden = !state.warnings.length;
  renderSessions();
}

function applyLanguage(language) {
  const old = { ...ui };
  setLanguage(language);
  applyLabels();
  $("language").lang = tr("en", "zh-CN");
  saveHint(hintKey);
  // 只刷新已知的界面提示，不能改写服务器返回的具体错误或对话文本。
  const recovery = $("recovery-title");
  for (const key of ["saveConflict", "unsavedLocal", "checkCopy"]) {
    if (recovery.textContent === old[key]) recovery.textContent = ui[key];
  }
  relabelMessages(messages);
}

$("language").onclick = async () => {
  if (busy || !state || approval.open || library.open || $("reader").open) return;
  busy = true;
  actions();
  try {
    const language = tr("en", "zh");
    const next = await api("language", { language, expected_session_id: state.session_id });
    if (next.language !== language) throw new Error(ui.languageFailed);
    // 只切换文案，不重载会话。已读取的历史、草稿、未保存标识和工具展开状态留在原处。
    const follow = atBottom();
    state.language = language;
    state.warnings = next.warnings ?? state.warnings;
    applyLanguage(language);
    renderMetadata();
    showPlan(state.plan);
    if (!$("welcome").hidden) welcome(state.career);
    $("activity").textContent = needsSelection ? ui.selectChat : "";
    if (follow && messages.childElementCount) bottom();
    else viewport.onscroll();
  } catch (error) {
    notice(error.status ? error.message : ui.languageFailed);
  } finally {
    busy = false;
    actions();
  }
};

function atBottom() {
  return viewport.scrollHeight - viewport.scrollTop - viewport.clientHeight < 48;
}
function bottom() {
  viewport.scrollTop = viewport.scrollHeight;
  $("latest").hidden = true;
}
$("latest").onclick = bottom;
viewport.onscroll = () => { $("latest").hidden = atBottom() || !messages.childElementCount; };

function render(next, keepHistory = false) {
  const follow = !keepHistory || atBottom();
  const scrollTop = viewport.scrollTop;
  let common = 0;
  if (keepHistory) {
    // position 是原始历史中的坐标。仅用可见行数会漏算工具调用等隐藏消息。
    const older = state.messages.filter(item => item.position < next.before);
    next.messages = older.concat(next.messages);
    next.before = Math.min(state.before, next.before);
    common = older.length;
    while (common < state.messages.length && common < next.messages.length) {
      const old = state.messages[common];
      const row = next.messages[common];
      if (old.position !== row.position || old.role !== row.role ||
          old.name !== row.name || old.content !== row.content) break;
      if (old.status && !row.status) row.status = old.status;
      if (old.status !== row.status) break;
      common++;
    }
  }
  // 保留相同前缀的 DOM、展开状态和选择，仅替换本轮临时预览及变化的消息。
  const opened = [];
  while (messages.childElementCount > common) {
    const last = messages.lastElementChild;
    if (last.matches(".trace")) opened.push(last.open);
    last.remove();
  }
  if (!state || next.language !== state.language) applyLanguage(next.language || "zh");
  if (next.copy_id && next.copy_id !== state?.copy_id) {
    $("recovery-title").textContent = ui.checkCopy;
  }
  if (next.save_id !== state?.save_id) saveHint();
  state = next;
  $("models").replaceChildren(...state.models.map(name => new Option(name, name)));
  $("models").value = state.model;
  $("reports").hidden = !state.career;
  renderMetadata();
  showPlan(state.plan);
  $("earlier").hidden = !state.before;
  for (const item of state.messages.slice(common)) {
    const node = message(item);
    if (keepHistory && item.role === "tool" && opened.pop()) node.open = true;
    messages.append(node);
  }
  $("welcome").hidden = Boolean(state.messages.length || state.before);
  if (!$("welcome").hidden) {
    welcome(state.career);
    viewport.scrollTop = 0;
  } else if (follow) bottom();
  else viewport.scrollTop = scrollTop;
  viewport.onscroll();
}

const olderPage = before => api("history", { before, expected_session_id: state.session_id });

async function syncHistory() {
  const next = await api("state");
  if (next.session_id !== state.session_id) {
    requireSelection(ui.switched);
    return;
  }
  // 大量工具调用可能使单轮跨越数个分页。补足缺口后再合并，避免截断或重复。
  const end = (state.messages.at(-1)?.position ?? -1) + 1;
  while (next.before > end) {
    const page = await olderPage(next.before);
    if (page.before >= next.before) throw new Error(ui.invalidPage);
    next.messages = page.messages.concat(next.messages);
    next.before = page.before;
  }
  render(next, true);
}

const drafts = new Map();
async function checkCopyResult() {
  // 响应可能在写入后才失败。只刷新可选会话，不能猜测新会话就是本次副本。
  const current = await api("state").catch(() => null);
  if (!current) {
    notice(ui.unknownCopy);
  } else if (current.session_id !== state.session_id || current.copy_id !== state.copy_id) {
    state.sessions = current.sessions;
    requireSelection(ui.expiredCopy);
  } else {
    notice(ui.copyFailed);
  }
}

function savedMetadata(next) {
  // 不重建对话、折叠工具或重新打开会话，保留翻页位置和输入框选区。
  delete state.save_id;
  state.unsaved = false;
  state.title = next.title;
  state.default_title = next.default_title;
  if (next.sessions) {
    state.sessions = next.sessions;
    state.sessions_unavailable = false;
  }
  const current = state.sessions.find(item => item.id === state.session_id);
  if (current) current.title = next.title;
  renderMetadata();
}

async function checkSaveResult() {
  // 写入后响应可能丢失。只读取状态，不自动重试或接受其他轮次的保存标识。
  const current = await api("state").catch(() => null);
  if (!current) {
    saveHint("unknownSave");
  } else if (current.session_id !== state.session_id || current.save_id !== state.save_id) {
    state.sessions = current.sessions;
    requireSelection(ui.saveChanged);
  } else {
    saveHint("checkSpace");
  }
}

async function change(action, value) {
  const copying = action === "save-copy";
  const saving = action === "save";
  if (busy || (copying && (!state?.copy_id || needsSelection))) return;
  if (saving && (!state?.save_id || state.copy_id || needsSelection)) return;
  const source = state?.session_id;
  const draft = field.value;
  let feedback = "";
  busy = true;
  if (saving) $("activity").textContent = ui.saving;
  else notice();
  actions();
  try {
    if (source) drafts.set(source, draft);
    const next = await api("state", {
      action, value, expected_session_id: action && !needsSelection ? source : undefined,
      copy_id: copying ? state.copy_id : undefined,
      save_id: saving ? state.save_id : undefined,
    });
    if (saving) {
      if (next.session_id !== source) {
        requireSelection(ui.switched);
        return;
      }
      savedMetadata(next);
      feedback = next.saved ? ui.saved : ui.unchanged;
      if (!next.sessions) feedback += ui.refreshFailed;
      return;
    }
    if (action === "model") {
      if (next.session_id !== state.session_id) {
        requireSelection(ui.switched);
        return;
      }
      state.model = next.model;
      state.models = next.models;
      $("models").replaceChildren(...state.models.map(name => new Option(name, name)));
      $("models").value = state.model;
      return;
    }
    needsSelection = false;
    if (source) {
      $("filter").value = "";
      $("plan").open = false;
      if (mobile.matches) sidebar(false);
    }
    if (copying) {
      drafts.delete(source);
      drafts.set(next.session_id, draft);
      notice(ui.copied);
    }
    render(next);
    field.value = drafts.get(state.session_id) || "";
  } catch (error) {
    if (error.status === 409 && error.copyId && source && error.sessionId === source) {
      offerCopy(error.copyId, saving ? ui.saveConflict : ui.unsavedLocal);
    } else if (copying) await checkCopyResult();
    else if (state && error.status === 409) requireSelection(error.message);
    else if (saving) await checkSaveResult();
    else notice(error.message);
    if (state) $("models").value = state.model;
    else {
      const retry = el("button", ui.reconnect, "secondary");
      retry.onclick = () => change();
      $("sessions").replaceChildren(retry);
    }
  } finally {
    busy = false;
    $("activity").textContent = !state ? ui.connectionFailed : needsSelection ? ui.selectChat : feedback;
    actions();
    if (!state) $("sessions").inert = false;
    if (action && !saving && !mobile.matches && !needsSelection) field.focus({ preventScroll: true });
  }
}
$("new").onclick = () => change("new");
$("retry-save").onclick = () => change("save");
$("save-copy").onclick = () => change("save-copy");
$("models").onchange = () => change("model", $("models").value);
$("earlier").onclick = async () => {
  if (busy || !state.before) return;
  busy = true;
  actions();
  try {
    const page = await olderPage(state.before);
    const height = viewport.scrollHeight;
    messages.prepend(...page.messages.map(message));
    state.messages = page.messages.concat(state.messages);
    state.before = page.before;
    $("earlier").hidden = !page.before;
    viewport.scrollTop += viewport.scrollHeight - height;
  } catch (error) {
    if (error.status === 409) requireSelection(error.message);
    else notice(error.message);
  } finally {
    busy = false;
    actions();
  }
};

function closeApproval() {
  confirmation = undefined;
  if (approval.open) approval.close();
  approval.classList.remove("full-view");
  $("confirm-preview").replaceChildren();
}
function lockApproval(locked) {
  for (const id of ["approve", "reject", "stop-turn"]) $(id).disabled = locked;
}
function approvalError(message) {
  const alert = approval.querySelector("p");
  alert.textContent = message;
  alert.hidden = false;
  lockApproval(false);
  $("reject").focus();
}
function ask(event) {
  closeReader();
  closeApproval();
  confirmation = event.id;
  approval.querySelector("strong").textContent = event.name;
  approvalPreview(event);
  approval.querySelector("p").hidden = true;
  // 停止请求可能已发出，迟到的确认事件不能重新启用授权按钮。
  lockApproval(stoppingRequest === activeRequest);
  approval.showModal();
}
async function decide(allow) {
  if (!approval.open || $("approve").disabled) return;
  const id = confirmation;
  lockApproval(true);
  try {
    await api("confirm", { id, allow });
    if (id === confirmation) closeApproval();
  } catch (error) {
    if (id !== confirmation || stoppingRequest) return;
    approvalError(error.message);
  }
}
$("reject").onclick = () => decide(false);
$("approve").onclick = () => decide(true);
$("stop-turn").onclick = () => {
  if (approval.open && !$("stop-turn").disabled) return cancel();
};
approval.oncancel = event => {
  event.preventDefault();
  if (!shrinkApproval()) decide(false);
};
$("reader-stop").onclick = () => { closeReader(); cancel(); };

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

async function stream(prompt, requestId) {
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
    const response = await request("chat", {
      prompt, request_id: requestId, expected_session_id: state.session_id,
    });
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
        if (stoppingRequest !== requestId) $("activity").textContent = ui.calling + event.name;
      } else if (event.type === "result") {
        // 工具串行执行。后端超时拒绝也会产生 result，不能让旧审批继续可点。
        closeApproval();
        const trace = traces.get(event.id);
        if (trace) updateTrace(trace, event);
        else messages.append(message({ ...event, role: "tool" }));
        if (stoppingRequest !== requestId) $("activity").textContent = ui.processing;
      } else if (event.type === "plan") showPlan(event.plan);
      else if (event.type === "confirm") ask(event);
      else if (event.type === "error" || event.type === "done") return event;
      if (follow) bottom();
    }
    throw new Error(ui.streamInterrupted);
  } finally {
    flush();
  }
}

async function cancel() {
  const requestId = activeRequest;
  if (!requestId || stoppingRequest === requestId) return;
  stoppingRequest = requestId;
  actions();
  if (approval.open) lockApproval(true);
  $("activity").textContent = ui.stopping;
  try {
    await api("cancel", { request_id: requestId });
    if (activeRequest === requestId) closeApproval();
  } catch (error) {
    if (activeRequest === requestId) {
      stoppingRequest = null;
      if (approval.open) approvalError(ui.stopError + error.message);
      else notice(error.message);
      $("activity").textContent = ui.stopFailed;
      actions();
    }
  }
}

$("composer").onsubmit = async event => {
  event.preventDefault();
  if (activeRequest) return cancel();
  const prompt = field.value;
  if (busy || !canSubmit()) return;
  activeRequest = crypto.randomUUID();
  busy = true;
  let admitted = true;
  $("welcome").hidden = true;
  const preview = message({ role: "user", content: prompt });
  messages.append(preview);
  field.value = "";
  drafts.delete(state.session_id);
  notice();
  $("activity").textContent = ui.working;
  actions();
  bottom();
  try {
    const outcome = await stream(prompt, activeRequest);
    state.unsaved = Boolean(outcome.unsaved);
    state.save_id = outcome.save_id;
    saveHint();
    if (outcome.type === "error" || outcome.status === "cancelled") {
      const needsReview = outcome.restore_prompt === false;
      if (outcome.history_preserved === false && !needsReview) field.value = prompt;
      const review = needsReview ? ui.verifyHistory : "";
      if (outcome.copy_id) {
        offerCopy(outcome.copy_id, outcome.message + review);
      } else {
        const saved = outcome.history_preserved ? ui.historyKept : review;
        notice((outcome.message || statusLabel(outcome.status)) + saved);
      }
    } else if (["budget_exhausted", "step_limit_reached"].includes(outcome.status)) {
      notice(statusLabel(outcome.status));
    }
  } catch (error) {
    // 收到 HTTP 4xx 表示服务端未开始这一轮。连接中断时则不能假设任务未执行。
    if (error.status >= 400 && error.status < 500) {
      admitted = false;
      preview.remove();
      $("welcome").hidden = Boolean(state.messages.length || state.before);
      field.value = prompt;
    }
    if (error.status === 409) requireSelection(error.message);
    else notice(error.message + (admitted ? ui.verifyHistory : ""));
  } finally {
    closeApproval();
    activeRequest = null;
    stoppingRequest = null;
    actions();
    try {
      if (admitted) await syncHistory();
    } catch (error) {
      const pending = state.unsaved ? ui.unsaved : "";
      requireSelection(pending + ui.syncFailed + error.message);
    }
    busy = false;
    $("activity").textContent = needsSelection ? ui.selectChat : "";
    actions();
    if (!mobile.matches && !needsSelection && !$("reader").open) field.focus({ preventScroll: true });
  }
};

let reportRequest = 0;
async function reports(id) {
  const sequence = ++reportRequest;
  const target = $("documents");
  target.textContent = ui.loadingReport;
  if (!library.open) library.showModal();
  try {
    const data = await api("reports", { id });
    if (sequence !== reportRequest || !library.open) return;
    target.replaceChildren();
    if (id) {
      const back = el("button", ui.back);
      back.onclick = () => reports();
      const label = el("span", data.stale ? ui.outdated : statusLabel(data.status));
      label.dataset.tone = data.stale ? "warn" : "ok";
      target.append(back, el("strong", data.title), label, format(data.content));
    } else {
      if (!data.reports.length) target.textContent = ui.noReports;
      for (const report of data.reports) {
        const button = el("button", report.title);
        const label = el("span", report.stale ? ui.stale : statusLabel(report.status));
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
