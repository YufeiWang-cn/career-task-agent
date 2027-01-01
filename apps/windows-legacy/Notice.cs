using System;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;

namespace CareerTaskLegacy
{
    // Native MessageBox button captions follow the OS language, not the selected app language.
    internal static class Notice
    {
        internal static DockPanel Content(string text, bool question, Action<bool> close)
        {
            var panel = new DockPanel { Margin = new Thickness(20) };
            var actions = new StackPanel {
                Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right,
                Margin = new Thickness(0, 16, 0, 0)
            };
            DockPanel.SetDock(actions, Dock.Bottom);
            panel.Children.Add(actions);
            panel.Children.Add(new ScrollViewer {
                Content = new TextBlock { Text = text, TextWrapping = TextWrapping.Wrap, FontSize = 14 },
                HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled,
                VerticalScrollBarVisibility = ScrollBarVisibility.Auto
            });

            if (question)
            {
                var accept = new Button { Content = UiText.Yes, MinWidth = 84, Padding = new Thickness(10, 5, 10, 5) };
                accept.Click += delegate { close(true); };
                actions.Children.Add(accept);
            }
            var dismiss = new Button {
                Content = question ? UiText.No : UiText.OK, IsDefault = true, IsCancel = true,
                MinWidth = 84, Margin = new Thickness(8, 0, 0, 0), Padding = new Thickness(10, 5, 10, 5)
            };
            dismiss.Click += delegate { close(false); };
            actions.Children.Add(dismiss);
            return panel;
        }

        internal static bool Show(Window owner, string title, string text, bool question)
        {
            var dialog = new Window {
                Owner = owner, Title = title, ShowInTaskbar = false, WindowStartupLocation = WindowStartupLocation.CenterOwner,
                Width = Math.Min(540, owner.ActualWidth), MaxHeight = Math.Min(620, owner.ActualHeight),
                SizeToContent = SizeToContent.Height, ResizeMode = ResizeMode.NoResize, Background = Brushes.White
            };
            dialog.Content = Content(text, question, accepted => dialog.DialogResult = accepted);
            return dialog.ShowDialog() == true;
        }
    }
}
