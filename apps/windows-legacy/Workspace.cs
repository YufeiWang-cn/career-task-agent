using System;
using System.ComponentModel;
using System.Diagnostics;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Markup;
using System.Windows.Media;

namespace CareerTaskLegacy
{
    internal sealed class Workspace
    {
        private static readonly string[,] Examples = {
            { "分析岗位要求，找出我的匹配点", "请对照岗位要求，分析我的优势和需要补足的能力。请区分确定的事实和待核实的内容。\n\n岗位要求：\n\n我的经历：" },
            { "修改简历里的项目经历", "请在不虚构数据的前提下，把以下项目经历改写成适合目标岗位的简历要点。\n\n目标岗位：\n\n项目经历：" },
            { "模拟一次面试，逐题给我反馈", "请担任面试官，每次只问一道题。我回答后请给出具体反馈，再问下一题。\n\n目标岗位：" },
            { "把一段内容整理成清晰的要点", "请提炼以下内容的核心观点，保留关键事实，并单独列出待确认的问题。\n\n原文：" },
            { "为新目标制定行动计划", "请先帮我拆解目标，再给出一周内可以开始的具体行动。\n\n我的目标和可用时间：" },
            { "用日常例子解释一个概念", "请用直白的语言解释这个概念，举一个日常例子，并指出容易混淆的地方。\n\n概念：" }
        };
        private static readonly Brush Green = ColorOf("#106757"), Ink = ColorOf("#172E2C"), Muted = ColorOf("#386E60");
        private readonly Session career = new Session(true), general = new Session(false);
        private readonly Service service;
        private readonly Window owner;
        private readonly TextBox input;
        private readonly PasswordBox password;
        private readonly StackPanel messages;
        private readonly ScrollViewer viewport;
        private CancellationTokenSource active;
        private bool closing, reading, switching;
        private WindowState previous;
        public readonly Grid Root;
        public Session Current { get; private set; }

        private T Find<T>(string name) where T : class { return (T)Root.FindName(name); }
        private Button Btn(string name) { return Find<Button>(name); }
        private TextBlock Label(string name) { return Find<TextBlock>(name); }
        private void Visible(string name, bool on) { Find<UIElement>(name).Visibility = on ? Visibility.Visible : Visibility.Collapsed; }
        private static Brush ColorOf(string hex)
        {
            var brush = new SolidColorBrush((Color)ColorConverter.ConvertFromString(hex));
            brush.Freeze();
            return brush;
        }

        public Workspace(Service network, Window window)
        {
            service = network;
            owner = window;
            using (var stream = typeof(Workspace).Assembly.GetManifestResourceStream("Shell.xaml"))
                Root = (Grid)XamlReader.Load(stream);
            Current = career;
            Find<Image>("Logo").Source = Program.LoadIcon();
            Label("Badge").Text = "实验性兼容版  ·  " + Service.Current;
            Label("Model").Text = Service.Model + "    ·    仅本次运行";
            input = Find<TextBox>("Input");
            password = Find<PasswordBox>("Token");
            messages = Find<StackPanel>("Messages");
            viewport = Find<ScrollViewer>("Viewport");
            Btn("Career").Click += delegate { Select(career); };
            Btn("General").Click += delegate { Select(general); };
            Btn("Reset").Click += delegate { Reset(); };
            Btn("Forget").Click += delegate { password.Clear(); Info("已清除密钥。"); };
            Btn("Read").Click += delegate { ToggleReading(); };
            Btn("Halt").Click += delegate { Cancel(); };
            Btn("Send").Click += async delegate { await SendAsync(); };
            Btn("Copy").Click += delegate { Copy(); };
            Btn("Update").Click += async delegate { await CheckAsync(); };
            Btn("About").Click += delegate { About(); };
            for (int i = 0; i < 3; i++)
            {
                int index = i;
                Btn("Prompt"+i).Click += delegate { FillExample(index); };
            }
            input.TextChanged += delegate { Changed(); };
            password.PasswordChanged += delegate {
                using (var secret = password.SecurePassword)
                {
                    Visible("KeyPlaceholder", secret.Length == 0);
                    Btn("Forget").IsEnabled = secret.Length > 0;
                    if (!closing) Info(secret.Length == 0 ? "请先填写左侧的 API Key。" : "准备就绪。发送前请核对问题和本模式的近期对话。");
                }
            };
            Btn("Forget").IsEnabled = false;
            if (owner != null)
            {
                owner.Closing += Closing;
                owner.PreviewKeyDown += Keys;
            }
            Draw();
            Info("在左侧填入你的 DeepSeek API Key，即可开始对话。");
        }

        private void Info(string text, bool error = false)
        {
            Label("Status").Text = text;
            Label("Status").Foreground = error ? ColorOf("#A44525") : Muted;
        }

        private void Changed()
        {
            if (!switching) Current.Draft = input.Text;
            Visible("Placeholder", input.Text.Length == 0);
            Label("Counter").Text = "Ctrl + Enter 发送     " + input.Text.Length.ToString("N0") + " / 16,000";
            Label("Counter").Foreground = input.Text.Length > Session.MaxInput ? ColorOf("#A44525") : Muted;
            Btn("Send").IsEnabled = active == null && !String.IsNullOrWhiteSpace(input.Text) && input.Text.Length <= Session.MaxInput;
        }

        private void LoadDraft()
        {
            // Clear undo history on each session transition so Ctrl+Z cannot reveal another draft.
            switching = true;
            input.IsUndoEnabled = false;
            input.Text = Current.Draft;
            input.IsUndoEnabled = true;
            switching = false;
            input.CaretIndex = input.Text.Length;
            Changed();
        }

        private void StyleMode(string name, bool selected)
        {
            var b = Btn(name);
            b.Background = selected ? Green : Brushes.White;
            b.Foreground = selected ? Brushes.White : Ink;
            b.FontWeight = selected ? FontWeights.SemiBold : FontWeights.Normal;
        }

        private void Draw()
        {
            bool isCareer = Current.Career;
            Label("CareerLabel").Text = ModeLabel(career);
            Label("GeneralLabel").Text = ModeLabel(general);
            StyleMode("Career", isCareer);
            StyleMode("General", !isCareer);
            Label("Heading").Text = Current.Label;
            Label("Hero").Text = isCareer ? "今天想为求职做点什么？" : "今天想聊什么？";
            Label("Placeholder").Text = isCareer ? "输入问题，或粘贴去掉敏感信息的简历文字…" : "输入问题，按 Enter 换行…";
            for (int i = 0; i < 3; i++) Label("Example"+i).Text = Examples[(isCareer ? 0 : 3) + i, 0];
            LoadDraft();
            messages.Children.Clear();
            foreach (var turn in Current.Turns)
            {
                AddMessage(turn.Question, false);
                AddMessage(turn.Answer, true);
            }
            if (Current.Preview != null)
            {
                AddMessage(Current.Preview.Question, false);
                AddMessage(Current.Preview.Answer, true, true);
            }
            bool any = Current.Turns.Count > 0 || Current.Preview != null;
            Visible("Welcome", !any);
            Visible("Messages", any);
            UpdateCopy(false);
            if (Double.IsPositiveInfinity(Current.Scroll)) viewport.ScrollToEnd();
            else viewport.ScrollToVerticalOffset(Current.Scroll);
        }

        private string ModeLabel(Session mode)
        {
            return mode.Label + (mode != Current && !String.IsNullOrWhiteSpace(mode.Draft) ? " · 草稿" : "");
        }

        internal string DraftNotice()
        {
            bool a = !String.IsNullOrWhiteSpace(career.Draft);
            bool b = !String.IsNullOrWhiteSpace(general.Draft);
            if (!a && !b) return "";
            return (a && b ? "求职和通用对话都有" : (a ? "求职对话有" : "通用对话有")) + "未发送的草稿。\n\n";
        }

        private void Select(Session value)
        {
            if (active != null || value == Current || closing) return;
            Current.Scroll = viewport.VerticalOffset;
            Current = value;
            Draw();
            Info("已切换到" + value.Label + "。两种模式的对话内容互相独立。");
        }

        private void Reset()
        {
            if (active != null || closing) return;
            if (Current.HasWork && !Confirm("新建" + Current.Label + "将清空本模式的全部消息和草稿，无法恢复。\n\n确定继续吗？")) return;
            Current.Clear();
            Draw();
            Info("已开始新对话。");
            input.Focus();
        }

        private void FillExample(int index)
        {
            if (active != null || closing) return;
            if (!String.IsNullOrWhiteSpace(input.Text) && !Confirm("已有草稿。确定用所选示例替换吗？")) return;
            if (reading) ToggleReading();
            input.Text = Examples[(Current.Career ? 0 : 3) + index, 1];
            input.CaretIndex = input.Text.Length;
            input.Focus();
        }

        private FrameworkElement AddMessage(string text, bool assistant, bool truncated = false)
        {
            var panel = new StackPanel();
            panel.Children.Add(new TextBlock {
                Text = truncated ? "临时回复 · 已截断，未加入对话历史" : assistant ? "职行助手" : "你",
                Foreground = truncated ? ColorOf("#A44525") : assistant ? Green : Muted, TextWrapping = TextWrapping.Wrap,
                FontSize = 13, FontWeight = FontWeights.SemiBold, Margin = new Thickness(2,0,0,6)
            });
            var body = new TextBox {
                IsReadOnly = true, IsUndoEnabled = false, Text = text, TextWrapping = TextWrapping.Wrap, Foreground = Ink,
                BorderThickness = new Thickness(0), Background = Brushes.Transparent, Padding = new Thickness(0),
                FontSize = 15, IsReadOnlyCaretVisible = false, HorizontalContentAlignment = HorizontalAlignment.Stretch,
                VerticalScrollBarVisibility = ScrollBarVisibility.Disabled, HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled
            };
            TextBlock.SetLineHeight(body, 25);
            body.PreviewMouseWheel += delegate(object sender, MouseWheelEventArgs e) {
                viewport.ScrollToVerticalOffset(viewport.VerticalOffset - e.Delta);
                e.Handled = true;
            };
            panel.Children.Add(body);
            var card = new MessageCard(body) {
                Background = assistant ? Brushes.White : ColorOf("#DFEFE8"), CornerRadius = new CornerRadius(12),
                Padding = new Thickness(16,12,16,13), Child = panel,
                Margin = new Thickness(assistant ? 0 : 46, 0, assistant ? 24 : 0, 15)
            };
            messages.Children.Add(card);
            return card;
        }

        private void Busy(bool on)
        {
            foreach (var button in new [] { "Career", "General", "Reset", "Update", "Forget", "Prompt0", "Prompt1", "Prompt2", "Copy" })
                Btn(button).IsEnabled = !on;
            UpdateCopy(on);
            using (var key = password.SecurePassword) Btn("Forget").IsEnabled = !on && key.Length > 0;
            input.IsReadOnly = on;
            password.IsEnabled = !on;
            Visible("Halt", on);
            Btn("Halt").IsEnabled = on;
            Changed();
        }

        public async Task SendAsync()
        {
            if (active != null || closing || reading) return;
            string question = Current.Draft.Trim();
            if (Current.Turns.Count >= Session.MaxTurns) { Info("已达到本次对话的 60 轮上限。请先复制需要的内容，再新建对话。", true); return; }
            if (question.Length == 0 || Current.Draft.Length > Session.MaxInput) { Info("请输入问题，最多 16,000 个字符。", true); return; }
            string key = password.Password.Trim();
            if (!Service.ValidKey(key)) { Info("请先在左侧填写有效的 DeepSeek API Key。", true); if (owner != null) password.Focus(); return; }
            if (question.Contains(key)) { Info("问题中包含你的 API Key，请删除密钥后再发送。", true); return; }
            using (var cancel = new CancellationTokenSource())
            {
                active = cancel;
                Busy(true);
                Info("正在等待 DeepSeek 回复…");
                try
                {
                    string body = Current.RequestBody(question);
                    if (body.Contains(key)) throw new DisplayError("本次对话含有当前密钥，请先清空对话。");
                    Reply answer = await service.ChatAsync(key, body, cancel.Token);
                    if (closing) return;
                    cancel.Token.ThrowIfCancellationRequested();
                    if (Current.Preview != null)
                        messages.Children.RemoveRange(messages.Children.Count - 2, 2);
                    var turn = new Turn(question, answer.Text);
                    Current.Preview = answer.Truncated ? turn : null;
                    if (!answer.Truncated)
                    {
                        Current.Turns.Add(turn);
                        Current.Draft = "";
                        LoadDraft();
                    }
                    Current.Scroll = Double.PositiveInfinity;
                    Visible("Welcome", false);
                    Visible("Messages", true);
                    AddMessage(question, false);
                    var card = AddMessage(answer.Text, true, answer.Truncated);
                    Root.UpdateLayout();
                    if (owner != null) viewport.ScrollToVerticalOffset(card.TranslatePoint(new Point(), messages).Y);
                    if (answer.Truncated)
                        Info("回复已截断，原问题已保留。请先复制所需内容，再缩小范围重试。", true);
                    else Info("已收到回复。可以继续追问，或按 F11 全屏阅读。");
                }
                catch (Exception ex) { Failure(ex, cancel, "已停止等待。已发送的模型请求仍可能计费，草稿已保留。"); }
                finally
                {
                    active = null;
                    if (!closing) Busy(false);
                }
            }
        }

        internal async Task CheckAsync()
        {
            if (active != null || closing) return;
            using (var cancel = new CancellationTokenSource())
            {
                active = cancel;
                Busy(true);
                Info("正在匿名检查 GitHub 官方稳定版…");
                try
                {
                    Release found = await service.CheckAsync(cancel.Token);
                    if (closing) return;
                    cancel.Token.ThrowIfCancellationRequested();
                    if (found == null) { Info("未发现更高版本的兼容版安装包。"); return; }
                    Info("发现兼容版 " + found.Number + "。");
                    if (Confirm("发现兼容版 " + found.Number + "。\n\n请在官方发布页只选择以下文件：\n" + found.File +
                        "\n\n确定用默认浏览器打开 GitHub 官方发布页吗？"))
                    {
                        try { Process.Start(new ProcessStartInfo(found.Page) { UseShellExecute = true }); }
                        catch (Exception) { Info("无法打开浏览器。请手动访问 " + found.Page, true); }
                    }
                }
                catch (Exception ex) { Failure(ex, cancel, "已停止检查更新。"); }
                finally
                {
                    active = null;
                    if (!closing) Busy(false);
                }
            }
        }

        private void Failure(Exception error, CancellationTokenSource cancel, string stopped)
        {
            if (closing) return;
            if (cancel.IsCancellationRequested)
                Info(stopped);
            else Info(error is DisplayError ? error.Message : "操作失败，内容已保留。请稍后再试。", true);
        }

        private void Cancel()
        {
            if (active == null || closing) return;
            Btn("Halt").IsEnabled = false;
            Info("正在停止…");
            active.Cancel();
        }

        private bool Confirm(string message)
        {
            return owner != null && MessageBox.Show(owner, message, Program.Title, MessageBoxButton.YesNo,
                MessageBoxImage.Question, MessageBoxResult.No) == MessageBoxResult.Yes;
        }

        private void UpdateCopy(bool busy)
        {
            Btn("Copy").IsEnabled = !busy && (Current.Preview != null || Current.Turns.Count > 0);
            Btn("Copy").ToolTip = Current.Preview == null ? "将最近的完整回复复制到剪贴板" : "复制刚收到的临时回复，保留截断提示";
        }

        private void Copy()
        {
            if (owner == null) return;
            string text = Current.Latest;
            if (text == null) return;
            try
            {
                Clipboard.SetText(text);
                Info("最近一条回复已复制到系统剪贴板。");
            }
            catch (Exception) { Info("无法复制，请选中文字并按 Ctrl + C 重试。", true); }
        }

        private sealed class MessageCard : Border
        {
            private readonly TextBox body;
            public MessageCard(TextBox body) { this.body = body; }

            public void CompleteWrapping()
            {
                // WPF can report a partial height while formatting a long TextBox in the background.
                int last = body.Text.Length - 1;
                if (last >= 0) body.GetRectFromCharacterIndex(last, true);
            }
        }

        // Only preceding cards and the anchor contribute to its scroll offset.
        // At the end of the document we need the full extent instead.
        internal void CompleteMessageLayout(FrameworkElement anchor = null)
        {
            Root.UpdateLayout();
            foreach (MessageCard card in messages.Children)
            {
                card.CompleteWrapping();
                if (card == anchor) break;
            }
            Root.UpdateLayout();
        }

        // Keep the first visible message in view as its wrapped lines change height.
        // Capture again on exit so scrolling in full screen is respected.
        private Action ReadingPosition()
        {
            if (viewport.ScrollableHeight <= 0 || viewport.VerticalOffset <= 0) return null;
            if (viewport.ScrollableHeight - viewport.VerticalOffset < 1)
                return delegate { CompleteMessageLayout(); viewport.ScrollToEnd(); };
            foreach (MessageCard card in messages.Children)
            {
                double top = card.TranslatePoint(new Point(), viewport).Y;
                if (card.ActualHeight <= 0 || top + card.ActualHeight <= 0) continue;
                CompleteMessageLayout(card);
                double progress = -card.TranslatePoint(new Point(), viewport).Y / card.ActualHeight;
                return delegate {
                    if (card.Parent != messages) return;
                    CompleteMessageLayout(card);
                    double offset = viewport.VerticalOffset + card.TranslatePoint(new Point(), viewport).Y;
                    viewport.ScrollToVerticalOffset(offset + progress * card.ActualHeight);
                };
            }
            return null;
        }

        public void ToggleReading()
        {
            var restore = ReadingPosition();
            ChangeReadingLayout();
            if (restore == null) return;
            restore();
            Root.UpdateLayout();
        }

        private void ChangeReadingLayout()
        {
            reading = !reading;
            Visible("Sidebar", !reading);
            Visible("Composer", !reading);
            Btn("Read").Content = reading ? "退出阅读  Esc" : "全屏阅读  F11";
            if (owner == null) return;
            if (reading)
            {
                previous = owner.WindowState;
                owner.WindowState = WindowState.Normal;
                owner.WindowStyle = WindowStyle.None;
                owner.ResizeMode = ResizeMode.NoResize;
                owner.WindowState = WindowState.Maximized;
                Btn("Read").Focus();
            }
            else
            {
                owner.WindowState = WindowState.Normal;
                owner.WindowStyle = WindowStyle.SingleBorderWindow;
                owner.ResizeMode = ResizeMode.CanResize;
                owner.WindowState = previous;
            }
        }

        private async void Keys(object sender, KeyEventArgs e)
        {
            if (e.Key == Key.F11 || (e.Key == Key.Escape && reading))
            {
                e.Handled = true;
                if (!e.IsRepeat) ToggleReading();
                return;
            }
            if (!reading && e.Key == Key.Enter && Keyboard.Modifiers == ModifierKeys.Control && input.IsKeyboardFocusWithin)
            {
                e.Handled = true;
                if (!e.IsRepeat) await SendAsync();
            }
        }

        private void Closing(object sender, CancelEventArgs e)
        {
            if (closing) return;
            if ((active != null || career.HasWork || general.HasWork) &&
                !Confirm(DraftNotice() + (active == null ? "" : "有请求尚未完成，停止等待后服务端仍可能处理。\n\n") +
                    "退出将清除两种模式的全部对话、草稿和密钥。请先复制要保留的内容。\n\n确定退出吗？"))
            {
                e.Cancel = true;
                return;
            }
            closing = true;
            if (active != null) active.Cancel();
            password.Clear();
            career.Clear();
            general.Clear();
            messages.Children.Clear();
            LoadDraft();
        }

        private void About()
        {
            if (owner == null) return;
            MessageBox.Show(owner, Program.Title + "  " + Service.Current +
                "\nWindows 7 SP1 及以上  ·  .NET Framework 4.8\n\n" +
                "此实验版本只提供文本对话，不含文件工具、自动执行或求职档案。Windows 7 已停止支持，联网能力取决于系统和服务端的 TLS 支持。\n\n" +
                "模型为 " + Service.Model + "。发送时使用你的密钥访问 https://api.deepseek.com，附带本模式最近最多 12 轮完整对话，含本次问题最多 40,000 字符。可能按 DeepSeek 的标准计费。\n\n" +
                "密钥、草稿和对话仅保存在应用内存，每个模式最多保留 60 轮。退出前请复制所需内容。复制到系统剪贴板的内容不会自动删除。\n\n" +
                "检查更新仅匿名访问 GitHub 的 " + Service.Repository + "，不会自动下载或安装。\n\n" +
                "卸载路径\n控制面板 → 程序和功能 → 职行助手兼容版 CareerTask Legacy",
                "关于与卸载", MessageBoxButton.OK, MessageBoxImage.Information);
        }
    }
}
