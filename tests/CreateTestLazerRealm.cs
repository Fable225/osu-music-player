using System;
using System.IO;
using Realms;
using Realms.Schema;

namespace CreateTestLazerRealm
{
    internal static class Program
    {
        private static int Main(string[] args)
        {
            if (args.Length < 1)
            {
                Console.Error.WriteLine("Usage: CreateTestLazerRealm.exe <output_realm_path>");
                return 2;
            }
            string outPath = args[0];
            if (File.Exists(outPath)) File.Delete(outPath);

            var fileSchema = new ObjectSchema.Builder("File", ObjectSchema.ObjectType.RealmObject)
            {
                Property.Primitive("Hash", RealmValueType.String, isPrimaryKey: true, isNullable: false)
            };

            var fileUsageSchema = new ObjectSchema.Builder("RealmNamedFileUsage", ObjectSchema.ObjectType.EmbeddedObject)
            {
                Property.Primitive("Filename", RealmValueType.String, isNullable: false),
                Property.Object("File", "File")
            };

            var userSchema = new ObjectSchema.Builder("RealmUser", ObjectSchema.ObjectType.EmbeddedObject)
            {
                Property.Primitive("OnlineID", RealmValueType.Int),
                Property.Primitive("Username", RealmValueType.String, isNullable: false)
            };

            var rulesetSchema = new ObjectSchema.Builder("Ruleset", ObjectSchema.ObjectType.RealmObject)
            {
                Property.Primitive("ShortName", RealmValueType.String, isPrimaryKey: true, isNullable: false),
                Property.Primitive("OnlineID", RealmValueType.Int)
            };

            var metaSchema = new ObjectSchema.Builder("BeatmapMetadata", ObjectSchema.ObjectType.RealmObject)
            {
                Property.Primitive("Title", RealmValueType.String, isNullable: false),
                Property.Primitive("TitleUnicode", RealmValueType.String, isNullable: false),
                Property.Primitive("Artist", RealmValueType.String, isNullable: false),
                Property.Primitive("ArtistUnicode", RealmValueType.String, isNullable: false),
                Property.Object("Author", "RealmUser"),
                Property.Primitive("Source", RealmValueType.String, isNullable: false),
                Property.Primitive("Tags", RealmValueType.String, isNullable: false),
                Property.Primitive("PreviewTime", RealmValueType.Int),
                Property.Primitive("AudioFile", RealmValueType.String, isNullable: false),
                Property.Primitive("BackgroundFile", RealmValueType.String, isNullable: false)
            };

            var bmSchema = new ObjectSchema.Builder("Beatmap", ObjectSchema.ObjectType.RealmObject)
            {
                Property.Primitive("ID", RealmValueType.Guid, isPrimaryKey: true),
                Property.Primitive("OnlineID", RealmValueType.Int),
                Property.Primitive("DifficultyName", RealmValueType.String, isNullable: false),
                Property.Primitive("MD5Hash", RealmValueType.String, isNullable: false),
                Property.Primitive("Hash", RealmValueType.String, isNullable: false),
                Property.Primitive("Length", RealmValueType.Double),
                Property.Primitive("BPM", RealmValueType.Double),
                Property.Primitive("StarRating", RealmValueType.Double),
                Property.Object("Metadata", "BeatmapMetadata"),
                Property.Object("Ruleset", "Ruleset")
            };

            var setSchema = new ObjectSchema.Builder("BeatmapSet", ObjectSchema.ObjectType.RealmObject)
            {
                Property.Primitive("ID", RealmValueType.Guid, isPrimaryKey: true),
                Property.Primitive("OnlineID", RealmValueType.Int),
                Property.Primitive("DateAdded", RealmValueType.Date),
                Property.Primitive("DeletePending", RealmValueType.Bool),
                Property.ObjectList("Beatmaps", "Beatmap"),
                Property.ObjectList("Files", "RealmNamedFileUsage")
            };

            var colSchema = new ObjectSchema.Builder("BeatmapCollection", ObjectSchema.ObjectType.RealmObject)
            {
                Property.Primitive("ID", RealmValueType.Guid, isPrimaryKey: true),
                Property.Primitive("Name", RealmValueType.String, isNullable: false),
                Property.PrimitiveList("BeatmapMD5Hashes", RealmValueType.String, areElementsNullable: false)
            };

            var schema = new RealmSchema.Builder
            {
                fileSchema, fileUsageSchema, userSchema, rulesetSchema, metaSchema, bmSchema, setSchema, colSchema
            }.Build();

            var config = new RealmConfiguration(outPath)
            {
                IsDynamic = true,
                Schema = schema
            };

            using (var realm = Realm.GetInstance(config))
            {
                realm.Write(() =>
                {
                    var rs = realm.DynamicApi.CreateObject("Ruleset", "osu");
                    rs.DynamicApi.Set("OnlineID", 0);

                    var fAudio = realm.DynamicApi.CreateObject("File", "aa11223344556677889900aabbccddeeff0011223344556677889900aabbccdd");
                    var fBg = realm.DynamicApi.CreateObject("File", "bb11223344556677889900aabbccddeeff0011223344556677889900aabbccdd");
                    var fOsu = realm.DynamicApi.CreateObject("File", "cc11223344556677889900aabbccddeeff0011223344556677889900aabbccdd");

                    var meta = realm.DynamicApi.CreateObject("BeatmapMetadata");
                    meta.DynamicApi.Set("Title", "Yoru ni Kakeru");
                    meta.DynamicApi.Set("TitleUnicode", "\u591c\u306b\u99c6\u3051\u308b");
                    meta.DynamicApi.Set("Artist", "YOASOBI");
                    meta.DynamicApi.Set("ArtistUnicode", "YOASOBI");
                    meta.DynamicApi.Set("Source", "\u30bf\u30ca\u30c8\u30b9\u306e\u8a98\u60d1");
                    meta.DynamicApi.Set("Tags", "jpop anime racing into the night");
                    meta.DynamicApi.Set("PreviewTime", 45000);
                    meta.DynamicApi.Set("AudioFile", "audio.ogg");
                    meta.DynamicApi.Set("BackgroundFile", "bg.jpg");
                    var author = realm.DynamicApi.CreateEmbeddedObjectForProperty(meta, "Author");
                    author.DynamicApi.Set("OnlineID", 12345);
                    author.DynamicApi.Set("Username", "Monstrata");

                    var bm = realm.DynamicApi.CreateObject("Beatmap", Guid.NewGuid());
                    bm.DynamicApi.Set("OnlineID", 987654);
                    bm.DynamicApi.Set("DifficultyName", "Expert");
                    bm.DynamicApi.Set("MD5Hash", "deadbeef0123456789abcdef01234567");
                    bm.DynamicApi.Set("Hash", "cc11223344556677889900aabbccddeeff0011223344556677889900aabbccdd");
                    bm.DynamicApi.Set("Length", 180000.0);
                    bm.DynamicApi.Set("BPM", 130.0);
                    bm.DynamicApi.Set("StarRating", 5.82);
                    bm.DynamicApi.Set("Metadata", RealmValue.Object(meta));
                    bm.DynamicApi.Set("Ruleset", RealmValue.Object(rs));

                    var set = realm.DynamicApi.CreateObject("BeatmapSet", Guid.NewGuid());
                    set.DynamicApi.Set("OnlineID", 112233);
                    set.DynamicApi.Set("DateAdded", DateTimeOffset.UtcNow);
                    set.DynamicApi.Set("DeletePending", false);
                    set.DynamicApi.GetList<IRealmObjectBase>("Beatmaps").Add(bm);

                    var filesList = set.DynamicApi.GetList<IEmbeddedObject>("Files");
                    var u1 = realm.DynamicApi.AddEmbeddedObjectToList(filesList);
                    u1.DynamicApi.Set("Filename", "audio.ogg");
                    u1.DynamicApi.Set("File", RealmValue.Object(fAudio));

                    var u2 = realm.DynamicApi.AddEmbeddedObjectToList(filesList);
                    u2.DynamicApi.Set("Filename", "bg.jpg");
                    u2.DynamicApi.Set("File", RealmValue.Object(fBg));

                    var u3 = realm.DynamicApi.AddEmbeddedObjectToList(filesList);
                    u3.DynamicApi.Set("Filename", "YOASOBI - Yoru ni Kakeru (Monstrata) [Expert].osu");
                    u3.DynamicApi.Set("File", RealmValue.Object(fOsu));

                    var col = realm.DynamicApi.CreateObject("BeatmapCollection", Guid.NewGuid());
                    col.DynamicApi.Set("Name", "\u6700\u611b J-POP");
                    col.DynamicApi.GetList<string>("BeatmapMD5Hashes").Add("deadbeef0123456789abcdef01234567");
                });
            }

            Console.WriteLine("Created test client.realm at " + outPath);
            return 0;
        }
    }
}
