using System.Windows;

namespace CareerTaskLegacy
{
    // One workspace per process. Changes are disabled while a request is in flight.
    internal static class UiText
    {
        internal static bool English;

        private static string Pick(string zh, string en) { return English ? en : zh; }

        // WPF resource references update existing message headings without replacing their text boxes.
        internal static void Apply(ResourceDictionary resources)
        {
            resources["Brand"] = Pick("职行助手", "CareerTask");
            resources["Edition"] = Pick("CareerTask Legacy", "Legacy edition");
            resources["Switch"] = Pick("English", "简体中文");
            resources["SwitchHelp"] = Pick("切换到英文，仅记住语言选择", "Switch to Chinese. Only your language preference is saved.");
            resources["CheckUpdates"] = Pick("检查更新", "Check for updates");
            resources["CheckHelp"] = Pick("仅在点击后匿名检查 GitHub 官方稳定版", "Check GitHub anonymously for a stable release on request.");
            resources["AboutLabel"] = Pick("关于与卸载", "About & uninstall");
            resources["NewChat"] = Pick("＋  新对话", "＋  New chat");
            resources["NewHelp"] = Pick("清空当前模式的内容，另一个模式不受影响", "Clear only the current chat, leaving the other mode untouched.");
            resources["Mode"] = Pick("对话模式", "Chat mode");
            resources["Clear"] = Pick("清除", "Clear");
            resources["ClearHelp"] = Pick("从本次会话中清除密钥", "Remove the key from this session.");
            resources["KeyPlaceholder"] = Pick("在此粘贴密钥", "Paste your key here");
            resources["KeyHint"] = Pick("仅本次运行使用，退出即清除。", "Cleared when you quit.");
            resources["CopyLabel"] = Pick("复制回复", "Copy reply");
            resources["StartHint"] = Pick("选择一个起点，补充你的情况后再发送。", "Pick a prompt, then add your details before sending.");
            resources["Stop"] = Pick("停止", "Stop");
            resources["Question"] = Pick("输入问题", "Enter your question");
            resources["SendLabel"] = Pick("发送  ↑", "Send  ↑");
            resources["Privacy"] = Pick("发送时，问题和本模式近期对话将提交给 DeepSeek 官方接口，可能产生费用。请先去除敏感信息。", "DeepSeek receives your question and recent messages from this chat. Charges may apply. Remove sensitive details before sending.");
            resources["TemporaryRole"] = Pick("临时回复 · 已截断，未加入对话历史", "Partial reply · Cut short and excluded from chat history");
            resources["UserRole"] = Pick("你", "You");
        }

        internal static string Title { get { return Pick("职行助手 CareerTask 兼容版（实验性）", "CareerTask Legacy (experimental)"); } }
        internal static string StartupError { get { return Pick(
            "启动或运行失败。请确认系统已安装 .NET Framework 4.8，并重新启动应用。",
            "CareerTask could not run. Check that .NET Framework 4.8 is installed, then restart the app."); } }
        internal static string Badge { get { return Pick("实验性兼容版  ·  ", "Experimental  ·  "); } }
        internal static string ModelHint { get { return Pick("仅本次运行", "This session only"); } }
        internal static string TemporaryLanguage { get { return Pick(
            "本次已切换语言。无法保存语言设置，下次启动时请重新选择。",
            "Language changed for this session. The setting could not be saved."); } }
        internal static string Ready { get { return Pick(
            "在左侧填入你的 DeepSeek API Key，即可开始对话。",
            "Enter your DeepSeek API key on the left to start chatting."); } }
        internal static string KeyCleared { get { return Pick("已清除密钥。", "API key cleared."); } }
        internal static string NoKey { get { return Pick("请先填写左侧的 API Key。", "Enter your API key on the left."); } }
        internal static string KeyReady { get { return Pick(
            "准备就绪。发送前请核对问题和本模式的近期对话。",
            "Ready. Check your question and recent messages before sending."); } }
        internal static string Counter { get { return Pick("Ctrl + Enter 发送     ", "Ctrl + Enter to send     "); } }
        internal static string Career { get { return Pick("求职对话", "Career"); } }
        internal static string General { get { return Pick("通用对话", "General"); } }
        internal static string CareerHero { get { return Pick("今天想为求职做点什么？", "How can I help with your job search?"); } }
        internal static string GeneralHero { get { return Pick("今天想聊什么？", "What’s on your mind?"); } }
        internal static string CareerInput { get { return Pick(
            "输入问题，或粘贴去掉敏感信息的简历文字…",
            "Ask a question or paste your résumé without sensitive details…"); } }
        internal static string GeneralInput { get { return Pick("输入问题，按 Enter 换行…", "Ask a question. Press Enter for a new line…"); } }
        internal static string Draft { get { return Pick(" · 草稿", " · Draft"); } }
        internal static string BothDrafts { get { return Pick("求职和通用对话都有未发送的草稿。", "Both chats have unsent drafts."); } }
        internal static string CareerDraft { get { return Pick("求职对话有未发送的草稿。", "Your career chat has an unsent draft."); } }
        internal static string GeneralDraft { get { return Pick("通用对话有未发送的草稿。", "Your general chat has an unsent draft."); } }
        internal static string Switched { get { return Pick(
            "已切换到{0}。两种模式的对话内容互相独立。",
            "Switched to {0}. The two chats keep separate histories."); } }
        internal static string ResetConfirm { get { return Pick(
            "新建{0}将清空本模式的全部消息和草稿，无法恢复。\n\n确定继续吗？",
            "Starting a new chat in {0} permanently clears all messages and drafts in this mode.\n\nContinue?"); } }
        internal static string ResetDone { get { return Pick("已开始新对话。", "Started a new chat."); } }
        internal static string ReplaceConfirm { get { return Pick("已有草稿。确定用所选示例替换吗？", "Replace your current draft with this prompt?"); } }
        internal static string TurnLimit { get { return Pick(
            "已达到本次对话的 60 轮上限。请先复制需要的内容，再新建对话。",
            "This chat has reached 60 turns. Copy what you need, then start a new chat."); } }
        internal static string InputLimit { get { return Pick("请输入问题，最多 16,000 个字符。", "Enter a question of up to 16,000 characters."); } }
        internal static string InvalidKey { get { return Pick("请先在左侧填写有效的 DeepSeek API Key。", "Enter a valid DeepSeek API key on the left."); } }
        internal static string KeyInQuestion { get { return Pick(
            "问题中包含你的 API Key，请删除密钥后再发送。",
            "Remove your API key from the question before sending."); } }
        internal static string Waiting { get { return Pick("正在等待 DeepSeek 回复…", "Waiting for DeepSeek…"); } }
        internal static string KeyInChat { get { return Pick(
            "本次对话含有当前密钥，请先清空对话。",
            "This chat contains your current API key. Start a new chat before sending."); } }
        internal static string Truncated { get { return Pick(
            "回复已截断，原问题已保留。请先复制所需内容，再缩小范围重试。",
            "Reply cut short. Your draft is intact. Copy what you need and try a narrower question."); } }
        internal static string Received { get { return Pick(
            "已收到回复。可以继续追问，或按 F11 全屏阅读。",
            "Reply received. Ask a follow-up or press F11 to read in full screen."); } }
        internal static string Stopped { get { return Pick(
            "已停止等待。已发送的模型请求仍可能计费，草稿已保留。",
            "Stopped waiting. Your draft is intact. The request may still incur charges."); } }
        internal static string Checking { get { return Pick("正在匿名检查 GitHub 官方稳定版…", "Checking GitHub anonymously for a stable release…"); } }
        internal static string UpToDate { get { return Pick("未发现更高版本的兼容版安装包。", "No newer Legacy installer was found."); } }
        internal static string Found { get { return Pick("发现兼容版 {0}。", "CareerTask Legacy {0} is available."); } }
        internal static string OpenRelease { get { return Pick(
            "请在官方发布页只选择以下文件：\n{0}\n\n确定用默认浏览器打开 GitHub 官方发布页吗？",
            "On the official release page, select only this file:\n{0}\n\nOpen the GitHub release page in your default browser?"); } }
        internal static string BrowserError { get { return Pick("无法打开浏览器。请手动访问 {0}", "Could not open the browser. Visit {0} manually."); } }
        internal static string CheckStopped { get { return Pick("已停止检查更新。", "Update check stopped."); } }
        internal static string OperationError { get { return Pick(
            "操作失败，内容已保留。请稍后再试。",
            "The operation failed. Your content is intact. Please try again later."); } }
        internal static string Stopping { get { return Pick("正在停止…", "Stopping…"); } }
        internal static string CopyFull { get { return Pick("将最近的完整回复复制到剪贴板", "Copy the latest complete reply to the clipboard."); } }
        internal static string CopyPartial { get { return Pick(
            "复制刚收到的临时回复，保留截断提示",
            "Copy the partial reply with a warning that it was cut short."); } }
        internal static string Copied { get { return Pick("最近一条回复已复制到系统剪贴板。", "Latest reply copied to the clipboard."); } }
        internal static string CopyError { get { return Pick(
            "无法复制，请选中文字并按 Ctrl + C 重试。",
            "Could not copy. Select the text and press Ctrl + C."); } }
        internal static string Read { get { return Pick("全屏阅读  F11", "Full screen  F11"); } }
        internal static string ExitRead { get { return Pick("退出阅读  Esc", "Exit  Esc"); } }
        internal static string PendingExit { get { return Pick(
            "有请求尚未完成，停止等待后服务端仍可能处理。\n\n",
            "The service may finish processing a pending request after you quit.\n\n"); } }
        internal static string Exit { get { return Pick(
            "退出将清除两种模式的全部对话、草稿和密钥。请先复制要保留的内容。\n\n确定退出吗？",
            "Quitting clears both chats, all drafts and your API key. Copy anything you want to keep first.\n\nQuit now?"); } }
        internal static string Yes { get { return Pick("是", "Yes"); } }
        internal static string No { get { return Pick("否", "No"); } }
        internal static string OK { get { return Pick("确定", "OK"); } }

        internal static string Partial { get { return Pick("【临时回复，已截断】\n", "[Partial reply, cut short]\n"); } }
        internal static string CareerPrompt { get { return Pick(
            "你是职行助手的求职顾问。帮助用户分析岗位、梳理真实经历、修改简历和模拟面试。不要捏造工作经历、数据、证书或录用承诺，缺少关键事实时请用户补充。",
            "You are the CareerTask job search adviser. Analyze roles, organize real experience, edit résumés and practice interviews. Never invent work history, figures or credentials, or promise a job. Ask for missing facts. "); } }
        internal static string GeneralPrompt { get { return Pick(
            "你是职行助手的通用对话助手。直接回答问题，给出清晰可执行的建议，明确说明不确定的地方。",
            "You are the CareerTask general assistant. Answer directly, suggest clear actions and state uncertainty. "); } }
        internal static string Boundaries { get { return Pick(
            "只根据当前对话提供帮助。你没有工具、文件读取、联网搜索和持久记忆，不能声称已执行操作。不要索取密码、API Key 或其他敏感信息。请用便于纯文本阅读的短段落回答。",
            "Use only this chat. You have no tools, file access, web search or persistent memory. Never claim to have performed actions. Do not ask for passwords, API keys or other sensitive information. Use short plain-text paragraphs. "); } }
        internal static string ReplyLanguage { get { return Pick(
            "优先遵循用户明确指定的回复语言，否则使用用户当前提问的语言。不要仅根据粘贴的简历、引文或历史消息判断语言。语言不明确时用中文。保留用户资料中的事实和直接引文的原文。",
            "Follow the user’s explicit language request first. Otherwise answer in the language of the current question. Do not infer it from pasted résumés, quoted text or prior messages alone. Use English when unclear. Preserve facts and keep direct quotations verbatim."); } }
        internal static string UpdateLimit { get { return Pick(
            "GitHub 暂时限制访问，请稍后再检查更新。",
            "GitHub is limiting requests. Check for updates again later."); } }
        internal static string UpdateFailed { get { return Pick("无法获取官方稳定版信息，请稍后再试。", "Could not retrieve the stable release. Try again later."); } }
        internal static string Denied { get { return Pick(
            "密钥无效或无权限，请检查 DeepSeek API Key。",
            "Check your DeepSeek API key. It is invalid or lacks permission."); } }
        internal static string NoBalance { get { return Pick("DeepSeek 账户余额不足，请检查账户。", "Your DeepSeek balance is too low. Check your account."); } }
        internal static string RateLimit { get { return Pick("请求太频繁，请稍后再试。", "Too many requests. Try again later."); } }
        internal static string Rejected { get { return Pick("模型未接受请求，请缩短内容后再试。", "The model rejected the request. Shorten it and try again."); } }
        internal static string Unavailable { get { return Pick(
            "DeepSeek 暂时无法完成请求，请稍后再试。",
            "DeepSeek could not complete the request. Try again later."); } }
        internal static string TooLarge { get { return Pick("返回内容过大，已停止处理。", "The response was too large to process."); } }
        internal static string Timeout { get { return Pick(
            "响应超时，问题已保留。服务端可能仍在处理。",
            "Timed out. Your draft is intact. The service may still be processing the request."); } }
        internal static string UpdateTimeout { get { return Pick("检查更新超时，请稍后重试。", "The update check timed out. Try again later."); } }
        internal static string Connectivity { get { return Pick(
            "无法安全连接 {0}，请检查网络、系统时间和 TLS 1.2 支持。",
            "Could not connect securely to {0}. Check your network, system clock and TLS 1.2 support."); } }
        internal static string Hidden { get { return Pick("[密钥已隐藏]", "[key hidden]"); } }
        internal static string NoText { get { return Pick(
            "模型达到长度限制，未返回可显示的文字。请缩小问题范围后重试。",
            "The model reached its length limit without returning text. Try a narrower question."); } }
        internal static string Incomplete { get { return Pick(
            "未收到完整的文字回复，问题已保留，请稍后再试。",
            "Received no complete reply. Your draft is intact. Try again later."); } }
        internal static string NoLegacy { get { return Pick(
            "官方发布页暂无兼容版。请使用本地 CareerTask-Legacy 安装包，Windows 7 不支持标准版。",
            "No Legacy installer is available on the release page. Use a local CareerTask-Legacy installer. The standard edition does not support Windows 7."); } }
        internal static string BadUpdate { get { return Pick(
            "无法核实官方兼容版的发布信息，已停止检查。",
            "Could not verify the official Legacy release. Update check stopped."); } }

        internal static string SystemPrompt(bool career)
        {
            return (career ? CareerPrompt : GeneralPrompt) + Boundaries + ReplyLanguage;
        }

        internal static string About()
        {
            return string.Format(Title + "  " + Service.Current + "\n" +
                Pick(
                    "Windows 7 SP1 及以上  ·  .NET Framework 4.8",
                    "Windows 7 SP1 or later  ·  .NET Framework 4.8") + "\n\n" +
                Pick(
                    "此实验版本只提供文本对话，不含文件工具、自动执行或求职档案。Windows 7 已停止支持，联网能力取决于系统和服务端的 TLS 支持。",
                    "This experimental edition offers text chat only. File tools, automation and career profiles are unavailable. Windows 7 is out of support. Connections depend on TLS support on both the computer and the server.") + "\n\n" +
                Pick(
                    "模型为 {0}。发送时使用你的密钥访问 https://api.deepseek.com，附带本模式最近最多 12 轮完整对话，含本次问题最多 40,000 字符。可能按 DeepSeek 的标准计费。",
                    "Your key is used to contact https://api.deepseek.com for {0}. Each request includes up to 12 recent complete turns from this chat, with a total limit of 40,000 characters including your question. DeepSeek may charge you.") + "\n\n" +
                Pick(
                    "在左栏底部切换简体中文和 English。兼容版只在本机保存语言选择。密钥、草稿和对话仅保存在应用内存，每个模式最多保留 60 轮。退出前请复制所需内容。复制到系统剪贴板的内容不会自动删除。",
                    "Switch between English and Simplified Chinese at the bottom of the sidebar. Only the language setting is saved locally. Keys, drafts and chats stay in app memory, up to 60 turns per mode. Copy anything you need before quitting. The system clipboard is not cleared automatically.") + "\n\n" +
                Pick(
                    "检查更新仅匿名访问 GitHub 的 {1}，不会自动下载或安装。",
                    "Update checks contact only {1} on GitHub anonymously. Nothing is downloaded or installed automatically.") + "\n\n" +
                Pick(
                    "卸载路径\n控制面板 → 程序和功能 → 职行助手兼容版 CareerTask Legacy",
                    "To uninstall, open Control Panel → Programs and Features and select CareerTask Legacy."), Service.Model, Service.Repository);
        }

        private static readonly string[,] Examples = {
            { "分析岗位要求，找出我的匹配点", "Compare my experience with a job description",
              "请对照岗位要求，分析我的优势和需要补足的能力。请区分确定的事实和待核实的内容。\n\n岗位要求：\n\n我的经历：",
              "Compare my strengths and skill gaps with the job requirements. Separate confirmed facts from details that need checking.\n\nJob requirements:\n\nMy experience:" },
            { "修改简历里的项目经历", "Improve the project section of my résumé",
              "请在不虚构数据的前提下，把以下项目经历改写成适合目标岗位的简历要点。\n\n目标岗位：\n\n项目经历：",
              "Rewrite this project description as résumé bullets for my target role. Do not invent data.\n\nTarget role:\n\nProject experience:" },
            { "模拟一次面试，逐题给我反馈", "Practice an interview with feedback",
              "请担任面试官，每次只问一道题。我回答后请给出具体反馈，再问下一题。\n\n目标岗位：",
              "Act as the interviewer and ask one question at a time. Give specific feedback after each answer before asking the next question.\n\nTarget role:" },
            { "把一段内容整理成清晰的要点", "Summarize a text in clear points",
              "请提炼以下内容的核心观点，保留关键事实，并单独列出待确认的问题。\n\n原文：",
              "Summarize the main points of this text, preserve key facts and list open questions separately.\n\nOriginal text:" },
            { "为新目标制定行动计划", "Plan my next steps",
              "请先帮我拆解目标，再给出一周内可以开始的具体行动。\n\n我的目标和可用时间：",
              "Break down my goal, then suggest specific steps I can take this week.\n\nMy goal and available time:" },
            { "用日常例子解释一个概念", "Explain a concept with an everyday example",
              "请用直白的语言解释这个概念，举一个日常例子，并指出容易混淆的地方。\n\n概念：",
              "Explain the concept in plain language. Give an everyday example and point out common misunderstandings.\n\nConcept:" }
        };

        internal static string Example(bool career, int index, bool body)
        {
            return Examples[(career ? 0 : 3) + index, (body ? 2 : 0) + (English ? 1 : 0)];
        }
    }
}
