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
        private static readonly Brush Green = ColorOf("#106757"), Ink = ColorOf("#172E2C"), Muted = ColorOf("#386E60");
        private readonly Session career = new Session(true), general = new Session(false);
        private readonly Service service;
        private readonly Window owner;
        private readonly LanguagePreference preference;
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

        public Workspace(Service network, Window window, LanguagePreference preference = null)
        {
            service = network;
            owner = window;
            this.preference = preference;
            using (var stream = typeof(Workspace).Assembly.GetManifestResourceStream("Shell.xaml"))
                Root = (Grid)XamlReader.Load(stream);
            Current = career;
            Find<Image>("Logo").Source = Program.LoadIcon();
            input = Find<TextBox>("Input");
            password = Find<PasswordBox>("Token");
            messages = Find<StackPanel>("Messages");
            viewport = Find<ScrollViewer>("Viewport");
            Btn("Career").Click += delegate { Select(career); };
            Btn("General").Click += delegate { Select(general); };
            Btn("Reset").Click += delegate { Reset(); };
            Btn("Forget").Click += delegate { password.Clear(); Info(UiText.KeyCleared); };
            Btn("Read").Click += delegate { ToggleReading(); };
            Btn("Halt").Click += delegate { Cancel(); };
            Btn("Send").Click += async delegate { await SendAsync(); };
            Btn("Copy").Click += delegate { Copy(); };
            Btn("Language").Click += delegate { SwitchLanguage(); };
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
                    if (!closing) Info(secret.Length == 0 ? UiText.NoKey : UiText.KeyReady);
                }
            };
            Btn("Forget").IsEnabled = false;
            if (owner != null)
            {
                owner.Closing += Closing;
                owner.PreviewKeyDown += Keys;
            }
            ApplyLanguage();
            Draw();
            Info(UiText.Ready);
        }

        private void ApplyLanguage()
        {
            UiText.Apply(Root.Resources);
            if (owner != null) owner.Title = Program.Title + "  " + Service.Current;
            Label("Badge").Text = UiText.Badge + Service.Current;
            Label("Model").Text = Service.Model + "    ·    " + UiText.ModelHint;
            Btn("Read").Content = reading ? UiText.ExitRead : UiText.Read;
        }

        private void SwitchLanguage()
        {
            if (active != null || closing) return;
            UiText.English = !UiText.English;
            ApplyLanguage();
            // Re-label in place so selection, undo, drafts, secrets and original messages stay intact.
            DrawLabels();
            UpdateCopy(false);
            Changed();
            if (preference != null && !preference.Save(UiText.English))
                Info(UiText.TemporaryLanguage, true);
            else
                using (var secret = password.SecurePassword)
                    Info(secret.Length == 0 ? UiText.Ready : UiText.KeyReady);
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
            Label("Counter").Text = UiText.Counter + input.Text.Length.ToString("N0") + " / 16,000";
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

        private void DrawLabels()
        {
            bool isCareer = Current.Career;
            Label("CareerLabel").Text = ModeLabel(career);
            Label("GeneralLabel").Text = ModeLabel(general);
            StyleMode("Career", isCareer);
            StyleMode("General", !isCareer);
            Label("Heading").Text = Current.Label;
            Label("Hero").Text = isCareer ? UiText.CareerHero : UiText.GeneralHero;
            Label("Placeholder").Text = isCareer ? UiText.CareerInput : UiText.GeneralInput;
            for (int i = 0; i < 3; i++) Label("Example"+i).Text = UiText.Example(isCareer, i, false);
        }

        private void Draw()
        {
            DrawLabels();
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
            return mode.Label + (mode != Current && !String.IsNullOrWhiteSpace(mode.Draft) ? UiText.Draft : "");
        }

        internal string DraftNotice()
        {
            bool a = !String.IsNullOrWhiteSpace(career.Draft);
            bool b = !String.IsNullOrWhiteSpace(general.Draft);
            if (!a && !b) return "";
            return (a && b ? UiText.BothDrafts : a ? UiText.CareerDraft : UiText.GeneralDraft) + "\n\n";
        }

        private void Select(Session value)
        {
            if (active != null || value == Current || closing) return;
            Current.Scroll = viewport.VerticalOffset;
            Current = value;
            Draw();
            Info(String.Format(UiText.Switched, value.Label));
        }

        private void Reset()
        {
            if (active != null || closing) return;
            if (Current.HasWork && !Confirm(String.Format(UiText.ResetConfirm, Current.Label))) return;
            Current.Clear();
            Draw();
            Info(UiText.ResetDone);
            input.Focus();
        }

        private void FillExample(int index)
        {
            if (active != null || closing) return;
            if (!String.IsNullOrWhiteSpace(input.Text) && !Confirm(UiText.ReplaceConfirm)) return;
            if (reading) ToggleReading();
            input.Text = UiText.Example(Current.Career, index, true);
            input.CaretIndex = input.Text.Length;
            input.Focus();
        }

        private FrameworkElement AddMessage(string text, bool assistant, bool truncated = false)
        {
            var panel = new StackPanel();
            var role = new TextBlock {
                Foreground = truncated ? ColorOf("#A44525") : assistant ? Green : Muted, TextWrapping = TextWrapping.Wrap,
                FontSize = 13, FontWeight = FontWeights.SemiBold, Margin = new Thickness(2,0,0,6)
            };
            role.SetResourceReference(TextBlock.TextProperty, truncated ? "TemporaryRole" : assistant ? "Brand" : "UserRole");
            panel.Children.Add(role);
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
            foreach (var button in new [] { "Career", "General", "Reset", "Update", "Language", "Forget", "Prompt0", "Prompt1", "Prompt2", "Copy" })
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
            string question = Current.Draft;
            if (Current.Turns.Count >= Session.MaxTurns) { Info(UiText.TurnLimit, true); return; }
            if (String.IsNullOrWhiteSpace(question) || Current.Draft.Length > Session.MaxInput) { Info(UiText.InputLimit, true); return; }
            string key = password.Password.Trim();
            if (!Service.ValidKey(key)) { Info(UiText.InvalidKey, true); if (owner != null) password.Focus(); return; }
            if (question.Contains(key)) { Info(UiText.KeyInQuestion, true); return; }
            using (var cancel = new CancellationTokenSource())
            {
                active = cancel;
                Busy(true);
                Info(UiText.Waiting);
                try
                {
                    string body = Current.RequestBody(question);
                    if (body.Contains(key)) throw new DisplayError(UiText.KeyInChat);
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
                        Info(UiText.Truncated, true);
                    else Info(UiText.Received);
                }
                catch (Exception ex) { Failure(ex, cancel, UiText.Stopped); }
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
                Info(UiText.Checking);
                try
                {
                    Release found = await service.CheckAsync(cancel.Token);
                    if (closing) return;
                    cancel.Token.ThrowIfCancellationRequested();
                    if (found == null) { Info(UiText.UpToDate); return; }
                    string announcement = String.Format(UiText.Found, found.Number);
                    Info(announcement);
                    if (Confirm(announcement + "\n\n" + String.Format(UiText.OpenRelease, found.File)))
                    {
                        try { Process.Start(new ProcessStartInfo(found.Page) { UseShellExecute = true }); }
                        catch (Exception) { Info(String.Format(UiText.BrowserError, found.Page), true); }
                    }
                }
                catch (Exception ex) { Failure(ex, cancel, UiText.CheckStopped); }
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
            else Info(error is DisplayError ? error.Message : UiText.OperationError, true);
        }

        private void Cancel()
        {
            if (active == null || closing) return;
            Btn("Halt").IsEnabled = false;
            Info(UiText.Stopping);
            active.Cancel();
        }

        private bool Confirm(string message)
        {
            return owner != null && Notice.Show(owner, Program.Title, message, true);
        }

        private void UpdateCopy(bool busy)
        {
            Btn("Copy").IsEnabled = !busy && (Current.Preview != null || Current.Turns.Count > 0);
            Btn("Copy").ToolTip = Current.Preview == null ? UiText.CopyFull : UiText.CopyPartial;
        }

        private void Copy()
        {
            if (owner == null) return;
            string text = Current.Latest;
            if (text == null) return;
            try
            {
                Clipboard.SetText(text);
                Info(UiText.Copied);
            }
            catch (Exception) { Info(UiText.CopyError, true); }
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
            Btn("Read").Content = reading ? UiText.ExitRead : UiText.Read;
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
                !Confirm(DraftNotice() + (active == null ? "" : UiText.PendingExit) +
                    UiText.Exit))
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
            if (owner != null) Notice.Show(owner, (string)Root.Resources["AboutLabel"], UiText.About(), false);
        }
    }
}
