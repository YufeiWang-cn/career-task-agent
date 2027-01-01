using System;
using System.Reflection;
using System.Runtime.Versioning;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;

[assembly: AssemblyTitle("职行助手 CareerTask 兼容版（实验性）")]
[assembly: AssemblyProduct("职行助手兼容版 CareerTask Legacy（实验性）")]
[assembly: AssemblyCompany("CareerTask")]
[assembly: AssemblyDescription("职行助手兼容版（实验性）")]
[assembly: AssemblyVersion(CareerTaskLegacy.Service.Current + ".0")]
[assembly: AssemblyFileVersion(CareerTaskLegacy.Service.Current + ".0")]
[assembly: AssemblyInformationalVersion(CareerTaskLegacy.Service.Current)]
[assembly: TargetFramework(".NETFramework,Version=v4.8", FrameworkDisplayName=".NET Framework 4.8")]

namespace CareerTaskLegacy
{
    internal static class Program
    {
        public static string Title { get { return UiText.Title; } }
        public static BitmapSource LoadIcon()
        {
            using (var stream = typeof(Program).Assembly.GetManifestResourceStream("Icon.ico"))
            {
                var decoder = new IconBitmapDecoder(stream, BitmapCreateOptions.PreservePixelFormat, BitmapCacheOption.OnLoad);
                var frame = decoder.Frames[0];
                foreach (var item in decoder.Frames)
                    if (item.PixelWidth > frame.PixelWidth) frame = item;
                frame.Freeze();
                return frame;
            }
        }

        [STAThread]
        private static int Main(string[] args)
        {
            // No Application.Run, Window, network handler, credentials or clipboard on the diagnostic path.
            if (args.Length != 0)
            {
                if (args[0] != "--self-check" || args.Length > 2 || (args.Length == 2 && args[1] != "--snapshot")) return 2;
                return Checks.Run(args.Length == 2);
            }
            try
            {
                var preference = LanguagePreference.ForCurrentUser();
                UiText.English = preference.Read(System.Globalization.CultureInfo.CurrentUICulture);
                var app = new Application();
                using (var service = Service.Online())
                {
                    var screen = SystemParameters.WorkArea;
                    var window = new Window {
                        Title = Title + "  " + Service.Current,
                        WindowStartupLocation = WindowStartupLocation.CenterScreen,
                        Width = Math.Min(1120, screen.Width),
                        Height = Math.Min(790, screen.Height),
                        MinWidth = Math.Min(740, screen.Width),
                        MinHeight = Math.Min(520, screen.Height),
                        Background = Brushes.White
                    };
                    var ui = new Workspace(service, window, preference);
                    window.Icon = ((Image)ui.Root.FindName("Logo")).Source;
                    window.Content = ui.Root;
                    return app.Run(window);
                }
            }
            catch (Exception)
            {
                MessageBox.Show(UiText.StartupError, Title, MessageBoxButton.OK, MessageBoxImage.Error);
                return 1;
            }
        }
    }
}
