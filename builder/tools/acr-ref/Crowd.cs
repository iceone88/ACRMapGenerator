using System.Buffers.Binary;
using System.Numerics;
using System.Text.Json.Nodes;
using CUE4Parse.MappingsProvider;
using static AcrRef.Splines;

namespace AcrRef;

/// (fork extension, #344) The game's own living crowd on an IR's stage (`stage-build --crowd-legacy <root>`, the spec's
/// Crowd): the spectators of the IR, instances with a `crowd` (docs/stage-ir.md), are given to the game's crowd system,
/// which animates them, turns their heads to the car, has them cheer and react to a crash, and dresses them for the rain,
/// instead of being drawn as still meshes.
/// - The game places its spectators with BC_CrowdSystemSpawnerBakedActor_C: an actor per group, its BakedSpawnData the
///   people (place, who, what they hold and wear, which of the offsets of the animation). Its manager is in Hafren's
///   persistent level (BC_CrowdSystemManager_Wales_C, with the crowd's CrowdAudioManager), which every stage keeps.
/// - Each group's voices are a BC_CrowdManagedAmbientSound_C: a box around it and how many it is (FME_DynamicCrowd: louder
///   and more excited as the car comes, by its speed, at a crash; heard to 80 m, DA_CrowdAudioConfig).
/// - One of Hafren's cells holds just one of each (HostCell). A copy of it is saved as a level of its own below the stage's
///   level (relocated with it), its two actors copied for each group, and streamed in always loaded, as the marshals' is
///   (Marshals.cs): what is far away the crowd system leaves out by itself.
/// - Who they are goes by the season, as in the game: Hafren's manager has autumn clothes and changes them for winter's by
///   itself below 5 degrees. A stage in the summer or on snow gets the manager of Greece's or Sweden's stages in its place
///   (Season), which the marshals' clothes follow too.
internal static class Crowd
{
    const string HostCell = "0SEKWS6594N5CV2V6D2XLJYYI";
    const string HostFile = @"acr\Content\Levels\WalesS4HafrenSouth\_Generated_\" + HostCell;
    public const string LevelName = "Crowd";
    const string World = "WalesS4HafrenSouth";
    const string SpawnerClass = "BC_CrowdSystemSpawnerBakedActor_C", SoundClass = "BC_CrowdManagedAmbientSound_C";
    // the native classes under those blueprints, which have no properties of their own: these are in the mappings
    const string Spawner = "CrowdSystemSpawnerBakedActor", Sound = "CrowdManagedAmbientSound", Element = "CrowdSystemSpawnElementData";
    const string ManagerPath = "/Game/Data/Crowd/Blueprints/", HostManager = "BC_CrowdSystemManager_Wales";

    const double NearM = 4;           // people this near each other are one group
    const double LongM = 30;          // a longer group is parted (the game: 40 m, DA_CrowdAudioConfig)
    const int Most = 19;              // people in one group: the most Hafren has; a larger one is parted too
    const double VoiceM = 1.2;        // the voices' height over the feet, as Hafren's
    const double MinBoxM = 1;         // the least half side of a sound's box, as Hafren's
    const int MinVoices = 2;          // nobody talks alone (Hafren's smallest is 2)

    /// The seasons' people: the ids of the game's DA_CrowdMeshTypes_<season>, and the manager that knows them.
    sealed record Season(string Name, string Manager, string[] People);
    static readonly Season Autumn = new("autumn", HostManager,
        ["Spectator01_Autumn", "Nathan_Autumn", "Corey_Autumn", "Ryo_Autumn", "Christine_Autumn", "Simon_Autumn", "Paige_Autumn", "Janet_Autumn"]);
    static readonly Season Summer = new("summer", "BC_CrowdSystemManager_Greece",
        ["Amit_Summer", "Carla_Summer", "Isabelle_Summer", "James_Summer", "Nathan_Summer", "Rin_Summer"]);
    static readonly Season Winter = new("winter", "BC_CrowdSystemManager_Sweden",
        ["Carla_Winter", "Isabelle_Winter", "Corey_Winter", "Otto_Winter", "Philip_Winter", "Tori_Winter"]);
    static readonly Season[] Seasons = [Autumn, Summer, Winter];
    /// who can put a hood on in the rain (DA_CrowdSetupConfig, AdditionalMeshesCompatibility); it has the clothes' colour
    static readonly string[] Hooded = ["Spectator01_Autumn", "Corey_Autumn", "Ryo_Autumn", "Simon_Autumn"];

    /// What the IR's `holds` is in the game (DA_CrowdStandardAddMeshGroup): the mesh, whose animations the person gets. A
    /// flag's Color 0 is what the game's own flags have: which flag is the game's choice.
    static readonly Dictionary<string, (string mesh, (string, int)[] custom)> Held = new()
    {
        ["phone"] = ("Phone", []), ["camera"] = ("CameraA1", []), ["smoke"] = ("Smoke", []),
        ["flag"] = ("Flag", [("Color", 0)]), ["flag_long_pole"] = ("FlagLongPole", [("Color", 0)]),
    };

    // ---------------- the IR's people ----------------

    /// The IR's instances with a `crowd`, taken out of its objects into its Spectators: with the living crowd they are not
    /// drawn as meshes.
    public static void Take(StageBuild.Ir ir)
    {
        ir.Spectators = [];
        if (ir.Json["objects"]?["instances"] is not JsonArray all) return;
        var people = ir.Spectators = all.OfType<JsonObject>().Where(i => i["crowd"] is JsonObject).ToList();
        if (people.Count == 0) return;
        var taken = people.ToHashSet<JsonNode?>();
        var rest = all.Where(i => !taken.Contains(i)).ToList();
        all.Clear();
        foreach (var i in rest) all.Add(i);
    }

    /// One of them, in the game's terms: place (UE cm), the way they face (degrees; a mesh's front is its Y), who.
    sealed record Person(string Id, V3 At, double Yaw, int Who, int Clothes, int Skin, string? Holds);

    static List<Person> Read(List<JsonObject> people, StageBuild.Placement pl, out int onPad)
    {
        var res = new List<Person>();
        onPad = 0;
        V3 Ue(Vector3 v) => pl.ToUe([v.X, v.Y, v.Z]);
        foreach (var i in people)
        {
            var m = ObjectColliders.Trs(i["transform"]);
            if (!ServiceParkObjects.Settle(ServiceParkObjects.Pad, ref m, Ue)) { onPad++; continue; }
            var u = GameMeshInstances.UeMatrix(m, Ue);
            var c = i["crowd"]!;
            string id = i["id"]!.GetValue<string>();
            int N(string key, int below)
            {
                int v = c[key]?.GetValue<int>() ?? 0;
                return v >= 0 && v < below ? v : throw new InvalidDataException($"instance {id}: crowd.{key} {v} is not from 0 to {below - 1}");
            }
            string? holds = c["holds"]?.GetValue<string>();
            if (holds is not null && !Held.ContainsKey(holds)) throw new InvalidDataException($"instance {id}: crowd.holds {holds} is none of {string.Join(", ", Held.Keys)}");
            res.Add(new(id, new(u[12], u[13], u[14]), Math.Atan2(u[1], u[0]) * 180 / Math.PI, N("who", int.MaxValue), N("clothes", 12), N("skin", 4), holds));
        }
        return res;
    }

    /// The people in groups: those within NearM of another of it; one longer than LongM, or of more than Most, in
    /// parts, along its length.
    static List<List<Person>> Groups(List<Person> people)
    {
        var groups = new List<List<Person>>();
        var left = new List<Person>(people);
        while (left.Count > 0)
        {
            var g = new List<Person> { left[0] };
            left.RemoveAt(0);
            for (int k = 0; k < g.Count; k++)
            {
                var near = left.Where(p => (p.At - g[k].At).Length <= NearM * 100).ToList();
                g.AddRange(near);
                foreach (var p in near) left.Remove(p);
            }
            // along its two people furthest apart, near enough: from the one furthest from the first
            var a = g.MaxBy(p => (p.At - g[0].At).Length)!.At;
            var b = g.MaxBy(p => (p.At - a).Length)!.At;
            double length = (b - a).Length;
            int parts = Math.Max(1, (int)Math.Ceiling(length / (LongM * 100)));
            var ab = b - a;
            foreach (var part in g.OrderBy(p => Dot(p.At - a, ab)).GroupBy(p => parts == 1 ? 0 : Math.Min(parts - 1, (int)(Dot(p.At - a, ab) / (length * length) * parts))))
                groups.AddRange(part.Chunk((int)Math.Ceiling(part.Count() / Math.Ceiling(part.Count() / (double)Most))).Select(c => c.ToList()));
        }
        return groups;
    }
    static double Dot(V3 a, V3 b) => a.X * b.X + a.Y * b.Y + a.Z * b.Z;

    // ---------------- the bytes ----------------

    /// A person as the game bakes one (CrowdSystemSpawnElementData). Slope: degrees, null when not known (it only
    /// matters to the game for those sitting on the ground).
    sealed record Baked(double[] Transform, string Who, List<(string mesh, List<(string key, int value)> custom)> Meshes, int Bucket,
                        List<(string key, int value)> Custom, List<(string key, string value)> Attributes, float? Slope);

    static byte[] I32(int v) => BitConverter.GetBytes(v);
    static byte[] F32(double v) => BitConverter.GetBytes((float)v);
    static byte[] F64(params double[] v) => [.. v.SelectMany(BitConverter.GetBytes)];

    /// A name in export data: its index in the package's names and its number ("x_7" is x and 8).
    static byte[] Name(LegacyPackage pkg, string s)
    {
        int u = s.LastIndexOf('_'), number = 0;
        if (u > 0 && u < s.Length - 1 && s[u + 1] is not '0' && int.TryParse(s.AsSpan(u + 1), System.Globalization.NumberStyles.None, null, out int n) && n < int.MaxValue)
            (s, number) = (s[..u], n + 1);
        return [.. I32(pkg.AddExportName(s)), .. I32(number)];
    }

    static byte[] Array_(IEnumerable<byte[]> items) => items.ToList() is var l ? [.. I32(l.Count), .. l.SelectMany(b => b)] : [];
    static byte[] Map(IEnumerable<byte[]> pairs) => [.. I32(0), .. Array_(pairs)];   // no keys removed from the default's

    /// The person's bytes, as the game writes them: an empty list by its count, a bucket 0 or a slope not set as a zero slot.
    static byte[] Write(LegacyPackage pkg, TypeMappings mappings, Baked p)
    {
        byte[] Customs(List<(string key, int value)> l) => Map(l.Select(c => (byte[])[.. Name(pkg, c.key), .. I32(c.value)]));
        var meshes = p.Meshes.Select(m => UnvEdit.Struct(mappings, "CrowdSystemMeshSpawnData", ("RepresentationId", Name(pkg, m.mesh)), ("CustomizationsIds", Customs(m.custom)))).ToList();
        var t = p.Transform;
        return UnvEdit.Struct(mappings, Element,
            ("Transform", UnvEdit.Struct(mappings, "Transform", ("Rotation", F64(t[..4])), ("Translation", F64(t[4..7])), ("Scale3D", F64(t[7..])))),
            ("RepresentationId", Name(pkg, p.Who)),
            ("AdditionalMeshes", Array_(meshes)),
            ("AnimationBucketID", p.Bucket == 0 ? null : I32(p.Bucket)),
            ("CustomizationsIds", Customs(p.Custom)),
            ("Attributes", UnvEdit.Struct(mappings, "CrowdSystemAttributes",
                ("AttributesMap", Map(p.Attributes.Select(a => (byte[])[.. Name(pkg, a.key), .. Name(pkg, a.value)]))))),
            ("SlopeDegrees", p.Slope is { } s ? [.. I32(1), .. F32(s)] : null));
    }

    /// The people of a spawner's BakedSpawnData, and its tag (which of the manager's setups they are of).
    static (string setup, List<Baked> people) Parse(LegacyPackage pkg, TypeMappings mappings, byte[] baked)
    {
        string NameOf(byte[] d, int at) => pkg.NameAt(BitConverter.ToInt32(d, at), BitConverter.ToInt32(d, at + 4));
        List<(string, int)> Customs(byte[]? d) => d is null ? [] : [.. Enumerable.Range(0, BitConverter.ToInt32(d, 4)).Select(k => (NameOf(d, 8 + 12 * k), BitConverter.ToInt32(d, 16 + 12 * k)))];
        double[] D(byte[] d) => [.. Enumerable.Range(0, d.Length / 8).Select(k => BitConverter.ToDouble(d, 8 * k))];
        var data = UnvEdit.Fields(baked, mappings, "CrowdSystemSpawnData");
        var people = UnvEdit.Items(data["Elements"], mappings, Element).Select(e =>
        {
            var f = UnvEdit.Fields(e, mappings, Element);
            var t = UnvEdit.Fields(f["Transform"]!, mappings, "Transform");
            var meshes = UnvEdit.Items(f["AdditionalMeshes"], mappings, "CrowdSystemMeshSpawnData").Select(m => UnvEdit.Fields(m, mappings, "CrowdSystemMeshSpawnData"))
                .Select(m => (NameOf(m["RepresentationId"]!, 0), Customs(m["CustomizationsIds"]))).ToList();
            var a = UnvEdit.Fields(f["Attributes"]!, mappings, "CrowdSystemAttributes")["AttributesMap"];
            return new Baked([.. D(t["Rotation"]!), .. D(t["Translation"]!), .. D(t["Scale3D"]!)], NameOf(f["RepresentationId"]!, 0), meshes,
                f["AnimationBucketID"] is { } b ? BitConverter.ToInt32(b) : 0, Customs(f["CustomizationsIds"]),
                a is null ? [] : [.. Enumerable.Range(0, BitConverter.ToInt32(a, 4)).Select(k => (NameOf(a, 8 + 16 * k), NameOf(a, 16 + 16 * k)))],
                f["SlopeDegrees"] is { } s ? BitConverter.ToSingle(s, 4) : null);
        }).ToList();
        return (NameOf(data["SetupTag"]!, 0), people);
    }

    /// A number in [0, 1) that is always the same for a person and a question.
    static double Chance(string id, string what)
    {
        uint h = 2166136261;
        foreach (char ch in id + "/" + what) h = (h ^ ch) * 16777619;
        h ^= h >> 15; h *= 0x85EBCA6B; h ^= h >> 13; h *= 0xC2B2AE35; h ^= h >> 16;
        return h / 4294967296.0;
    }

    /// The group's people about its middle, turned with it, as its spawner has them. The shares are Hafren's: what one
    /// puts on when it rains (the game brings it out by itself), whether they turn with the car, whether they look up the
    /// road for the next one.
    static List<Baked> Bake(List<Person> group, V3 middle, double yaw, Season season)
    {
        var (sin, cos) = Math.SinCos(-yaw * Math.PI / 180);
        var alike = new Dictionary<(string, string?), int>();
        var res = new List<Baked>();
        foreach (var p in group)
        {
            string who = season.People[p.Who % season.People.Length];
            var d = p.At - middle;
            double half = (p.Yaw - yaw) * Math.PI / 360;
            var meshes = new List<(string, List<(string, int)>)>();
            if (p.Holds is { } h) meshes.Add((Held[h].mesh, [.. Held[h].custom]));
            if (Hooded.Contains(who) && (p.Holds is not null || Chance(p.Id, "hood") < 0.8)) meshes.Add(("Hood", [("Clothes", p.Clothes)]));
            else if (p.Holds is null && Chance(p.Id, "umbrella") < 0.8) meshes.Add(("Umbrella", [("Color", (int)(Chance(p.Id, "colour") * 4))]));
            var attributes = new List<(string, string)> { ("PropType", "None") };
            if (Chance(p.Id, "follow") < 0.5) attributes.Add(("FollowCar", "None"));
            attributes.Add(("LookAtTrack", "None"));
            if (Chance(p.Id, "stage") < 0.6) attributes.Add(("LookAtStage", "None"));
            // two alike in a group are not in step: another offset of the same animations
            int bucket = alike.GetValueOrDefault((who, p.Holds));
            alike[(who, p.Holds)] = bucket + 1;
            res.Add(new([0, 0, Math.Sin(half), Math.Cos(half), d.X * cos - d.Y * sin, d.X * sin + d.Y * cos, d.Z, 1, 1, 1], who, meshes, bucket,
                        [("Skin", p.Skin), ("Clothes", p.Clothes)], attributes, null));
        }
        return res;
    }

    // ---------------- the level ----------------

    static int Only(LegacyPackage pkg, string cls) => Enumerable.Range(0, pkg.ExportCount).Single(e => pkg.ExportClass(e) == cls);
    static int Part(LegacyPackage pkg, int actor, string name) => Enumerable.Range(0, pkg.ExportCount).Single(e => pkg.ExportOuter(e) == actor + 1 && pkg.ExportName(e) == name);

    /// An actor's data with a guid of its own (the 32 bytes at its end: the actor's guid, then an empty one).
    static byte[] WithGuid(byte[] d, string of)
    {
        if (d.Length < 32 || !Unv.AllZero(d.AsSpan(d.Length - 16))) throw new InvalidDataException("the actor's data does not end in its guid");
        var r = (byte[])d.Clone();
        System.Security.Cryptography.MD5.HashData(System.Text.Encoding.UTF8.GetBytes(of)).CopyTo(r.AsSpan(r.Length - 32));
        return r;
    }

    /// Writes the crowd's level under outRoot and streams it in from its persistent level, which gets the season's manager.
    /// fullLegacy: a legacy root with all of Hafren's cells; people: the IR's (Take); season: a name of Seasons.
    public static JsonObject Build(Options o, string fullLegacy, string outRoot, List<JsonObject> people, StageBuild.Placement pl, string season)
    {
        var clock = System.Diagnostics.Stopwatch.StartNew();
        var s = Seasons.SingleOrDefault(x => x.Name == season) ?? throw new ArgumentException($"--crowd-season {season}: one of {string.Join(", ", Seasons.Select(x => x.Name))}");
        var report = new JsonObject { ["season"] = s.Name, ["listed"] = people.Count };
        var read = Read(people, pl, out int onPad);
        report["on_service_park"] = onPad;
        if (ServiceParkObjects.Pad is { } pad) report["service_park_pad"] = ServiceParkObjects.ToJson(pad);
        var listed = new JsonArray();
        report["groups"] = listed;
        if (read.Count == 0)
        {
            Console.WriteLine($"crowd: no spectators ({people.Count} in the Stage IR with a crowd)");
            return report;
        }

        var mappings = ReplayCameras.Mappings(o.Usmap);
        var pkg = new LegacyPackage(HostPaths.Resolve(fullLegacy, HostFile));
        Marshals.AsLevel(pkg, LevelName, HostCell, mappings);
        int spawner = Only(pkg, SpawnerClass), sound = Only(pkg, SoundClass);
        var groups = Groups(read);
        var heard = groups.Where(g => g.Count >= MinVoices).ToList();
        // Copy both actor families before editing the level actor list. The original host array is
        // identified once, then both groups are appended in one resize.
        List<int> spawners = [spawner, .. RaceSectors.CopyActorWithoutLevelList(pkg, mappings, Spawner, spawner, groups.Count - 1, n => $"AcrMgCrowd_{n}")];
        List<int> sounds = [sound, .. RaceSectors.CopyActorWithoutLevelList(pkg, mappings, Sound, sound, heard.Count - 1, n => $"AcrMgCrowdSound_{n}")];
        if (heard.Count == 0) Marshals.RemoveActors(pkg, sounds);
        else RaceSectors.AppendActors(pkg, Marshals.Level(pkg), [spawner, sound], [.. spawners.Skip(1), .. sounds.Skip(1)]);

        foreach (var (group, k) in groups.Select((g, k) => (g, k)))
        {
            // the middle of the people, turned so that they face its Y, as the game's do: X runs along the group
            V3 sum = new(0, 0, 0), front = new(0, 0, 0);
            foreach (var p in group)
            {
                sum += p.At;
                double r = (p.Yaw + 90) * Math.PI / 180;
                front += new V3(Math.Cos(r), Math.Sin(r), 0);
            }
            var middle = sum * (1.0 / group.Count);
            double yaw = StageBuild.NormDeg(front.Length < 1e-6 ? group[0].Yaw : Math.Atan2(front.Y, front.X) * 180 / Math.PI - 90);
            var baked = Bake(group, middle, yaw, s);
            int actor = spawners[k], root = Part(pkg, actor, "Root"), runtime = Part(pkg, actor, "Crowd Runtime");
            var d = pkg.GetExportData(actor);
            d = UnvEdit.With(d, mappings, Spawner, Spawner, "BakedSpawnData", UnvEdit.With(
                UnvEdit.Value(d, mappings, Spawner, Spawner, "BakedSpawnData")!, mappings, "CrowdSystemSpawnData", "CrowdSystemSpawnData", "Elements",
                Array_(baked.Select(b => Write(pkg, mappings, b)))));
            d = UnvEdit.With(d, mappings, Spawner, "Actor", "Tags", Array_([Name(pkg, $"CrowdSystemSpawnerPCG_ACRMG{k + 1}")]));
            pkg.SetExportData(actor, WithGuid(d, $"crowd {k}"));
            pkg.SetExportData(root, UnvEdit.WithTriple(pkg.GetExportData(root), mappings, "SceneComponent", "RelativeLocation", middle.ToArray()));
            pkg.SetExportData(root, UnvEdit.WithTriple(pkg.GetExportData(root), mappings, "SceneComponent", "RelativeRotation", [0, yaw, 0]));
            double radius = Math.Max(100, group.Max(p => (p.At - middle).Length));
            pkg.SetExportData(runtime, UnvEdit.With(pkg.GetExportData(runtime), mappings, "CrowdSystemRuntime", "CrowdSystemRuntime", "BoundsRadius", F32(radius)));

            var about = new JsonObject
            {
                ["people"] = group.Count, ["location"] = new JsonArray(middle.X, middle.Y, middle.Z), ["yaw"] = yaw,
            };
            if (heard.IndexOf(group) is var h and >= 0)
            {
                Voices(pkg, mappings, sounds[h], group.Count, middle, yaw, baked, $"crowd sound {k}");
                about["sound"] = pkg.ExportName(sounds[h]);
            }
            about["actor"] = pkg.ExportName(actor);
            listed.Add(about);
        }
        pkg.SaveTo(Path.Combine(outRoot, LevelFile + ".umap"));

        var persistentPath = HostPaths.Resolve(outRoot, Scenery.Persistent);
        var persistent = new LegacyPackage(persistentPath);
        ServicePark.AddStreamingLevel(persistent, $"/Game/Levels/{World}/{LevelName}", World, LevelName + "Streaming", 0, 0, 0, 0);
        SetManager(persistent, s.Manager);
        persistent.SaveTo(persistentPath);
        Console.WriteLine($"crowd: {read.Count} living spectators in {groups.Count} groups, {heard.Count} with their voices, dressed for the {s.Name}"
            + (onPad > 0 ? $"; {onPad} on the service park left out" : "") + $" ({clock.Elapsed.TotalSeconds:0.0} s)");
        return report;
    }
    const string LevelFile = $@"acr\Content\Levels\{World}\{LevelName}";

    /// The group's sound: its box (standing up, turned with the group) and the same about the axes, how many they are, and
    /// where it comes from.
    static void Voices(LegacyPackage pkg, TypeMappings mappings, int actor, int people, V3 middle, double yaw, List<Baked> baked, string guid)
    {
        double[] Of(int k) => [.. baked.Select(b => b.Transform[4 + k])];
        double[] lo = [.. Enumerable.Range(0, 3).Select(k => Of(k).Min())], hi = [.. Enumerable.Range(0, 3).Select(k => Of(k).Max())];
        double[] half = [Math.Max(MinBoxM * 100, (hi[0] - lo[0]) / 2), Math.Max(MinBoxM * 100, (hi[1] - lo[1]) / 2), Math.Max(1, (hi[2] - lo[2]) / 2)];
        var (sin, cos) = Math.SinCos(yaw * Math.PI / 180);
        double cx = (hi[0] + lo[0]) / 2, cy = (hi[1] + lo[1]) / 2;
        V3 c = new(middle.X + cx * cos - cy * sin, middle.Y + cx * sin + cy * cos, middle.Z + (hi[2] + lo[2]) / 2);
        double ex = Math.Abs(half[0] * cos) + Math.Abs(half[1] * sin), ey = Math.Abs(half[0] * sin) + Math.Abs(half[1] * cos);
        var d = pkg.GetExportData(actor);
        d = UnvEdit.With(d, mappings, Sound, Sound, "Box", [.. F64(c.X - ex, c.Y - ey, c.Z - half[2], c.X + ex, c.Y + ey, c.Z + half[2]), 1]);
        d = UnvEdit.With(d, mappings, Sound, Sound, "OrientedBox", UnvEdit.Struct(mappings, "CrowdAudioOrientedBox",
            ("Center", F64(c.ToArray())), ("Rotation", F64(0, 0, Math.Sin(yaw * Math.PI / 360), Math.Cos(yaw * Math.PI / 360))), ("Extent", F64(half))));
        d = UnvEdit.With(d, mappings, Sound, Sound, "GroupSize", I32(people));
        pkg.SetExportData(actor, WithGuid(d, guid));
        int comp = Part(pkg, actor, "AudioComponent");
        pkg.SetExportData(comp, UnvEdit.WithTriple(pkg.GetExportData(comp), mappings, "ManagedAudioComponent", "RelativeLocation", [c.X, c.Y, c.Z + VoiceM * 100]));
    }

    /// The persistent level's crowd manager made another region's: the blueprints differ in their defaults alone (which
    /// season's people they know), so the names of its class, its default object and their package do it.
    static void SetManager(LegacyPackage persistent, string manager)
    {
        if (manager == HostManager) return;
        foreach (var (from, to) in new[] { (ManagerPath + HostManager, ManagerPath + manager), (HostManager + "_C", manager + "_C"), ($"Default__{HostManager}_C", $"Default__{manager}_C") })
            persistent.RenameName(persistent.FindName(from) is >= 0 and var i ? i : throw new InvalidDataException($"the persistent level has no name {from}"), to);
    }

    // ---------------- checks ----------------

    static string About(int who, int clothes, int skin, string? holds) => $"{who} {clothes} {skin} {holds}";

    /// Where the IR has its spectators (UE cm) and the way they face (the yaw of a mesh whose front is its Y), but those on the
    /// service park: from an instance's position, and the point 1 m ahead of it along its z.
    static List<(V3 at, double yaw, JsonNode crowd)> Wanted(List<JsonObject> spectators, StageBuild.Placement pl, ServicePark.Pad? pad)
    {
        var res = new List<(V3, double, JsonNode)>();
        foreach (var i in spectators)
        {
            var t = i["transform"]!;
            double[]? V(string key) => (t[key] as JsonArray)?.Select(v => v!.GetValue<double>()).ToArray();
            double[] p = V("position") ?? [0, 0, 0], q = V("rotation") ?? [0, 0, 0, 1];   // x, y, z, w
            double[] z = [2 * (q[0] * q[2] + q[3] * q[1]), 1 - 2 * (q[0] * q[0] + q[1] * q[1])];   // its z along x and z
            if (V("matrix") is { } c) (p, z) = (c[12..15], [c[8], c[10]]);
            var m = Matrix4x4.CreateTranslation((float)p[0], (float)p[1], (float)p[2]);
            if (!ServiceParkObjects.Settle(pad, ref m, v => pl.ToUe([v.X, v.Y, v.Z]))) continue;
            var at = pl.ToUe([p[0], m.M42, p[2]]);
            var ahead = pl.ToUe([p[0] + z[0], m.M42, p[2] + z[1]]) - at;
            res.Add((at, Math.Atan2(ahead.Y, ahead.X) * 180 / Math.PI - 90, i["crowd"]!));
        }
        return res;
    }

    /// stage-check: the level as written has each of the IR's spectators (Take) once, where the IR places them and facing
    /// the same way, in their clothes and with what they hold, all of the season the persistent level's manager knows; a
    /// sound for each group that has one; no other actor; and it is streamed in once. Where they stand is worked out here
    /// from the IR's own numbers, not with what Build used.
    public static int Check(string root, List<JsonObject> spectators, StageBuild.Placement pl, JsonNode report, string usmap, TextWriter w)
    {
        int fail = 0;
        void C(bool ok, string msg) { w.WriteLine($"{(ok ? "PASS" : "FAIL")} {msg}"); if (!ok) fail++; }
        var groups = report["groups"]!.AsArray();
        var wanted = Wanted(spectators, pl, ServiceParkObjects.FromJson(report["service_park_pad"]));
        if (groups.Count == 0 && wanted.Count == 0) return 0;
        if (groups.Count == 0) { C(false, $"crowd: none of {wanted.Count} living spectators in the level"); return fail; }
        var mappings = ReplayCameras.Mappings(usmap);
        var season = Seasons.Single(x => x.Name == report["season"]!.GetValue<string>());
        var pkg = new LegacyPackage(HostPaths.Resolve(root, LevelFile));
        var byName = Scenery.LevelActors(pkg).ToDictionary(a => pkg.ExportName(a.actor), a => a.actor);
        int strangers = 0, voices = 0;
        var there = new List<(V3 at, double yaw, string about)>();
        var known = new HashSet<int>();
        foreach (var g in groups)
        {
            int actor = byName[g!["actor"]!.GetValue<string>()];
            known.Add(actor);
            var place = pkg.GetExportData(Part(pkg, actor, "Root"));
            var at = V3.From(UnvEdit.Triple(place, mappings, "SceneComponent", "RelativeLocation"));
            double yaw = UnvEdit.Triple(place, mappings, "SceneComponent", "RelativeRotation")[1];
            var (sin, cos) = Math.SinCos(yaw * Math.PI / 180);
            var (setup, read) = Parse(pkg, mappings, UnvEdit.Value(pkg.GetExportData(actor), mappings, Spawner, Spawner, "BakedSpawnData")!);
            strangers += setup == "CrowdSetup" ? read.Count(p => !season.People.Contains(p.Who)) : read.Count;
            foreach (var p in read)
            {
                var t = p.Transform;
                int Custom(string key) => p.Custom.Where(c => c.key == key).Select(c => c.value).DefaultIfEmpty(-1).Single();
                string? holds = Held.Where(h => p.Meshes.Any(m => m.mesh == h.Value.mesh)).Select(h => h.Key).SingleOrDefault();
                there.Add((at + new V3(t[4] * cos - t[5] * sin, t[4] * sin + t[5] * cos, t[6]), yaw + 2 * Math.Atan2(t[2], t[3]) * 180 / Math.PI,
                           About(Array.IndexOf(season.People, p.Who), Custom("Clothes"), Custom("Skin"), holds)));
            }
            if (g["sound"]?.GetValue<string>() is not { } sound) continue;
            int sa = byName[sound];
            known.Add(sa);
            var size = UnvEdit.Value(pkg.GetExportData(sa), mappings, Sound, Sound, "GroupSize");
            var from = V3.From(UnvEdit.Triple(pkg.GetExportData(Part(pkg, sa, "AudioComponent")), mappings, "ManagedAudioComponent", "RelativeLocation"));
            if (size is not null && BitConverter.ToInt32(size) == read.Count && (from - at).Length < LongM * 100) voices++;
        }
        // each of the IR's with the nearest one like them, who is then nobody else's
        int placed = 0, people = there.Count;
        double worst = 0;
        foreach (var (at, yaw, c) in wanted)
        {
            string about = About(c["who"]!.GetValue<int>() % season.People.Length, c["clothes"]?.GetValue<int>() ?? 0, c["skin"]?.GetValue<int>() ?? 0, c["holds"]?.GetValue<string>());
            var near = there.Select((p, i) => (p, i, off: (p.at - at).Length)).Where(x => x.off < 1 && Math.Abs(StageBuild.NormDeg(x.p.yaw - yaw)) < 0.1 && x.p.about == about).ToList();
            if (near.Count == 0) continue;
            var (_, k, off) = near.MinBy(x => x.off);
            there.RemoveAt(k);
            worst = Math.Max(worst, off);
            placed++;
        }
        C(placed == wanted.Count && people == placed && strangers == 0, $"crowd: {placed} of the Stage IR's {wanted.Count} spectators where it places them, as it dresses them (worst {worst:0.00} cm), {people} in the level, all of the {season.Name}'s people");
        int withSound = groups.Count(g => g!["sound"] is not null);
        C(voices == withSound, $"crowd: {voices} of {withSound} groups' voices where they stand");
        int level = Marshals.Level(pkg);
        var others = RaceSectors.Actors(pkg, level, [.. known]).Where(a => !known.Contains(a)).Select(pkg.ExportClass).Where(c => c != "WorldSettings").ToList();
        C(others.Count == 0, $"crowd: nothing else in its level{(others.Count > 0 ? ": " + string.Join(", ", others) : "")}");
        var persistent = new LegacyPackage(HostPaths.Resolve(root, Scenery.Persistent));
        int streams = Enumerable.Range(0, persistent.ExportCount).Count(e => persistent.ExportName(e) == LevelName + "Streaming" && persistent.ExportClass(e) == "LevelStreamingAlwaysLoaded");
        int managers = Enumerable.Range(0, persistent.ExportCount).Count(e => persistent.ExportClass(e) == season.Manager + "_C");
        C(streams == 1 && managers == 1, $"crowd: streamed in by the persistent level, whose manager is {season.Manager}");
        return fail;
    }

    /// stage-selftest: a line of 26 people 3 m apart (75 m) is three groups with everyone in one, those 10 m away another; 40
    /// people standing close are three.
    public static string? SelfTestGroups()
    {
        Person P(double x, double y) => new($"{x} {y}", new(x * 100, y * 100, 0), 0, 0, 0, 0, null);
        var line = Enumerable.Range(0, 26).Select(k => P(k * 3, 0)).ToList();
        var groups = Groups([.. line.OrderBy(p => Chance(p.Id, "order")), P(30, 10), P(31, 10)]);
        var sizes = groups.Select(g => g.Count).Order().ToList();
        if (sizes.Sum() != 28 || groups.Count != 4 || sizes[0] != 2 || sizes[1] < 8) return $"groups of {string.Join(", ", sizes)}";
        double longest = groups.Max(g => g.Max(a => g.Max(b => (a.At - b.At).Length))) / 100;
        if (longest > LongM) return $"a group {longest:0} m long";
        var crowd = Groups([.. Enumerable.Range(0, 40).Select(k => P(k % 8, k / 8))]);   // 40 in 7 x 4 m
        return crowd.Count == 3 && crowd.Sum(g => g.Count) == 40 && crowd.All(g => g.Count <= Most) ? null : $"40 people in groups of {string.Join(", ", crowd.Select(g => g.Count))}";
    }

    /// stage-selftest --crowd-cell <a legacy cell of the game with spawners>: its people read and written again are its bytes.
    public static string? SelfTest(string path, string usmap, out int people)
    {
        var mappings = ReplayCameras.Mappings(usmap);
        var pkg = new LegacyPackage(path);
        people = 0;
        foreach (int e in Enumerable.Range(0, pkg.ExportCount).Where(e => pkg.ExportClass(e) == SpawnerClass))
        {
            var d = pkg.GetExportData(e);
            var baked = UnvEdit.Value(d, mappings, Spawner, Spawner, "BakedSpawnData")!;
            var own = UnvEdit.Items(UnvEdit.Fields(baked, mappings, "CrowdSystemSpawnData")["Elements"], mappings, Element);
            var read = Parse(pkg, mappings, baked).people;
            for (int k = 0; k < read.Count; k++, people++)
                if (Write(pkg, mappings, read[k]) is var again && !again.AsSpan().SequenceEqual(own[k]))
                    return $"{pkg.ExportName(e)}, person {k}: {Convert.ToHexString(again)}, the game's {Convert.ToHexString(own[k])}";
            if (!UnvEdit.With(d, mappings, Spawner, Spawner, "BakedSpawnData", baked).AsSpan().SequenceEqual(d)) return $"{pkg.ExportName(e)}: its own data written back changes it";
        }
        return people > 0 ? null : "no spawner in it";
    }
}
