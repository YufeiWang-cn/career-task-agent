/* 只创建 DOM 节点。模型输出和用户输入都不能生成 HTML、链接、事件或样式。 */
import { tr } from "./language.js";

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

// 只更新控件文案。翻页加载的消息、工具原文和代码选区都留在原节点中。
const labels = new WeakMap();
function bindLabel(node, refresh) {
  node.dataset.relabel = "";
  labels.set(node, refresh);
  refresh();
}

export function relabelMessages(container) {
  for (const node of container.querySelectorAll("[data-relabel]")) labels.get(node)?.();
}

const statuses = {
  draft: ["草稿", "Draft"], accepted: ["已接受", "Accepted"], rejected: ["已拒绝", "Rejected"],
  pending: ["待处理", "Pending"], in_progress: ["进行中", "In progress"],
  completed: ["已完成", "Completed"], failed: ["失败", "Failed"], skipped: ["已跳过", "Skipped"],
  waiting_user: ["等你回复", "Awaiting reply"], succeeded: ["成功", "Succeeded"],
  result_unknown: ["结果待核对", "Needs review"], step_limit_reached: ["已达到步数上限", "Step limit reached"],
  budget_exhausted: ["本轮模型调用额度已用完", "Model call limit reached for this turn"],
  cancelled: ["已停止", "Stopped"], running: ["执行中", "Running"],
};
export const statusLabel = status => Object.hasOwn(statuses, status) ? tr(...statuses[status]) : status;

export function showPlan(plan) {
  const box = $("plan");
  box.hidden = !plan?.steps?.length;
  if (box.hidden) {
    box.open = false;
    return;
  }
  const done = plan.steps.filter(item => item.status === "completed").length;
  const title = plan.kind === "proposal" ? tr("规划方案", "Proposed plan")
    : tr("执行计划", "Plan") + " · " + done + "/" + plan.steps.length;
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
      body.append(readout(() => tr("代码块", "Code block"), part));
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

function copyButton(content, title) {
  const button = el("button", null, title ? "copy-text" : "icon");
  let feedback;
  function refresh() {
    if (feedback === "copied") {
      button.title = tr("已复制", "Copied");
      button.textContent = title ? button.title : "✓";
    } else if (feedback === "failed") {
      button.title = tr("复制失败，请手动选择文本", "Copy failed. Select the text manually.");
      button.textContent = title ? tr("复制失败", "Copy failed") : "×";
    } else {
      button.replaceChildren(icon("copy"));
      if (title) button.append(tr("复制", "Copy"));
      button.title = title ? tr("复制", "Copy ") + title() : tr("复制回复", "Copy reply");
    }
    button.setAttribute("aria-label", button.title);
  }
  bindLabel(button, refresh);
  button.onclick = async () => {
    button.disabled = true;
    try {
      await navigator.clipboard.writeText(content);
      feedback = "copied";
    } catch {
      feedback = "failed";
    }
    refresh();
    setTimeout(() => {
      feedback = undefined;
      refresh();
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
  $("reader-title").textContent = title();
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
  expand.onclick = () => onExpand ? onExpand(expand) : openReader(title, content, expand);
  const label = el("span", null, "read-title");
  tools.append(label, copyButton(content, title), expand);
  const text = el("pre", content);
  text.tabIndex = 0;
  text.setAttribute("role", "region");
  bindLabel(tools, () => {
    label.textContent = title();
    text.setAttribute("aria-label", label.textContent);
    expand.replaceChildren(icon("expand"), tr("全屏查看", "Full screen"));
  });
  block.append(tools, text);
  return block;
}

export function shrinkApproval() {
  const approval = $("approval");
  if (!approval.classList.contains("full-view")) return false;
  approval.classList.remove("full-view");
  const expand = approval.querySelector(".expand");
  expand.replaceChildren(icon("expand"), tr("全屏查看", "Full screen"));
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
    const title = () => patch ? tr("修改差异", "Changes") : tr("完整参数", "Full arguments");
    const block = readout(title, patch ? diff : event.detail, expand => {
      if (shrinkApproval()) return;
      approval.classList.add("full-view");
      expand.replaceChildren(icon("close"), tr("退出全屏", "Exit full screen"));
      block.querySelector("pre").focus({ preventScroll: true });
    });
    if (approval.classList.contains("full-view")) {
      block.querySelector(".expand").replaceChildren(icon("close"), tr("退出全屏", "Exit full screen"));
    }
    if (typeof diff === "string" && diff) {
      const switcher = el("button", patch ? tr("完整参数", "Full arguments") : tr("查看差异", "View diff"), "diff-switch");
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
  const label = el("span");
  if (item.status === "succeeded") label.dataset.tone = "ok";
  else if (item.status && item.status !== "running") label.dataset.tone = "warn";
  const summary = el("summary");
  const title = () => item.name || tr("工具结果", "Tool result");
  const content = item.content ? readout(title, item.content) : el("pre");
  bindLabel(summary, () => {
    label.textContent = statusLabel(item.status);
    summary.replaceChildren(icon("terminal"), title(), label);
    if (!item.content) content.textContent = item.status === "running"
      ? tr("正在等待工具返回…", "Waiting for the tool…") : tr("暂无返回内容", "No output");
  });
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

const tasks = () => [
  ["folder", tr("了解项目", "Explore the project"), tr("梳理目录与核心模块", "Map folders and core modules"),
    tr("请先只读查看当前工作区，说明项目结构、入口和核心模块之间的关系。",
      "Read the workspace without editing it. Explain how the project is organized and how its entry points and core modules fit together.")],
  ["code", tr("审查代码", "Review code"), tr("找出潜在问题与修复方法", "Find issues and suggest fixes"),
    tr("请审查下面的代码，按影响程度给出可复现的问题和修复建议。\n",
      "Review the code below. List reproducible issues in order of impact and suggest fixes.\n")],
  ["list", tr("制定计划", "Make a plan"), tr("把目标拆成可验证的步骤", "Break the goal into checkable steps"),
    tr("请把下面的目标拆成可执行的步骤，并为每一步列出验证方法。先只给计划。\n",
      "Break the goal below into steps and explain how to verify each one. Start with the plan only.\n")],
];
const careerTasks = () => [
  ["report", tr("诊断简历", "Review my résumé"), tr("检查内容与表达", "Check content and wording"),
    tr("请结合我的简历，优先指出三项可以改进的问题。\n", "Review my résumé and identify the three most important improvements.\n")],
  ["message", tr("梳理经历", "Describe my work"), tr("从课程和项目开始访谈", "Start with courses and projects"),
    tr("请通过访谈帮我整理真实的项目经历，每次最多问三个问题。",
      "Interview me about my actual project experience. Ask at most three questions at a time.")],
  ["list", tr("匹配岗位", "Assess a role"), tr("评估岗位要求和能力差距", "Compare skills with requirements"),
    tr("请结合我的简历，分析与以下岗位的匹配依据和差距。\n",
      "Using my résumé, show where I match the role below and where I have gaps. Cite the evidence.\n")],
];

export function welcome(career) {
  $("greeting").textContent = career ? tr("今天想为求职做点什么？", "What role are you preparing for?")
    : tr("今天想一起完成什么？", "What would you like to do?");
  $("subtitle").textContent = career
    ? tr("贴入简历或岗位描述，也可以从一段项目经历开始。", "Paste a résumé or job description, or start with a project.")
    : tr("说说你的目标，或选择一个任务开始。", "Describe your goal or choose a task to get started.");
  $("suggestions").replaceChildren(...(career ? careerTasks() : tasks()).map(([name, title, caption, prompt]) => {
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
