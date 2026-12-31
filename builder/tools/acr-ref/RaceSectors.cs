using System.Buffers.Binary;
using CUE4Parse.MappingsProvider;

namespace AcrRef;

/// (fork extension) More race sectors than the host level has (#209). A level of N sectors holds N+1 `RaceSector`
/// actors (start, splits, finish), each with its `Index` 0..N (0, the start's, is the default and not written); the
/// game's own levels hold 3 to 7 (Bollène). The host (Hafren South) holds 4. For a stage of more splits, the host's last
/// split actor is copied with its components (Trigger, the root BoxComponent; SplineLocations), each copy taking the
/// next index and a place in the level's actor list; the finish actor takes the last index. StageBuild then moves
/// them all as it moves the host's own.
internal static class RaceSectors
{
    /// Copies of the split actor `split` (an actor export) so the level has `want` RaceSector actors; `finish` (the
    /// finish actor) takes index want-1. Returns the copies' actor exports, in index order (3, 4, ...).
    public static List<int> Grow(LegacyPackage cell, TypeMappings mappings, int split, int finish, int have, int want)
    {
        var made = new List<int>();
        if (want <= have) return made;
        int level = cell.ExportOuter(split) - 1;
        if (cell.ExportClass(level) != "Level") throw new InvalidDataException($"{cell.ExportName(split)}: its outer is not the level");
        if (ReadIndex(cell.GetExportData(split), mappings) != have - 2 || ReadIndex(cell.GetExportData(finish), mappings) != have - 1)
            throw new InvalidDataException($"the host's last split and finish are not RaceSector {have - 2} and {have - 1}");
        made = CopyActor(cell, mappings, "RaceSector", split, want - have, n => $"RaceSector_AcrMg_{have - 2 + n}", finish);
        for (int n = 0; n < made.Count; n++) cell.SetExportData(made[n], WithIndex(cell.GetExportData(made[n]), mappings, have - 1 + n));
        cell.SetExportData(finish, WithIndex(cell.GetExportData(finish), mappings, want - 1));
        return made;
    }

    /// Copies of an actor of the level with its components, `count` of them, called name(1), name(2), ...; their actor
    /// exports, in that order. Their data is the actor's, its references to its components swapped for the copies'. cls: the
    /// actor's class in the mappings (for a blueprint without properties of its own, the native one below it); beside:
    /// other actors the level's list has, to know it by.
    internal static List<int> CopyActor(LegacyPackage cell, TypeMappings mappings, string cls, int actor, int count, Func<int, string> name, params int[] beside)
    {
        var made = CopyActorWithoutLevelList(cell, mappings, cls, actor, count, name);
        if (made.Count > 0) AppendActors(cell, cell.ExportOuter(actor) - 1, [actor, .. beside], made);
        return made;
    }

    /// Copies an actor and its components, but defers the level's actor-list rewrite. This lets callers
    /// copy more than one actor family and resize the list exactly once.
    internal static List<int> CopyActorWithoutLevelList(LegacyPackage cell, TypeMappings mappings, string cls, int actor, int count, Func<int, string> name)
    {
        var made = new List<int>();
        if (count <= 0) return made;
        int level = cell.ExportOuter(actor) - 1;
        if (cell.ExportClass(level) != "Level") throw new InvalidDataException($"{cell.ExportName(actor)}: its outer is not the level");
        var children = Enumerable.Range(0, cell.ExportCount).ToLookup(cell.ExportOuter);
        var comps = children[actor + 1].ToList();
        if (comps.Any(c => children[c + 1].Any())) throw new InvalidDataException($"{cell.ExportName(actor)}: a component has components of its own");
        var refs = UnvEdit.ObjectRefs(cell.GetExportData(actor), mappings, cls).Where(r => comps.Contains(r.index - 1)).ToList();
        if (comps.Except(refs.Select(r => r.index - 1)).ToList() is { Count: > 0 } lost)
            throw new InvalidDataException($"{cell.ExportName(actor)}: no reference to {cell.ExportName(lost[0])} in its data");

        int Copy(int e, int outer, string called)
        {
            var entry = cell.ExportEntry(e);
            int I(int at) => BinaryPrimitives.ReadInt32LittleEndian(entry.AsSpan(at));
            return cell.AddExport(I(0), I(8), outer, called, 0, BinaryPrimitives.ReadUInt32LittleEndian(entry.AsSpan(24)), I(52) != 0, (byte[])cell.GetExportData(e).Clone());
        }
        for (int n = 1; n <= count; n++)
        {
            int copy = Copy(actor, level + 1, name(n));
            var map = new Dictionary<int, int> { [actor + 1] = copy };
            foreach (int c in comps) map[c + 1] = Copy(c, copy, cell.ExportName(c));
            foreach (int e in comps.Append(actor)) CopyDeps(cell, e, map[e + 1] - 1, map);
            var data = cell.GetExportData(copy - 1);
            foreach (var (at, index) in refs) BinaryPrimitives.WriteInt32LittleEndian(data.AsSpan(at), map[index]);
            made.Add(copy - 1);
        }
        cell.AddExportDeps(level, "CBS", made.Select(e => e + 1));
        return made;
    }

    /// Appends all newly copied actors to the level list in one operation.
    internal static void AppendActors(LegacyPackage cell, int level, int[] must, List<int> add)
    {
        if (add.Count == 0) return;
        cell.SetExportData(level, WithActors(cell, level, must, add));
    }

    /// The export's preload dependencies for its copy, with the copied exports' indices swapped in.
    static void CopyDeps(LegacyPackage cell, int from, int to, Dictionary<int, int> map)
    {
        var deps = cell.ExportDeps(from);
        int[] Of(string k) => deps.Where(d => d.kind == k).Select(d => map.GetValueOrDefault(d.index, d.index)).ToArray();
        cell.SetExportDeps(to, Of("SBS"), Of("CBS"), Of("SBC"), Of("CBC"));
    }

    /// RaceSector.Index set to `index` (an int written in the actor's data: the copied split's and the finish's are).
    static byte[] WithIndex(byte[] d, TypeMappings mappings, int index)
    {
        var r = (byte[])d.Clone();
        BinaryPrimitives.WriteInt32LittleEndian(r.AsSpan(IndexAt(d, mappings) ?? throw new InvalidDataException("RaceSector.Index is not written in the actor copied")), index);
        return r;
    }

    /// stage-selftest: the host's sectors grown to eight and read back: every index once, each actor in the level's list
    /// and with components of its own, those of nobody else; null: right.
    public static string? SelfTest(string path, string usmap)
    {
        const int Want = 8;
        var mappings = ReplayCameras.Mappings(usmap);
        var cell = new LegacyPackage(path);
        List<int> Sectors() => Enumerable.Range(0, cell.ExportCount).Where(e => cell.ExportClass(e) == "RaceSector").OrderBy(e => ReadIndex(cell.GetExportData(e), mappings)).ToList();
        var host = Sectors();
        Grow(cell, mappings, host[^2], host[^1], host.Count, Want);
        string temp = Path.Combine(Path.GetTempPath(), $"acr-ref-sectors-{Environment.ProcessId}.umap");
        try
        {
            cell.SaveTo(temp);
            cell = new LegacyPackage(temp);
        }
        finally { foreach (var ext in new[] { ".umap", ".uexp" }) File.Delete(Path.ChangeExtension(temp, ext)); }
        var got = Sectors();
        var indices = got.Select(e => ReadIndex(cell.GetExportData(e), mappings)).ToList();
        if (!indices.SequenceEqual(Enumerable.Range(0, Want))) return $"indices {string.Join(", ", indices)}";
        var listed = Actors(cell, cell.ExportOuter(got[0]) - 1, [.. got]);
        if (got.FirstOrDefault(e => listed.Count(a => a == e) != 1, -1) is >= 0 and var lost) return $"{cell.ExportName(lost)} is not once in the level's actors";
        foreach (int e in got)
        {
            var own = Enumerable.Range(0, cell.ExportCount).Where(c => cell.ExportOuter(c) == e + 1).ToHashSet();
            var refs = UnvEdit.ObjectRefs(cell.GetExportData(e), mappings, "RaceSector").Where(r => r.index > 0).Select(r => r.index - 1).ToHashSet();
            if (!refs.SetEquals(own)) return $"{cell.ExportName(e)}: its components are {string.Join(", ", own)}, it refers to {string.Join(", ", refs)}";
        }
        return null;
    }

    /// Each RaceSector actor's name and Index, in export order (for the report).
    public static List<string> Indices(LegacyPackage cell, TypeMappings mappings) =>
        Enumerable.Range(0, cell.ExportCount).Where(e => cell.ExportClass(e) == "RaceSector")
            .Select(e => $"{cell.ExportName(e)}: {ReadIndex(cell.GetExportData(e), mappings)}").ToList();

    /// RaceSector.Index (0, the default, when it is not written).
    static int ReadIndex(byte[] d, TypeMappings mappings) => IndexAt(d, mappings) is { } at ? BinaryPrimitives.ReadInt32LittleEndian(d.AsSpan(at)) : 0;

    /// Where RaceSector.Index's value is in the actor's data, or null when it is not written.
    static int? IndexAt(byte[] d, TypeMappings mappings)
    {
        const string cls = "RaceSector";
        var slot = Scenery.SlotOf(mappings, cls, cls, "Index") ?? throw new InvalidDataException("no RaceSector.Index in the mappings");
        int p = 0;
        var slots = Unv.ReadHeader(d, ref p);
        if (!slots.Any(s => s.Index == slot && !s.Zero)) return null;
        int at = p;
        foreach (var s in slots.Where(s => s.Index < slot && !s.Zero))
            at += Scenery.FixedSize(mappings, cls, s.Index) ?? throw new InvalidDataException($"RaceSector: slot {s.Index} before Index has no fixed size");
        return at;
    }

    /// The level's actor list in its data (offset of its count, count): the one array of package indices, all of them
    /// the level's exports (a null entry allowed), that lists the given actors. original: the exports of the package as read.
    internal static (int at, int n) ActorList(LegacyPackage cell, int level, int[] must, int original)
    {
        var d = cell.GetExportData(level);
        var found = new List<(int at, int n)>();
        for (int p = 0; p + 4 <= d.Length; p++)
        {
            int n = BinaryPrimitives.ReadInt32LittleEndian(d.AsSpan(p));
            if (n < must.Length || n > original || p + 4 + 4 * n > d.Length) continue;
            var seen = new HashSet<int>();
            bool ok = true;
            for (int k = 0; k < n && ok; k++)
            {
                int v = BinaryPrimitives.ReadInt32LittleEndian(d.AsSpan(p + 4 + 4 * k));
                ok = v == 0 || (v > 0 && v <= original && cell.ExportOuter(v - 1) == level + 1 && seen.Add(v));
            }
            // an actor's index can read as the count of the actors after it: inside the list already found
            if (ok && must.All(a => seen.Contains(a + 1)) && !found.Any(f => p < f.at + 4 + 4 * f.n)) found.Add((p, n));
        }
        if (found.Count != 1)
            throw new InvalidDataException(found.Count == 0 ? "the level's actor list is not in its data"
                : $"the level's data has {found.Count} arrays that look like its actor list (at {string.Join(", ", found.Select(f => f.at))})");
        return found[0];
    }

    /// fork extension: the actors of the level's list that holds the given ones (export indices; no null entries).
    internal static List<int> Actors(LegacyPackage cell, int level, int[] must)
    {
        var (at, n) = ActorList(cell, level, must, cell.ExportCount);
        var d = cell.GetExportData(level);
        return [.. Enumerable.Range(0, n).Select(k => BitConverter.ToInt32(d, at + 4 + 4 * k)).Where(v => v > 0).Select(v => v - 1)];
    }

    /// The level's data with the new actors added to its actor list.
    internal static byte[] WithActors(LegacyPackage cell, int level, int[] must, List<int> add)
    {
        var d = cell.GetExportData(level);
        var (at, count) = ActorList(cell, level, must, original: add.Min());
        int end = at + 4 + 4 * count;
        var r = new byte[d.Length + 4 * add.Count];
        d.AsSpan(0, end).CopyTo(r);
        BinaryPrimitives.WriteInt32LittleEndian(r.AsSpan(at), count + add.Count);
        for (int k = 0; k < add.Count; k++) BinaryPrimitives.WriteInt32LittleEndian(r.AsSpan(end + 4 * k), add[k] + 1);
        d.AsSpan(end).CopyTo(r.AsSpan(end + 4 * add.Count));
        return r;
    }
}
