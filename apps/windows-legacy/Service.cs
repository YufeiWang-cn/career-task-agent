using System;
using System.Collections.Generic;
using System.Linq;
using System.Net;
using System.Net.Http;
using System.Net.Http.Headers;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;

namespace CareerTaskLegacy
{
    internal sealed class DisplayError : Exception
    {
        internal DisplayError(string text) : base(text) {}
    }

    internal sealed class Turn
    {
        public readonly string Question, Answer;
        public Turn(string question, string answer) { Question = question; Answer = answer; }
    }

    internal sealed class Reply
    {
        public readonly string Text;
        public readonly bool Truncated;
        public Reply(string text, bool truncated) { Text = text; Truncated = truncated; }
    }

    internal sealed class Session
    {
        public const int MaxInput = 16000, MaxHistory = 12, ContextChars = 40000, MaxTurns = 60;
        public readonly bool Career;
        public readonly List<Turn> Turns = new List<Turn>();
        public string Draft = "";
        public double Scroll = Double.PositiveInfinity;
        // Never include a partial answer in Turns or in the next request.
        public Turn Preview;
        public bool HasWork { get { return Draft.Length > 0 || Turns.Count != 0 || Preview != null; } }
        public string Latest
        {
            get
            {
                if (Preview != null) return UiText.Partial + Preview.Answer;
                return Turns.Count == 0 ? null : Turns[Turns.Count - 1].Answer;
            }
        }
        public string Label { get { return Career ? UiText.Career : UiText.General; } }
        public Session(bool career) { Career = career; }
        public void Clear()
        {
            Turns.Clear();
            Preview = null;
            Draft = "";
            Scroll = Double.PositiveInfinity;
        }

        public string RequestBody(string question)
        {
            if (String.IsNullOrWhiteSpace(question) || question.Length > MaxInput)
                throw new DisplayError(UiText.InputLimit);
            string prompt = UiText.SystemPrompt(Career);
            var messages = new List<object> { new { role = "system", content = prompt } };
            int start = Turns.Count;
            int remaining = ContextChars - question.Length;
            while (start > 0 && Turns.Count - start < MaxHistory)
            {
                Turn turn = Turns[start-1];
                remaining -= turn.Question.Length + turn.Answer.Length;
                if (remaining < 0) break;
                start--;
            }
            for (int i = start; i < Turns.Count; i++)
            {
                messages.Add(new { role = "user", content = Turns[i].Question });
                messages.Add(new { role = "assistant", content = Turns[i].Answer });
            }
            messages.Add(new { role = "user", content = question });
            return Service.Json().Serialize(new { model = Service.Model, messages, stream = false });
        }
    }

    internal sealed class Release
    {
        public readonly string Page, File, Number;
        public Release(string version)
        {
            Number = version;
            Page = Service.Releases + "/tag/v" + version;
            File = "CareerTask-Legacy-Setup-" + version + ".exe";
        }
    }

    internal sealed class Service : IDisposable
    {
        internal const string Model = "deepseek-v4-pro";
        internal const string Current = BuildInfo.Version;
        internal const string Endpoint = "https://api.deepseek.com/chat/completions";
        internal const string Repository = "YufeiWang-cn/career-task-agent";
        internal const string Releases = "https://github.com/" + Repository + "/releases";
        internal const string UpdateUrl = "https://api.github.com/repos/" + Repository + "/releases/latest";
        private const int MaxJson = 1024 * 1024;
        private readonly HttpClient http;

        public Service(HttpMessageHandler handler)
        {
            http = new HttpClient(handler) {
                Timeout = Timeout.InfiniteTimeSpan, MaxResponseContentBufferSize = MaxJson
            };
        }

        public static Service Online()
        {
            // In-process protocol choice only. Leave certificate validation and the OS configuration intact.
            if (Environment.OSVersion.Version < new Version(6, 3))
                ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12;
            return new Service(new HttpClientHandler {
                AllowAutoRedirect = false, UseCookies = false, UseDefaultCredentials = false
            });
        }

        internal static JavaScriptSerializer Json()
        {
            return new JavaScriptSerializer { MaxJsonLength = MaxJson, RecursionLimit = 32 };
        }

        public void Dispose() { http.Dispose(); }

        internal static bool ValidKey(string key)
        {
            return key != null && Regex.IsMatch(key, @"\A[A-Za-z0-9._~-]{8,256}\z");
        }

        private async Task<string> Fetch(HttpRequestMessage request, bool chat, CancellationToken stop)
        {
            request.Headers.UserAgent.ParseAdd("CareerTask-Legacy/" + Current);
            request.Headers.Accept.ParseAdd(chat ? "application/json" : "application/vnd.github+json");
            using (var limit = CancellationTokenSource.CreateLinkedTokenSource(stop))
            {
                limit.CancelAfter(TimeSpan.FromSeconds(chat ? 180 : 12));
                try
                {
                    using (var response = await http.SendAsync(request, HttpCompletionOption.ResponseContentRead, limit.Token).ConfigureAwait(false))
                    {
                        limit.Token.ThrowIfCancellationRequested();
                        int code = (int)response.StatusCode;
                        if (code != 200)
                        {
                            if (!chat) throw new DisplayError(code == 403 || code == 429
                                ? UiText.UpdateLimit
                                : UiText.UpdateFailed);
                            if (code == 401 || code == 403) throw new DisplayError(UiText.Denied);
                            if (code == 402) throw new DisplayError(UiText.NoBalance);
                            if (code == 429) throw new DisplayError(UiText.RateLimit);
                            if (code == 400 || code == 422) throw new DisplayError(UiText.Rejected);
                            throw new DisplayError(UiText.Unavailable);
                        }
                        byte[] bytes = await response.Content.ReadAsByteArrayAsync().ConfigureAwait(false);
                        limit.Token.ThrowIfCancellationRequested();
                        if (bytes.Length > (chat ? MaxJson : 512 * 1024)) throw new DisplayError(UiText.TooLarge);
                        return new UTF8Encoding(false, true).GetString(bytes);
                    }
                }
                catch (DisplayError) { throw; }
                catch (Exception)
                {
                    stop.ThrowIfCancellationRequested();
                    if (limit.IsCancellationRequested)
                        throw new DisplayError(chat ? UiText.Timeout : UiText.UpdateTimeout);
                    throw new DisplayError(String.Format(UiText.Connectivity, chat ? "DeepSeek" : "GitHub"));
                }
            }
        }

        public async Task<Reply> ChatAsync(string key, string body, CancellationToken stop)
        {
            if (!ValidKey(key)) throw new DisplayError(UiText.InvalidKey);
            using (var request = new HttpRequestMessage(HttpMethod.Post, Endpoint))
            {
                request.Headers.Authorization = new AuthenticationHeaderValue("Bearer", key);
                request.Content = new StringContent(body, new UTF8Encoding(false), "application/json");
                var json = await Fetch(request, true, stop).ConfigureAwait(false);
                stop.ThrowIfCancellationRequested();
                return Answer(json, key);
            }
        }

        public async Task<Release> CheckAsync(CancellationToken stop)
        {
            using (var request = new HttpRequestMessage(HttpMethod.Get, UpdateUrl))
            {
                var json = await Fetch(request, false, stop).ConfigureAwait(false);
                stop.ThrowIfCancellationRequested();
                return ParseUpdate(json);
            }
        }

        private static object Field(object obj, string name)
        {
            var dict = obj as Dictionary<string, object>;
            object value;
            return dict != null && dict.TryGetValue(name, out value) ? value : null;
        }

        internal static Reply Answer(string json, string key)
        {
            try
            {
                object root = Json().DeserializeObject(json);
                var choices = Field(root, "choices") as object[];
                if (choices != null && choices.Length > 0)
                {
                    object message = Field(choices[0], "message");
                    string answer = Field(message, "content") as string;
                    string reason = Field(choices[0], "finish_reason") as string;
                    if (Field(message, "role") as string == "assistant" && (reason == "length" || reason == "stop"))
                    {
                        if (!String.IsNullOrWhiteSpace(answer))
                        {
                            string text = answer.Replace(key, UiText.Hidden);
                            if (text.Length > 80000)
                                return new Reply(text.Substring(0, Char.IsHighSurrogate(text[79999]) ? 79999 : 80000), true);
                            return new Reply(text, reason == "length");
                        }
                        if (reason == "length") throw new DisplayError(UiText.NoText);
                    }
                }
            }
            catch (DisplayError) { throw; }
            catch (Exception) {}
            throw new DisplayError(UiText.Incomplete);
        }

        internal static Release ParseUpdate(string json)
        {
            try
            {
                var root = Json().DeserializeObject(json);
                string tag = Field(root, "tag_name") as string;
                if (!Object.Equals(Field(root, "draft"), false) || !Object.Equals(Field(root, "prerelease"), false) ||
                    tag == null || tag.Length > 32 || !Regex.IsMatch(tag, @"\Av(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\z"))
                    throw new FormatException();
                var version = new Version(tag.Substring(1));
                var release = new Release(version.ToString(3));
                if (Field(root, "html_url") as string != release.Page) throw new FormatException();
                var assets = Field(root, "assets") as object[];
                if (assets == null) throw new FormatException();
                var matches = assets.Where(item => Field(item, "name") as string == release.File).ToArray();
                if (matches.Length == 0) throw new DisplayError(UiText.NoLegacy);
                if (matches.Length != 1) throw new FormatException();
                object asset = matches[0];
                object size = Field(asset, "size");
                if (!(size is int || size is long) || Convert.ToInt64(size) <= 0 ||
                    Field(asset, "state") as string != "uploaded" ||
                    Field(asset, "browser_download_url") as string != Releases + "/download/" + tag + "/" + release.File)
                    throw new FormatException();
                return version > new Version(Current) ? release : null;
            }
            catch (DisplayError) { throw; }
            catch (Exception) {}
            throw new DisplayError(UiText.BadUpdate);
        }
    }
}
