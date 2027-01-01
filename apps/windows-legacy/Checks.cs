using System;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Http;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Threading;

namespace CareerTaskLegacy
{
    internal static class Checks
    {
        private const string Token = "sk-dummy-for-local-test";
        private static readonly Version Current = new Version(Service.Current);
        private static readonly string NextPatch =
            new Version(Current.Major, Current.Minor, Current.Build + 1).ToString(3);
        private static readonly string NextMinor =
            new Version(Current.Major, Current.Minor + 10, 0).ToString(3);
        private static int stage = 10;
        private static void Assert(bool ok) { if (!ok) throw new InvalidOperationException(); }
        private static void Reject(Action work)
        {
            try { work(); }
            catch (DisplayError ex) { Assert(!ex.Message.Contains(Token)); return; }
            throw new InvalidOperationException();
        }

        // All HTTP requests in diagnostics terminate at this handler, including checks for the official URL.
        private sealed class Offline : HttpMessageHandler
        {
            public bool Delay;
            public int Calls;
            public int Status = 200;
            public string Finish = "stop";
            public string Body = "";
            public string Answer = "可以从目标岗位最看重的能力入手。\n\n1. 说明项目背景和你的具体职责。\n2. 用真实的过程和结果支撑你的判断。\n3. 缺少数据的地方保留待确认项。";

            protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage req, CancellationToken token)
            {
                Calls++;
                bool chat = req.Method == HttpMethod.Post;
                if (chat)
                {
                    Assert(req.RequestUri.AbsoluteUri == Service.Endpoint);
                    Assert(req.Headers.Authorization.Scheme == "Bearer" && req.Headers.Authorization.Parameter == Token);
                    Body = req.Content.ReadAsStringAsync().GetAwaiter().GetResult();
                    Assert(!Body.Contains(Token) && Body.Contains(Service.Model));
                }
                else
                {
                    Assert(req.Method == HttpMethod.Get && req.RequestUri.AbsoluteUri == Service.UpdateUrl);
                    Assert(req.Headers.Authorization == null && req.Content == null);
                }
                if (Delay)
                {
                    var waiting = new TaskCompletionSource<HttpResponseMessage>();
                    token.Register(() => waiting.TrySetCanceled());
                    return waiting.Task;
                }
                string body = chat ? Service.Json().Serialize(new {
                    choices = new [] { new { finish_reason = Finish, message = new { role = "assistant", content = Answer } } }
                }) : Metadata(NextPatch);
                if (Status != 200) body = Token;
                return Task.FromResult(new HttpResponseMessage((HttpStatusCode)Status) {
                    Content = new StringContent(body, Encoding.UTF8, "application/json")
                });
            }
        }

        private static string Metadata(string v, bool duplicate = false)
        {
            var item = new Release(v);
            var asset = new {
                name = item.File, size = 12345, state = "uploaded",
                browser_download_url = Service.Releases + "/download/v" + v + "/" + item.File
            };
            return Service.Json().Serialize(new {
                tag_name = "v" + v, draft = false, prerelease = false, html_url = item.Page,
                assets = duplicate ? new [] { asset, asset } : new [] { asset }
            });
        }

        private static void TestService()
        {
            Assert(Service.ValidKey(Token) && !Service.ValidKey(Token+"\r\nX-Key: other"));
            var session = new Session(true);
            for (int i = 0; i < 16; i++) session.Turns.Add(new Turn("Q" + i + "?", "A" + i + "!"));
            string data = session.RequestBody("继续");
            Assert(data.Contains("Q4?") && !data.Contains("Q3?") && data.Contains("A15!") && data.Contains("继续"));
            session.Turns.Add(new Turn("Q", new string('A', 39000)));
            Assert(!session.RequestBody(new string('B', 2000)).Contains("AAA"));
            Reject(() => session.RequestBody("  "));
            Reject(() => session.RequestBody(new string('a', 16001)));
            Reject(() => Service.Answer("[]", Token));
            Reject(() => Service.Answer(Token, Token));
            stage = 11;
            string good = Metadata(NextMinor);
            Assert(Service.ParseUpdate(good).Number == NextMinor);
            Assert(Service.ParseUpdate(Metadata(Service.Current)) == null);
            Assert(typeof(Program).Assembly.GetName().Version.ToString(3) == Service.Current);
            Assert(Service.ParseUpdate(Metadata("0.2.2")) == null);
            Reject(() => Service.ParseUpdate(Metadata(Service.Current).Replace("Legacy-", "")));
            Assert(Service.ParseUpdate(Metadata("0.1.9")) == null);
            foreach (string invalid in new [] { "{}", Metadata(NextPatch, true), Metadata("2.0.0-rc"), Metadata("0.10.00"),
                good.Replace("Legacy-", ""), good.Replace("uploaded", "open"), good.Replace("12345", "true"),
                good.Replace("12345", "0"), good.Replace("github.com", "example.invalid"),
                good.Replace("/tag/", "/new/"), good.Replace("/download/", "/other/"),
                good.Replace("\"draft\":false", "\"draft\":true"), good.Replace("\"prerelease\":false", "\"prerelease\":true") })
                Reject(() => Service.ParseUpdate(invalid));
            stage = 12;
            var fake = new Offline();
            using (var service = new Service(fake))
            {
                var answer = service.ChatAsync(Token, data, CancellationToken.None).GetAwaiter().GetResult();
                Assert(answer.Text == fake.Answer && !answer.Truncated);
                Assert(service.CheckAsync(CancellationToken.None).GetAwaiter().GetResult().Number == NextPatch);
                fake.Answer = "echo " + Token;
                Assert(!service.ChatAsync(Token, data, CancellationToken.None).GetAwaiter().GetResult().Text.Contains(Token));
                fake.Status = 401;
                Reject(() => service.ChatAsync(Token, data, CancellationToken.None).GetAwaiter().GetResult());
                fake.Status = 302;
                Reject(() => service.CheckAsync(CancellationToken.None).GetAwaiter().GetResult());
                fake.Delay = true;
                using (var cancel = new CancellationTokenSource())
                {
                    var task = service.ChatAsync(Token, data, cancel.Token);
                    Assert(!task.IsCompleted);
                    cancel.Cancel();
                    try { task.GetAwaiter().GetResult(); throw new InvalidOperationException(); }
                    catch (OperationCanceledException) {}
                }
                Assert(fake.Calls == 6);
            }
        }

        private static void Layout(Grid view, int width, int height, string preview)
        {
            var size = new Size(width, height);
            view.Measure(size);
            view.Arrange(new Rect(size));
            view.UpdateLayout();
            Assert(view.ActualWidth <= width && view.ActualHeight <= height);
            Assert(((ScrollViewer)view.FindName("Viewport")).ActualHeight > 90);
            foreach (string name in new [] { "Read","Heading","Input","Send","Token","About","Update","Status" })
            {
                var item = (FrameworkElement)view.FindName(name);
                Point pos = item.TranslatePoint(new Point(), view);
                Assert(item.ActualHeight > 0 && item.ActualWidth > 0 && pos.X >= -1 && pos.Y >= -1 &&
                    pos.X + item.ActualWidth <= width + 1 && pos.Y + item.ActualHeight <= height + 1);
            }
            if (preview == null) return;
            stage = 28;
            var bitmap = new RenderTargetBitmap(width, height, 96, 96, PixelFormats.Pbgra32);
            bitmap.Render(view);
            var encoder = new PngBitmapEncoder();
            encoder.Frames.Add(BitmapFrame.Create(bitmap));
            using (var file = File.Create(Path.Combine(AppDomain.CurrentDomain.BaseDirectory, preview))) encoder.Save(file);
        }

        private static void Click(Grid root, string name)
        {
            var button = (Button)root.FindName(name);
            button.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
        }

        private static void Pump(Task task)
        {
            if (!task.IsCompleted)
            {
                var frame = new DispatcherFrame();
                var dispatcher = Dispatcher.CurrentDispatcher;
                task.GetAwaiter().OnCompleted(() => dispatcher.BeginInvoke(new Action(() => frame.Continue = false)));
                Dispatcher.PushFrame(frame);
            }
            task.GetAwaiter().GetResult();
        }

        public static int Run(bool snapshots)
        {
            try
            {
#if check_x86
                Assert(IntPtr.Size == 4);
#elif check_x64
                Assert(IntPtr.Size == 8);
#endif
                TestService();
                stage = 20;
                SynchronizationContext.SetSynchronizationContext(new DispatcherSynchronizationContext());
                var fake = new Offline();
                using (var network = new Service(fake))
                {
                    var ui = new Workspace(network, null);
                    Grid root = ui.Root;
                    stage = 21;
                    Layout(root, 740, 505, null);
                    stage = 22;
                    Layout(root, 1080, 705, snapshots ? "legacy-offscreen.png" : null);
                    stage = 23;
                    var input = (TextBox)root.FindName("Input");
                    var key = (PasswordBox)root.FindName("Token");
                    Click(root, "Prompt0");
                    Assert(input.Text.Contains("岗位要求") && fake.Calls == 0);
                    input.Text = "我的经历适合投递数据分析岗位吗？";
                    Click(root, "General");
                    Assert(input.Text.Length == 0 && !input.CanUndo && !ui.Current.Career);
                    Assert(((TextBlock)root.FindName("CareerLabel")).Text.Contains("草稿"));
                    Assert(ui.DraftNotice().Contains("求职") && !ui.DraftNotice().Contains("通用"));
                    input.Text = "仅在通用模式保留";
                    Assert(ui.DraftNotice().Contains("求职和通用") && !ui.DraftNotice().Contains(input.Text));
                    Click(root, "Career");
                    Assert(((TextBlock)root.FindName("GeneralLabel")).Text.Contains("草稿"));
                    Assert(!((TextBlock)root.FindName("CareerLabel")).Text.Contains("草稿"));
                    Assert(input.Text.StartsWith("我的经历") && !input.CanUndo);
                    Pump(ui.SendAsync());
                    Assert(fake.Calls == 0 && ui.Current.Turns.Count == 0);
                    key.Password = Token;
                    stage = 24;
                    Pump(ui.SendAsync());
                    stage = 41;
                    Assert(ui.Current.Turns.Count == 1);
                    stage = 42;
                    Assert(input.Text.Length == 0 && !fake.Body.Contains("仅在通用模式保留"));
                    stage = 43;
                    input.Text = "请给一个更具体的例子。";
                    fake.Status = 401;
                    Pump(ui.SendAsync());
                    stage = 44;
                    Assert(ui.Current.Turns.Count == 1 && input.Text.Length > 0);
                    stage = 45;
                    Assert(fake.Body.Contains("我的经历适合投递"));
                    stage = 46;
                    Assert(!((TextBlock)root.FindName("Status")).Text.Contains(Token));
                    fake.Status = 200;
                    fake.Answer = "可以按“问题、分析、行动、结果”组织。例如先交代某次业务指标的变化，再写出你如何排查、如何验证判断，最后补充真实结果。";
                    Pump(ui.SendAsync());
                    stage = 47;
                    Assert(ui.Current.Turns.Count == 2);
                    stage = 25;
                    Layout(root, 1080, 705, snapshots ? "legacy-chat.png" : null);
                    stage = 26;
                    ui.ToggleReading();
                    Assert(((Border)root.FindName("Sidebar")).Visibility == Visibility.Collapsed);
                    Assert(((StackPanel)root.FindName("Composer")).Visibility == Visibility.Collapsed);
                    ui.ToggleReading();
                    Click(root, "General");
                    Assert(input.Text == "仅在通用模式保留" && ui.Current.Turns.Count == 0);
                    stage = 27;
                    fake.Delay = true;
                    var pending = ui.SendAsync();
                    Assert(!pending.IsCompleted && input.IsReadOnly);
                    Pump(ui.SendAsync());
                    Assert(fake.Calls == 4);
                    Click(root, "Halt");
                    Pump(pending);
                    Assert(!input.IsReadOnly && ui.Current.Turns.Count == 0 && input.Text == "仅在通用模式保留");
                    Assert(!fake.Body.Contains("我的经历适合投递") && fake.Body.Contains("仅在通用模式保留"));
                    var status = (TextBlock)root.FindName("Status");
                    Assert(status.Text.Contains("计费"));
                    stage = 50;
                    int failures = 0;
                    var checking = ui.CheckAsync();
                    Assert(!checking.IsCompleted && input.IsReadOnly);
                    Click(root, "Halt");
                    Pump(checking);
                    if (!status.Text.Contains("检查更新") || status.Text.Contains("模型") || status.Text.Contains("计费")) failures |= 2;
                    Assert(!input.IsReadOnly && input.Text == "仅在通用模式保留");
                    fake.Delay = false;
                    input.Text = "";
                    ui.ToggleReading();
                    Click(root, "Prompt0");
                    var composer = (StackPanel)root.FindName("Composer");
                    if (composer.Visibility != Visibility.Visible || !input.Text.Contains("原文")) failures |= 1;
                    if (composer.Visibility != Visibility.Visible) ui.ToggleReading();
                    string draft = "这段回答比较长";
                    input.Text = draft;
                    ui.ToggleReading();
                    Click(root, "Prompt1");  // No window means replacement confirmation is declined.
                    Assert(composer.Visibility == Visibility.Collapsed && input.Text == draft);
                    ui.ToggleReading();
                    fake.Finish = "length";
                    fake.Answer = "未完待续的内容 " + Token;
                    Pump(ui.SendAsync());
                    var messages = (StackPanel)root.FindName("Messages");
                    if (messages.Children.Count == 0 || !status.Text.Contains("截断") ||
                        ui.Current.Turns.Count != 0 || input.Text != draft) failures |= 4;
                    stage = 50 + failures;
                    Assert(failures == 0);
                    stage = 58;
                    var panel = (StackPanel)((Border)messages.Children[messages.Children.Count - 1]).Child;
                    var body = ((TextBox)panel.Children[1]).Text;
                    Assert(((TextBlock)panel.Children[0]).Text.Contains("临时") && body.Contains("未完待续") && !body.Contains(Token));
                    Assert(((Button)root.FindName("Copy")).IsEnabled);
                    Assert(ui.Current.Latest.Contains("截断") && !ui.Current.Latest.Contains(Token));
                    Click(root, "Career");
                    Assert(messages.Children.Count == 4);
                    Click(root, "General");
                    Assert(messages.Children.Count > 0 && input.Text == draft);
                    fake.Finish = "stop";
                    fake.Answer = "回答完成";
                    Pump(ui.SendAsync());
                    Assert(!fake.Body.Contains("未完待续") && messages.Children.Count == 2 &&
                        ui.Current.Turns.Count == 1 && input.Text.Length == 0);
                    Click(root, "Forget");
                    Assert(key.Password.Length == 0);
                    Assert(fake.Calls == 7);
                    stage = 60;
                    Assert(ui.DraftNotice() == "");
                    var box = (ScrollViewer)root.FindName("Viewport");
                    key.Password = Token;
                    input.Text = "请给出长文示例";
                    fake.Answer = String.Concat(Enumerable.Repeat("测试全屏阅读位置和长段落自动换行。", 500));
                    Pump(ui.SendAsync());
                    Layout(root, 850, 600, null);
                    ui.CompleteMessageLayout();
                    box.ScrollToVerticalOffset(box.ScrollableHeight * 0.4);
                    root.UpdateLayout();
                    double before = box.VerticalOffset;
                    Assert(before > 100 && box.ScrollableHeight > before + 100);
                    stage = 61;
                    ui.ToggleReading();
                    Assert(box.VerticalOffset > 0 && box.VerticalOffset < box.ScrollableHeight);
                    ui.ToggleReading();
                    Assert(Math.Abs(box.VerticalOffset - before) < 4);
                    stage = 63;
                    ui.ToggleReading();
                    box.ScrollToVerticalOffset(box.ScrollableHeight * 0.7);
                    root.UpdateLayout();
                    double moved = box.VerticalOffset;
                    ui.ToggleReading();
                    Assert(box.VerticalOffset > before && box.VerticalOffset < box.ScrollableHeight);
                    ui.ToggleReading();
                    Assert(Math.Abs(box.VerticalOffset - moved) < 4);
                    stage = 62;
                    box.ScrollToEnd();
                    root.UpdateLayout();
                    ui.ToggleReading();
                    Assert(Math.Abs(box.VerticalOffset - box.ScrollableHeight) < 1);
                    key.Clear();
                }
                return 0;
            }
            catch (Exception) { return stage; }
        }
    }
}
