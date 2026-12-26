/* 只创建 DOM 节点。模型输出和用户输入都不能生成 HTML、链接、事件或样式。 */
export const $ = id => document.getElementById(id);
export function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

export function icon(name) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  const use = document.createElementNS(ns, "use");
  use.setAttribute("href", "#" + name);
  svg.setAttribute("aria-hidden", "true");
  svg.append(use);
  return svg;
}

const statuses = {
  draft: "草稿", accepted: "已接受", rejected: "已拒绝", pending: "待处理",
  in_progress: "进行中", completed: "已完成", failed: "失败", skipped: "已跳过",
  waiting_user: "等你回复", succeeded: "成功", result_unknown: "结果待核对",
  step_limit_reached: "已达到步数上限", budget_exhausted: "本轮模型调用额度已用完",
  cancelled: "已停止", running: "执行中",
};
export const statusLabel = status => Object.hasOwn(statuses, status) ? statuses[status] : status;

export function showPlan(plan) {
  const box = $("plan");
  box.hidden = !plan?.steps?.length;
  if (box.hidden) {
    box.open = false;
    return;
  }
  const done = plan.steps.filter(item => item.status === "completed").length;
  const title = plan.kind === "proposal" ? "规划方案" : "执行计划 · " + done + "/" + plan.steps.length;
  box.querySelector("summary").replaceChildren(icon("list"), title);
  const items = plan.steps.map(item => {
    const row = el("li");
    const label = el("span", statusLabel(item.status));
    if (item.status === "completed") row.dataset.tone = "ok";
    if (item.status === "failed") row.dataset.tone = "warn";
    row.append(label, item.step);
    return row;
  });
  box.querySelector("ol").replaceChildren(...items);
}

// 完整消息才做有限 Markdown 解析。流式阶段直接追加文本，不重复扫描整个回复。
export function format(text) {
  const body = el("div", null, "body");
  const parts = text.split(/^\x60{3}[^\n]*\n?/gm);
  parts.forEach((part, index) => {
    if (index % 2) {
      body.append(readout("代码块", part));
      return;
    }
    const tokens = /^(#{1,6})[ \t]+(.+)$|\*\*([^*\n]+)\*\*|\x60([^\x60\n]+)\x60/gm;
    let offset = 0;
    for (const match of part.matchAll(tokens)) {
      if (offset < match.index) body.append(part.slice(offset, match.index));
      if (match[1]) body.append(el("b", match[2]));
      else if (match[3]) body.append(el("strong", match[3]));
      else body.append(el("code", match[4]));
      offset = match.index + match[0].length;
    }
    if (offset < part.length) body.append(part.slice(offset));
  });
  return body;
}

function copyButton(content, label = "回复") {
  const button = el("button", null, label === "回复" ? "icon" : "copy-text");
  button.append(icon("copy"));
  if (label !== "回复") button.append("复制");
  button.title = "复制" + label;
  button.setAttribute("aria-label", button.title);
  button.onclick = async () => {
    const title = "复制" + label;
    button.disabled = true;
    try {
      await navigator.clipboard.writeText(content);
      button.textContent = label === "回复" ? "✓" : "已复制";
      button.title = "已复制";
    } catch {
      button.textContent = label === "回复" ? "×" : "复制失败";
      button.title = "复制失败，请手动选择文本";
    }
    button.setAttribute("aria-label", button.title);
    setTimeout(() => {
      button.replaceChildren(icon("copy"));
      if (label !== "回复") button.append("复制");
      button.title = title;
      button.setAttribute("aria-label", title);
      button.disabled = false;
    }, 1600);
  };
  return button;
}

// 全屏查看使用独立的文本副本。原始节点不离开对话，滚动与工具展开状态均保留。
export function closeReader() {
  const reader = $("reader");
  if (!reader.open) return;
  reader.close();
  reader.oncancel = $("reader-exit").onclick = null;
  reader.querySelector("pre").textContent = "";
  $("reader-copy").replaceChildren();
  $("reader-title").textContent = "";
}

function openReader(title, content, trigger) {
  const reader = $("reader");
  const source = trigger.closest("dialog") || $("viewport");
  const top = source.scrollTop;
  $("reader-title").textContent = title;
  $("reader-copy").replaceChildren(copyButton(content, title));
  const text = reader.querySelector("pre");
  text.textContent = content;
  function exit() {
    closeReader();
    if (trigger.isConnected) trigger.focus({ preventScroll: true });
    source.scrollTop = top;
  }
  $("reader-exit").onclick = exit;
  reader.oncancel = event => { event.preventDefault(); exit(); };
  reader.showModal();
  text.focus({ preventScroll: true });
  text.scrollTop = text.scrollLeft = 0;
}

function readout(title, content, onExpand) {
  const block = el("div", null, "readout");
  const tools = el("div", null, "read-tools");
  const expand = el("button", null, "expand");
  expand.append(icon("expand"), "全屏查看");
  expand.onclick = () => onExpand ? onExpand(expand) : openReader(title, content, expand);
  tools.append(el("span", title, "read-title"), copyButton(content, title), expand);
  const text = el("pre", content);
  text.tabIndex = 0;
  text.setAttribute("role", "region");
  text.setAttribute("aria-label", title);
  block.append(tools, text);
  return block;
}

export function shrinkApproval() {
  const approval = $("approval");
  if (!approval.classList.contains("full-view")) return false;
  approval.classList.remove("full-view");
  const expand = approval.querySelector(".expand");
  expand.replaceChildren(icon("expand"), "全屏查看");
  expand.focus({ preventScroll: true });
  return true;
}

export function approvalPreview(event) {
  const approval = $("approval");
  const preview = $("confirm-preview");
  // 始终保留未经修改的工具说明和参数。补丁的独立视图只解码后端生成的 diff。
  let diff;
  if (event.name === "apply_patch") {
    const split = event.detail.indexOf("\n\n");
    try {
      if (split >= 0) diff = JSON.parse(event.detail.slice(split + 2))?.diff;
    } catch { /* 旧版或无法解析的参数仍可阅读完整原文。 */ }
  }
  function show(patch) {
    const block = readout(patch ? "修改差异" : "完整参数", patch ? diff : event.detail, expand => {
      if (shrinkApproval()) return;
      approval.classList.add("full-view");
      expand.replaceChildren(icon("close"), "退出全屏");
      block.querySelector("pre").focus({ preventScroll: true });
    });
    if (approval.classList.contains("full-view")) {
      block.querySelector(".expand").replaceChildren(icon("close"), "退出全屏");
    }
    if (typeof diff === "string" && diff) {
      const switcher = el("button", patch ? "完整参数" : "查看差异", "diff-switch");
      switcher.onclick = () => {
        show(!patch);
        preview.querySelector(".diff-switch").focus({ preventScroll: true });
      };
      block.querySelector(".read-title").after(switcher);
    }
    preview.replaceChildren(block);
  }
  show(false);
}

export function updateTrace(node, item) {
  const label = el("span", statusLabel(item.status));
  if (item.status === "succeeded") label.dataset.tone = "ok";
  else if (item.status && item.status !== "running") label.dataset.tone = "warn";
  const summary = el("summary");
  summary.append(icon("terminal"), item.name || "工具结果", label);
  const content = item.content ? readout(item.name || "工具结果", item.content)
    : el("pre", item.status === "running" ? "正在等待工具返回…" : "暂无返回内容");
  node.replaceChildren(summary, content);
}

export function message(item) {
  if (item.role === "user") return el("article", item.content, "user");
  if (item.role === "tool") {
    const node = el("details", null, "trace");
    updateTrace(node, item);
    return node;
  }
  const article = el("article", null, "assistant");
  article.append(icon("mark"), format(item.content || ""));
  if (item.content) article.append(copyButton(item.content));
  return article;
}

const tasks = [
  ["folder", "了解项目", "梳理目录与核心模块", "请先只读查看当前工作区，说明项目结构、入口和核心模块之间的关系。"],
  ["code", "审查代码", "找出潜在问题与修复方法", "请审查下面的代码，按影响程度给出可复现的问题和修复建议。\n"],
  ["list", "制定计划", "把目标拆成可验证的步骤", "请把下面的目标拆成可执行的步骤，并为每一步列出验证方法。先只给计划。\n"],
];
const careerTasks = [
  ["report", "诊断简历", "检查内容与表达", "请结合我的简历，优先指出三项可以改进的问题。\n"],
  ["message", "梳理经历", "从课程和项目开始访谈", "请通过访谈帮我整理真实的项目经历，每次最多问三个问题。"],
  ["list", "匹配岗位", "评估岗位要求和能力差距", "请结合我的简历，分析与以下岗位的匹配依据和差距。\n"],
];

export function welcome(career) {
  $("greeting").textContent = career ? "今天想为求职做点什么？" : "今天想一起完成什么？";
  $("subtitle").textContent = career ? "贴入简历或岗位描述，也可以从一段项目经历开始。" : "说说你的目标，或选择一个任务开始。";
  $("suggestions").replaceChildren(...(career ? careerTasks : tasks).map(([name, title, caption, prompt]) => {
    const button = el("button");
    button.append(icon(name), icon("angle"), el("strong", title), el("span", caption));
    button.onclick = () => {
      const field = $("prompt");
      field.value = field.value ? field.value + "\n" + prompt : prompt;
      field.dispatchEvent(new Event("input"));
      field.focus();
    };
    return button;
  }));
}
