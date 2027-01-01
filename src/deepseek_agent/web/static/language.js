// 只翻译界面自带的文案。对话、文件名、工具参数等原始内容不参与查找。
let language = "zh";
export const tr = (zh, en) => language === "en" ? en : zh;

const messages = {
  noToken: ["缺少本地连接凭据。请从启动程序打开工作台。", "Open the workspace from the launcher to connect."],
  httpError: ["请求失败，HTTP ", "Request failed with HTTP "],
  selectAgain: [" 请重新选择会话，草稿会保留在原会话中。", " Select a chat again. Your draft stays with its original chat."],
  stop: ["停止生成", "Stop generating"],
  send: ["发送消息", "Send message"],
  newChat: ["新建会话", "New chat"],
  activeChat: ["查看当前活动会话", "View active chat"],
  listUnavailable: ["会话列表暂时无法刷新", "Chat list unavailable"],
  noMatch: ["没有匹配的会话", "No matching chats"],
  noHistory: ["还没有历史会话", "No previous chats"],
  checkCopy: ["本地对话尚未保存，请核对记录", "Local chat unsaved. Check the history."],
  careerWorkspace: ["求职工作区", "Career workspace"],
  localWorkspace: ["本地工作区", "Local workspace"],
  switched: ["工作台已切换会话。", "The active chat has changed."],
  invalidPage: ["历史分页位置无效。", "Invalid chat history position."],
  unknownCopy: ["暂时无法确认另存结果，草稿已保留。请核对会话列表。", "Could not confirm the copy. Your draft is still here. Check the chat list."],
  expiredCopy: ["另存请求已失效，请核对会话列表。", "The copy request expired. Check the chat list."],
  copyFailed: ["副本尚未保存。请检查可用空间和目录权限后重试。", "Copy not saved. Check free space and folder permissions, then try again."],
  unknownSave: ["暂时无法确认保存结果，请保留本机服务并核对会话。", "Save unconfirmed. Keep the local service running and check your chat."],
  saveChanged: ["保存状态已变化，请核对最新记录。", "Save status changed. Check the latest history."],
  checkSpace: ["请检查可用空间和目录权限后重试。", "Check free space and folder permissions, then retry."],
  saving: ["正在保存…", "Saving…"],
  saved: ["会话已保存。", "Chat saved."],
  unchanged: ["当前会话没有待保存的修改。", "No changes to save."],
  refreshFailed: ["会话列表暂时无法刷新。", " Could not refresh the chat list."],
  copied: ["已切换到本地副本。原会话未改动，请核对记录后再发送。", "Switched to the local copy. The original is unchanged. Check the history before sending."],
  saveConflict: ["原会话已变化，未覆盖其他窗口的内容", "Chat changed. Edits in the other window are intact."],
  unsavedLocal: ["本地对话尚未保存，未切换会话", "Local changes unsaved. Still in this chat."],
  reconnect: ["重新连接", "Reconnect"],
  connectionFailed: ["连接失败，请刷新页面重试", "Connection failed. Reload to try again."],
  selectChat: ["请重新选择会话", "Select a chat again"],
  calling: ["正在调用 ", "Running "],
  processing: ["正在整理结果…", "Processing results…"],
  streamInterrupted: ["响应流已中断，请核对会话及工具结果。", "Stream interrupted. Check the chat and tool results."],
  stopping: ["正在停止…", "Stopping…"],
  stopError: ["停止请求未送达。", "Stop request failed. "],
  stopFailed: ["停止请求未送达", "Stop request failed"],
  working: ["正在处理…", "Working…"],
  historyKept: [" 已保留本轮记录，请先核对工具结果。", " This turn was kept. Check the tool results first."],
  verifyHistory: [" 请核对历史及工具结果，避免重复执行。", " Check history and tool results before trying again."],
  unsaved: ["会话尚未保存，请保留本机服务。", "Chat unsaved. Keep the local service running. "],
  syncFailed: ["会话同步失败，请核对本轮结果。", "Chat sync failed. Check this turn’s results. "],
  loadingReport: ["正在读取报告…", "Loading reports…"],
  back: ["← 返回报告列表", "← Back to reports"],
  outdated: ["已过期，相关事实已变更", "Outdated. Related facts changed."],
  noReports: ["还没有报告。可以先在对话中诊断简历。", "No reports yet. Ask for a résumé review in the chat."],
  stale: ["已过期", "Outdated"],
  saveHint: ["请勿停止服务。重试不会重发问题。", "Keep the service running. Retrying won’t resend your message."],
  languageFailed: ["未能确认语言设置，请稍后重试。", "Could not confirm the language setting. Try again later."],
};

export const ui = {};

export function setLanguage(next) {
  if (next !== "zh" && next !== "en") throw new RangeError("Unsupported language");
  language = next;
  for (const [key, labels] of Object.entries(messages)) ui[key] = tr(...labels);
}
setLanguage(language);

// 首次初始化时记录 HTML 中的中文原文，后续只更新显式标记的文本和属性。
export function staticLabels(root) {
  const labels = [];
  for (const [key, attr] of [
    ["data-en", null], ["data-en-label", "aria-label"], ["data-en-placeholder", "placeholder"],
  ]) {
    for (const node of root.querySelectorAll("[" + key + "]")) {
      const zh = attr ? node.getAttribute(attr) : node.textContent;
      labels.push({ node, attr, zh, en: node.getAttribute(key) });
    }
  }
  return () => {
    root.documentElement.lang = tr("zh-CN", "en");
    for (const { node, attr, zh, en } of labels) {
      if (attr) node.setAttribute(attr, tr(zh, en));
      else node.textContent = tr(zh, en);
    }
  };
}
