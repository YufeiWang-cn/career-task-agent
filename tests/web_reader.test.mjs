// node --test tests/web_reader.test.mjs。仅用内存中的 DOM 和剪贴板替身。
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";

class Element {
  constructor(tag) {
    this.tag = tag;
    this.dataset = {};
    this.children = [];
    this.isConnected = true;
    const classes = new Set();
    this.classList = {
      contains: key => classes.has(key), add: key => classes.add(key), remove: key => classes.delete(key),
    };
  }
  append(...items) {
    for (const item of items) {
      if (typeof item === "string") continue;
      item.parent = this;
      this.children.push(item);
    }
  }
  replaceChildren(...items) { this.children = []; this.append(...items); }
  after(item) { this.parent.append(item); }
  setAttribute() {}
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
const source = await readFile(new URL("../src/deepseek_agent/web/static/render.js", import.meta.url));
const { format, message, updateTrace, approvalPreview, shrinkApproval } =
  await import("data:text/javascript;base64," + source.toString("base64"));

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
