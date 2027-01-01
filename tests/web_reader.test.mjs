// node --test tests/web_reader.test.mjs。仅用内存中的 DOM 和剪贴板替身。
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";

class Element {
  constructor(tag) {
    this.tag = tag;
    this.dataset = {};
    this.attributes = {};
    this.textContent = "";
    this.children = [];
    this.isConnected = true;
    const classes = new Set();
    this.classList = {
      contains: key => classes.has(key), add: key => classes.add(key), remove: key => classes.delete(key),
    };
  }
  append(...items) {
    for (const item of items) {
      if (typeof item === "string") {
        this.textContent += item;
        continue;
      }
      item.parent = this;
      this.children.push(item);
    }
  }
  replaceChildren(...items) { this.children = []; this.textContent = ""; this.append(...items); }
  after(item) { this.parent.append(item); }
  setAttribute(name, value) { this.attributes[name] = value; }
  dispatchEvent(event) { this["on" + event.type]?.(event); }
  querySelectorAll(selector) {
    const key = /^\[data-([a-z]+)\]$/.exec(selector)[1];
    return this.children.flatMap(child => [
      ...(Object.hasOwn(child.dataset, key) ? [child] : []), ...child.querySelectorAll(selector),
    ]);
  }
  querySelector(selector) {
    for (const child of this.children) {
      if (child.tag === selector || "." + child.className === selector) return child;
      const nested = child.querySelector(selector);
      if (nested) return nested;
    }
  }
  closest() { return null; }
  focus() { document.activeElement = this; }
  showModal() { this.open = true; }
  close() { this.open = false; }
}

const elements = new Map();
const get = id => {
  if (!elements.has(id)) elements.set(id, new Element("div"));
  return elements.get(id);
};
globalThis.document = {
  getElementById: get, createElement: tag => new Element(tag), createElementNS: (_, tag) => new Element(tag),
};
const copies = [];
Object.defineProperty(globalThis, "navigator", {
  value: { clipboard: { writeText: async value => copies.push(value) } },
});
get("reader").append(new Element("pre"));
get("approval").append(get("confirm-preview"));
const asset = name => readFile(new URL("../src/deepseek_agent/web/static/" + name, import.meta.url), "utf8");
const moduleURL = source => "data:text/javascript;base64," + Buffer.from(source).toString("base64");
const languageURL = moduleURL(await asset("language.js"));
const { setLanguage, staticLabels, ui } = await import(languageURL);
const source = (await asset("render.js")).replace("./language.js", languageURL);
const { format, message, updateTrace, approvalPreview, shrinkApproval,
  relabelMessages, statusLabel, welcome, showPlan } = await import(moduleURL(source));

test("静态文案和无障碍标签可以双向切换，不触碰输入内容或未标记的文本", () => {
  const attributes = new Map([
    ["data-en", "Allow once"], ["data-en-label", "Message"], ["aria-label", "输入消息"],
    ["data-en-placeholder", "Type here"], ["placeholder", "在这里输入"],
  ]);
  const input = {
    getAttribute: key => attributes.get(key),
    setAttribute: (key, value) => attributes.set(key, value),
    value: "允许本次 <b>Hello</b>",
  };
  const button = { ...input, textContent: "允许本次" };
  const root = {
    documentElement: {},
    querySelectorAll: selector => selector === "[data-en]" ? [button] : [input],
  };
  const render = staticLabels(root);
  try {
    setLanguage("en");
    render();
    assert.equal(root.documentElement.lang, "en");
    assert.equal(ui.send, "Send message");
    assert.equal(button.textContent, "Allow once");
    assert.equal(attributes.get("aria-label"), "Message");
    assert.equal(attributes.get("placeholder"), "Type here");
    assert.equal(input.value, "允许本次 <b>Hello</b>");
    assert.throws(() => setLanguage("auto"), RangeError);
    assert.equal(ui.send, "Send message");
  } finally {
    setLanguage("zh");
    render();
  }
  assert.equal(root.documentElement.lang, "zh-CN");
  assert.equal(button.textContent, "允许本次");
  assert.equal(attributes.get("aria-label"), "输入消息");
  assert.equal(attributes.get("placeholder"), "在这里输入");
  assert.equal(input.value, "允许本次 <b>Hello</b>");
});

test("实时工具结果和重新载入的历史使用相同的状态标签", () => {
  for (const [status, text, tone] of [
    ["succeeded", "成功", "ok"], ["rejected", "已拒绝", "warn"],
    ["skipped", "已跳过", "warn"], ["result_unknown", "结果待核对", "warn"],
  ]) {
    const item = { role: "tool", name: "read_text_file", status, content: "" };
    const live = message({ ...item, status: "running" });
    live.open = true;
    updateTrace(live, item);
    assert.equal(live.open, true);
    for (const card of [live, message(item)]) {
      const label = card.querySelector("summary").querySelector("span");
      assert.equal(label.textContent, text);
      assert.equal(label.dataset.tone, tone);
      assert.equal(card.querySelector("pre").textContent, "暂无返回内容");
    }
  }
});

test("代码和工具详情保持纯文本，复制不丢换行，Esc 恢复原阅读位置", async () => {
  const content = "\t<img src=x onerror=alert(1)>\n" + "长".repeat(1500) + "\n";
  for (const block of [
    format("```html\n" + content + "```"),
    message({ role: "tool", name: "read_text_file", content, status: "succeeded" }),
  ]) {
    assert.equal(block.querySelector("pre").textContent, content);
    const trigger = block.querySelector(".expand");
    get("viewport").scrollTop = 320;
    trigger.onclick();
    assert.equal(get("reader").open, true);
    assert.equal(get("reader").querySelector("pre").textContent, content);
    await get("reader-copy").querySelector(".copy-text").onclick();
    assert.equal(copies.pop(), content);
    get("viewport").scrollTop = 560;
    get("reader").oncancel({ preventDefault() {} });
    assert.equal(get("reader").open, false);
    assert.equal(document.activeElement, trigger);
    assert.equal(get("viewport").scrollTop, 320);
    assert.equal(get("reader").querySelector("pre").textContent, "");
  }
});

test("补丁保留原始参数，退出全屏不提交审批", () => {
  const modal = get("approval");
  modal.showModal();
  const diff = "-old\n+new\n";
  const detail = "工具说明\n\n" + JSON.stringify({ changes: [], diff });
  approvalPreview({ name: "apply_patch", detail });
  assert.equal(modal.querySelector("pre").textContent, detail);
  modal.querySelector(".expand").onclick();
  modal.querySelector(".diff-switch").onclick();
  assert.equal(modal.querySelector("pre").textContent, diff);
  assert.equal(shrinkApproval(), true);
  assert.equal(modal.open, true);
  assert.equal(shrinkApproval(), false);
  modal.querySelector(".diff-switch").onclick();
  assert.equal(modal.querySelector("pre").textContent, detail);
  approvalPreview({ name: "apply_patch", detail: "说明\n\n旧版内容" });
  assert.equal(modal.querySelector(".diff-switch"), undefined);
  assert.equal(modal.querySelector("pre").textContent, "说明\n\n旧版内容");
});

test("原地切换控件语言，保留工具状态、代码原文、工具名和阅读位置", async t => {
  t.after(() => setLanguage("zh"));
  const content = "代码块\n暂无返回内容\n";
  const container = new Element("div");
  const code = message({ role: "assistant", content: "```\n" + content + "```" });
  const tool = message({ role: "tool", name: "工具结果", content, status: "result_unknown" });
  const user = message({ role: "user", content });
  const empty = message({ role: "tool", name: "read_file", content: "", status: "rejected" });
  container.append(user, code, tool, empty);
  const pre = code.querySelector("pre");
  pre.scrollTop = 90;
  tool.open = true;
  setLanguage("en");
  relabelMessages(container);
  assert.equal(user.textContent, content);
  assert.equal(tool.open, true);
  assert.equal(tool.querySelector(".read-title").textContent, "工具结果");
  assert.equal(tool.querySelector("pre").textContent, content);
  assert.equal(tool.querySelector("summary").querySelector("span").textContent, "Needs review");
  assert.equal(empty.querySelector("pre").textContent, "No output");
  assert.equal(code.querySelector("pre"), pre);
  assert.equal(pre.scrollTop, 90);
  assert.equal(pre.attributes["aria-label"], "Code block");
  assert.equal(code.querySelector(".expand").textContent, "Full screen");
  assert.equal(code.querySelector(".copy-text").attributes["aria-label"], "Copy Code block");
  assert.equal(code.querySelector(".icon").title, "Copy reply");
  code.querySelector(".expand").onclick();
  assert.equal(get("reader-title").textContent, "Code block");
  assert.equal(get("reader").querySelector("pre").textContent, content);
  get("reader-exit").onclick();
  const copy = code.querySelector(".copy-text");
  await copy.onclick();
  assert.equal(copies.pop(), content);
  assert.equal(copy.title, "Copied");
  setLanguage("zh");
  relabelMessages(container);
  assert.equal(copy.title, "已复制");
  assert.equal(code.querySelector(".read-title").textContent, "代码块");
  assert.equal(empty.querySelector("pre").textContent, "暂无返回内容");
  assert.equal(tool.querySelector("summary").querySelector("span").textContent, "结果待核对");
});

test("英文审批的完整参数和修改差异保留原始文字", t => {
  t.after(() => setLanguage("zh"));
  setLanguage("en");
  const modal = get("approval");
  const diff = "-原文\n+修改\n";
  const detail = "Apply a patch\n\n" + JSON.stringify({ diff });
  approvalPreview({ name: "apply_patch", detail });
  assert.equal(modal.querySelector(".read-title").textContent, "Full arguments");
  assert.equal(modal.querySelector("pre").textContent, detail);
  assert.equal(modal.querySelector(".diff-switch").textContent, "View diff");
  modal.querySelector(".expand").onclick();
  modal.querySelector(".diff-switch").onclick();
  assert.equal(modal.querySelector(".read-title").textContent, "Changes");
  assert.equal(modal.querySelector(".expand").textContent, "Exit full screen");
  assert.equal(modal.querySelector("pre").textContent, diff);
  assert.equal(shrinkApproval(), true);
  assert.equal(modal.querySelector(".expand").textContent, "Full screen");
});

test("欢迎页按当前语言填入六个快捷提问，不改已有草稿", t => {
  t.after(() => setLanguage("zh"));
  const draft = "这部分是我的原话";
  const field = get("prompt");
  let inputs = 0;
  field.oninput = () => inputs++;
  for (const career of [true, false]) {
    for (const language of ["en", "zh"]) {
      field.value = draft;
      setLanguage(language);
      welcome(career);
      assert.equal(field.value, draft);
      const buttons = get("suggestions").children;
      assert.equal(buttons.length, 3);
      for (const button of buttons) {
        field.value = draft;
        button.onclick();
        assert.ok(field.value.startsWith(draft + "\n"));
        for (const text of [get("greeting").textContent, get("subtitle").textContent,
          button.querySelector("strong").textContent, button.querySelector("span").textContent,
          field.value.slice(draft.length + 1)]) {
          assert.ok(text);
          assert.equal(/\p{Script=Han}/u.test(text), language === "zh");
        }
      }
    }
  }
  assert.equal(inputs, 12);
});

test("英文计划标题和步骤状态不影响步骤原文", t => {
  t.after(() => setLanguage("zh"));
  setLanguage("en");
  const box = get("plan");
  box.append(new Element("summary"), new Element("ol"));
  const steps = [{ status: "completed", step: "已完成" }, { status: "in_progress", step: "进行中" }];
  showPlan({ steps });
  assert.equal(box.querySelector("summary").textContent, "Plan · 1/2");
  assert.equal(box.querySelector("li").textContent, "已完成");
  assert.equal(box.querySelector("span").textContent, "Completed");
  assert.equal(statusLabel("rejected"), "Rejected");
  assert.equal(statusLabel("step_limit_reached"), "Step limit reached");
  assert.equal(statusLabel("custom"), "custom");
});
