using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using System.Threading;
using Realms;
using Realms.Schema;

namespace LazerRealmReader
{
    internal static class Program
    {
        private static int Main(string[] args)
        {
            Console.OutputEncoding = new UTF8Encoding(false);

            if (args.Length < 1)
            {
                Console.Error.WriteLine("Usage: lazer_realm_reader.exe <lazer_dir_or_client.realm> [--out <json_path>]");
                return 2;
            }

            string inputPath = args[0];
            string outPath = null;
            for (int i = 1; i < args.Length - 1; i++)
            {
                if (args[i] == "--out")
                {
                    outPath = args[i + 1];
                }
            }

            string realmPath = File.Exists(inputPath)
                ? inputPath
                : Path.Combine(inputPath, "client.realm");

            if (!File.Exists(realmPath))
            {
                Console.Error.WriteLine("client.realm not found at: " + realmPath);
                return 3;
            }

            string tempDir = Path.Combine(
                Path.GetTempPath(),
                "OsuMusicPlayer_realm_" + Guid.NewGuid().ToString("N")
            );

            Exception lastError = null;
            for (int attempt = 0; attempt < 3; attempt++)
            {
                try
                {
                    if (Directory.Exists(tempDir))
                    {
                        try { Directory.Delete(tempDir, true); } catch { }
                    }
                    Directory.CreateDirectory(tempDir);
                    string tempRealm = Path.Combine(tempDir, "client.realm");

                    // Copy with ReadWrite|Delete share so we never lock or touch osu!lazer's live DB
                    using (var src = new FileStream(realmPath, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
                    using (var dst = new FileStream(tempRealm, FileMode.Create, FileAccess.Write, FileShare.None))
                    {
                        src.CopyTo(dst, 1024 * 1024);
                    }

                    var config = new RealmConfiguration(tempRealm)
                    {
                        IsReadOnly = true,
                        IsDynamic = true
                    };

                    using (var realm = Realm.GetInstance(config))
                    {
                        if (!string.IsNullOrEmpty(outPath))
                        {
                            using (var writer = new StreamWriter(outPath, false, new UTF8Encoding(false)))
                            {
                                DumpRealmToJson(realm, writer);
                            }
                        }
                        else
                        {
                            DumpRealmToJson(realm, Console.Out);
                        }
                    }

                    return 0;
                }
                catch (Exception ex)
                {
                    lastError = ex;
                    if (attempt < 2)
                    {
                        Thread.Sleep(200);
                    }
                }
                finally
                {
                    try
                    {
                        if (Directory.Exists(tempDir))
                        {
                            Directory.Delete(tempDir, true);
                        }
                    }
                    catch { }
                }
            }

            Console.Error.WriteLine("Failed to read client.realm: " + (lastError != null ? lastError.ToString() : "unknown error"));
            return 1;
        }

        private static string FindSchemaName(Realm realm, params string[] candidates)
        {
            foreach (var name in candidates)
            {
                ObjectSchema found;
                if (realm.Schema.TryFindObjectSchema(name, out found))
                {
                    return name;
                }
            }
            return null;
        }

        private static bool HasProp(IRealmObjectBase obj, string prop)
        {
            if (obj == null) return false;
            Property p;
            return obj.ObjectSchema.TryFindProperty(prop, out p);
        }

        private static string GetString(IRealmObjectBase obj, params string[] names)
        {
            if (obj == null) return "";
            foreach (var name in names)
            {
                Property p;
                if (obj.ObjectSchema.TryFindProperty(name, out p))
                {
                    try
                    {
                        var val = obj.DynamicApi.Get<RealmValue>(name);
                        if (val.Type == RealmValueType.String)
                            return val.AsString() ?? "";
                        if (val.Type == RealmValueType.Guid)
                            return val.AsGuid().ToString();
                        if (val.Type != RealmValueType.Null)
                            return val.ToString() ?? "";
                    }
                    catch { }
                }
            }
            return "";
        }

        private static bool GetBool(IRealmObjectBase obj, params string[] names)
        {
            if (obj == null) return false;
            foreach (var name in names)
            {
                Property p;
                if (obj.ObjectSchema.TryFindProperty(name, out p))
                {
                    try
                    {
                        var val = obj.DynamicApi.Get<RealmValue>(name);
                        if (val.Type == RealmValueType.Bool)
                            return val.AsBool();
                    }
                    catch { }
                }
            }
            return false;
        }

        private static double GetDouble(IRealmObjectBase obj, params string[] names)
        {
            if (obj == null) return 0.0;
            foreach (var name in names)
            {
                Property p;
                if (obj.ObjectSchema.TryFindProperty(name, out p))
                {
                    try
                    {
                        var val = obj.DynamicApi.Get<RealmValue>(name);
                        if (val.Type == RealmValueType.Double) return val.AsDouble();
                        if (val.Type == RealmValueType.Float) return val.AsFloat();
                        if (val.Type == RealmValueType.Int) return val.AsInt64();
                    }
                    catch { }
                }
            }
            return 0.0;
        }

        private static long GetInt64(IRealmObjectBase obj, params string[] names)
        {
            if (obj == null) return 0L;
            foreach (var name in names)
            {
                Property p;
                if (obj.ObjectSchema.TryFindProperty(name, out p))
                {
                    try
                    {
                        var val = obj.DynamicApi.Get<RealmValue>(name);
                        if (val.Type == RealmValueType.Int) return val.AsInt64();
                        if (val.Type == RealmValueType.Double) return (long)val.AsDouble();
                    }
                    catch { }
                }
            }
            return 0L;
        }

        private static double GetUnixSeconds(IRealmObjectBase obj, params string[] names)
        {
            if (obj == null) return 0.0;
            foreach (var name in names)
            {
                Property p;
                if (obj.ObjectSchema.TryFindProperty(name, out p))
                {
                    try
                    {
                        var val = obj.DynamicApi.Get<RealmValue>(name);
                        if (val.Type == RealmValueType.Date)
                            return val.AsDate().ToUnixTimeSeconds();
                    }
                    catch { }
                }
            }
            return 0.0;
        }

        private static IRealmObjectBase GetObject(IRealmObjectBase obj, params string[] names)
        {
            if (obj == null) return null;
            foreach (var name in names)
            {
                Property p;
                if (obj.ObjectSchema.TryFindProperty(name, out p))
                {
                    try
                    {
                        var val = obj.DynamicApi.Get<RealmValue>(name);
                        if (val.Type == RealmValueType.Object)
                            return val.AsIRealmObject();
                    }
                    catch { }
                }
            }
            return null;
        }

        private static IList<IRealmObjectBase> GetObjectList(IRealmObjectBase obj, string name)
        {
            if (obj == null || !HasProp(obj, name)) return null;
            try
            {
                return obj.DynamicApi.GetList<IRealmObjectBase>(name);
            }
            catch
            {
                try
                {
                    var emb = obj.DynamicApi.GetList<IEmbeddedObject>(name);
                    var res = new List<IRealmObjectBase>(emb.Count);
                    foreach (var item in emb) res.Add(item);
                    return res;
                }
                catch
                {
                    try
                    {
                        var reg = obj.DynamicApi.GetList<IRealmObject>(name);
                        var res = new List<IRealmObjectBase>(reg.Count);
                        foreach (var item in reg) res.Add(item);
                        return res;
                    }
                    catch
                    {
                        return null;
                    }
                }
            }
        }

        private static IList<string> GetStringList(IRealmObjectBase obj, string name)
        {
            if (obj == null || !HasProp(obj, name)) return null;
            try
            {
                return obj.DynamicApi.GetList<string>(name);
            }
            catch
            {
                return null;
            }
        }

        private static void DumpRealmToJson(Realm realm, TextWriter w)
        {
            w.Write("{\"schema_tables\":[");
            bool firstTbl = true;
            foreach (var os in realm.Schema)
            {
                if (!firstTbl) w.Write(',');
                firstTbl = false;
                WriteJsonString(w, os.Name);
            }
            w.Write("],\"beatmap_sets\":[");

            string setTable = FindSchemaName(realm, "BeatmapSet", "BeatmapSetInfo", "RealmBeatmapSet");
            bool firstSet = true;
            if (setTable != null)
            {
                foreach (var setObj in realm.DynamicApi.All(setTable))
                {
                    if (GetBool(setObj, "DeletePending")) continue;

                    if (!firstSet) w.Write(',');
                    firstSet = false;

                    w.Write('{');
                    WriteKeyVal(w, "id", GetString(setObj, "ID")); w.Write(',');
                    WriteKeyVal(w, "online_id", GetInt64(setObj, "OnlineID")); w.Write(',');
                    WriteKeyVal(w, "date_added", GetUnixSeconds(setObj, "DateAdded")); w.Write(',');

                    // Files
                    w.Write("\"files\":{");
                    var files = GetObjectList(setObj, "Files");
                    bool firstFile = true;
                    if (files != null)
                    {
                        var seen = new HashSet<string>(StringComparer.Ordinal);
                        foreach (var fu in files)
                        {
                            string fn = GetString(fu, "Filename");
                            var fileInfo = GetObject(fu, "File");
                            string hash = GetString(fileInfo, "Hash");
                            if (!string.IsNullOrEmpty(fn) && !string.IsNullOrEmpty(hash) && seen.Add(fn))
                            {
                                if (!firstFile) w.Write(',');
                                firstFile = false;
                                WriteJsonString(w, fn);
                                w.Write(':');
                                WriteJsonString(w, hash);
                            }
                        }
                    }
                    w.Write("},\"beatmaps\":[");

                    // Beatmaps
                    var beatmaps = GetObjectList(setObj, "Beatmaps");
                    bool firstBm = true;
                    if (beatmaps != null)
                    {
                        foreach (var bm in beatmaps)
                        {
                            if (!firstBm) w.Write(',');
                            firstBm = false;

                            var meta = GetObject(bm, "Metadata");
                            var author = GetObject(meta, "Author");
                            var ruleset = GetObject(bm, "Ruleset");

                            string creator = GetString(author, "Username");
                            if (string.IsNullOrEmpty(creator))
                                creator = GetString(meta, "AuthorString", "Creator");

                            w.Write('{');
                            WriteKeyVal(w, "id", GetString(bm, "ID")); w.Write(',');
                            WriteKeyVal(w, "online_id", GetInt64(bm, "OnlineID")); w.Write(',');
                            WriteKeyVal(w, "difficulty_name", GetString(bm, "DifficultyName")); w.Write(',');
                            WriteKeyVal(w, "md5_hash", GetString(bm, "MD5Hash")); w.Write(',');
                            WriteKeyVal(w, "hash", GetString(bm, "Hash")); w.Write(',');
                            WriteKeyVal(w, "length", GetDouble(bm, "Length")); w.Write(',');
                            WriteKeyVal(w, "bpm", GetDouble(bm, "BPM")); w.Write(',');
                            WriteKeyVal(w, "star_rating", GetDouble(bm, "StarRating")); w.Write(',');
                            WriteKeyVal(w, "ruleset", GetString(ruleset, "ShortName")); w.Write(',');
                            WriteKeyVal(w, "ruleset_id", GetInt64(ruleset, "OnlineID")); w.Write(',');
                            WriteKeyVal(w, "title", GetString(meta, "Title")); w.Write(',');
                            WriteKeyVal(w, "title_unicode", GetString(meta, "TitleUnicode")); w.Write(',');
                            WriteKeyVal(w, "artist", GetString(meta, "Artist")); w.Write(',');
                            WriteKeyVal(w, "artist_unicode", GetString(meta, "ArtistUnicode")); w.Write(',');
                            WriteKeyVal(w, "creator", creator); w.Write(',');
                            WriteKeyVal(w, "source", GetString(meta, "Source")); w.Write(',');
                            WriteKeyVal(w, "tags", GetString(meta, "Tags")); w.Write(',');
                            WriteKeyVal(w, "preview_time", GetInt64(meta, "PreviewTime")); w.Write(',');
                            WriteKeyVal(w, "audio_file", GetString(meta, "AudioFile")); w.Write(',');
                            WriteKeyVal(w, "background_file", GetString(meta, "BackgroundFile"));
                            w.Write('}');
                        }
                    }

                    w.Write("]}");
                }
            }

            w.Write("],\"collections\":[");
            string colTable = FindSchemaName(realm, "BeatmapCollection");
            bool firstCol = true;
            if (colTable != null)
            {
                foreach (var col in realm.DynamicApi.All(colTable))
                {
                    if (!firstCol) w.Write(',');
                    firstCol = false;

                    w.Write('{');
                    WriteKeyVal(w, "name", GetString(col, "Name"));
                    w.Write(",\"hashes\":[");
                    var hashes = GetStringList(col, "BeatmapMD5Hashes");
                    bool firstH = true;
                    if (hashes != null)
                    {
                        foreach (var h in hashes)
                        {
                            if (string.IsNullOrEmpty(h)) continue;
                            if (!firstH) w.Write(',');
                            firstH = false;
                            WriteJsonString(w, h);
                        }
                    }
                    w.Write("]}");
                }
            }
            w.Write("]}");
            w.Flush();
        }

        private static void WriteKeyVal(TextWriter w, string key, string val)
        {
            WriteJsonString(w, key);
            w.Write(':');
            WriteJsonString(w, val ?? "");
        }

        private static void WriteKeyVal(TextWriter w, string key, long val)
        {
            WriteJsonString(w, key);
            w.Write(':');
            w.Write(val.ToString(CultureInfo.InvariantCulture));
        }

        private static void WriteKeyVal(TextWriter w, string key, double val)
        {
            WriteJsonString(w, key);
            w.Write(':');
            if (double.IsNaN(val) || double.IsInfinity(val))
                w.Write("0");
            else
                w.Write(val.ToString("R", CultureInfo.InvariantCulture));
        }

        private static void WriteJsonString(TextWriter w, string s)
        {
            w.Write('"');
            if (s != null)
            {
                for (int i = 0; i < s.Length; i++)
                {
                    char c = s[i];
                    switch (c)
                    {
                        case '"': w.Write("\\\""); break;
                        case '\\': w.Write("\\\\"); break;
                        case '\b': w.Write("\\b"); break;
                        case '\f': w.Write("\\f"); break;
                        case '\n': w.Write("\\n"); break;
                        case '\r': w.Write("\\r"); break;
                        case '\t': w.Write("\\t"); break;
                        default:
                            if (c < 0x20)
                            {
                                w.Write("\\u");
                                w.Write(((int)c).ToString("x4", CultureInfo.InvariantCulture));
                            }
                            else
                            {
                                w.Write(c);
                            }
                            break;
                    }
                }
            }
            w.Write('"');
        }
    }
}
