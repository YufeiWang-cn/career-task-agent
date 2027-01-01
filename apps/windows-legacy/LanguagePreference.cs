using System;
using System.Globalization;
using System.IO;
using System.Text;

namespace CareerTaskLegacy
{
    // This is the compatibility edition's only persistent setting. Never serialize the workspace.
    internal sealed class LanguagePreference
    {
        private readonly string path;

        internal LanguagePreference(string directory)
        {
            if (!String.IsNullOrEmpty(directory)) path = Path.Combine(directory, "language.txt");
        }

        internal static LanguagePreference ForCurrentUser()
        {
            string root = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            return new LanguagePreference(String.IsNullOrEmpty(root) ? null : Path.Combine(root, "CareerTaskLegacy"));
        }

        internal bool Read(CultureInfo fallback)
        {
            try
            {
                if (path != null && File.Exists(path) && new FileInfo(path).Length <= 16)
                {
                    var setting = File.ReadAllText(path, Encoding.ASCII).Trim();
                    if (setting == "zh" || setting == "en") return setting == "en";
                }
            }
            catch (IOException) {}
            catch (UnauthorizedAccessException) {}
            catch (System.Security.SecurityException) {}
            return fallback.TwoLetterISOLanguageName == "en";
        }

        internal bool Save(bool english)
        {
            if (path == null) return false;
            try
            {
                Directory.CreateDirectory(Path.GetDirectoryName(path));
                File.WriteAllText(path, english ? "en" : "zh", Encoding.ASCII);
                return true;
            }
            catch (IOException) {}
            catch (UnauthorizedAccessException) {}
            catch (System.Security.SecurityException) {}
            return false;
        }
    }
}
