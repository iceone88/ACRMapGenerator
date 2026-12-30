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
        var children = Enumerable.Range(0, cell.ExportCount).ToLookup(cell.ExportOuter);
        var comps = children[split + 1].ToList();
        if (ReadIndex(cell.GetExportData(split), mappings) != have - 2 || ReadIndex(cell.GetExportData(finish), mappings) != have - 1)
            throw new InvalidDataException($"the host's last split and finish are not RaceSector {have - 2} and {have - 1}");
        if (comps.Any(c => children[c + 1].Any())) throw new InvalidDataException($"{cell.ExportName(split)}: a component has components of its own");

        for (int index = have - 1; index < want - 1; index++)
        {
            var entry = cell.ExportEntry(split);
            int I(byte[] e, int at) => BinaryPrimitives.ReadInt32LittleEndian(e.AsSpan(at));
            // the actor first (its data patched once its components have their indices), then each component
            int actor = cell.AddExport(I(entry, 0), I(entry, 8), level + 1, $"RaceSector_AcrMg_{index}", 0,
                                       BinaryPrimitives.ReadUInt32LittleEndian(entry.AsSpan(24)), I(entry, 52) != 0, []) - 1;
            var map = new Dictionary<int, int> { [split + 1] = actor + 1 };
            foreach (int c in comps)
            {
                var ce = cell.ExportEntry(c);
                int n = cell.AddExport(I(ce, 0), I(ce, 8), actor + 1, cell.ExportName(c), I(ce, 20),
                                       BinaryPrimitives.ReadUInt32LittleEndian(ce.AsSpan(24)), I(ce, 52) != 0, (byte[])cell.GetExportData(c).Clone());
                map[c + 1] = n;
            }
            foreach (int c in comps) CopyDeps(cell, c, map[c + 1] - 1, map);
            cell.SetExportData(actor, WithRefs(cell.GetExportData(split), map, cell.ExportName(split)));
            cell.SetExportData(actor, WithIndex(cell.GetExportData(actor), mappings, index));
            CopyDeps(cell, split, actor, map);
            cell.AddExportDep(level, "CBS", actor + 1);
            made.Add(actor);
        }
        cell.SetExportData(finish, WithIndex(cell.GetExportData(finish), mappings, want - 1));
        cell.SetExportData(level, WithActors(cell, level, [split, finish], made));
        return made;
    }

    /// Copies an actor of a level with its components, count times, named name(1), name(2), ...; returns actor exports.
    internal static List<int> CopyActor(LegacyPackage cell, TypeMappings mappings, string cls, int actor, int count, Func<int, string> name, params int[] beside)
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
            return cell.AddExport(I(0), I(8), outer, called, 0, BinaryPrimitives.ReadUInt32LittleEndian(entry.AsSpan(24)), I(52) != 0,
                (byte[])cell.GetExportData(e).Clone());
        }
        for (int n = 1; n <= count; n++)
        {
            int copy = Copy(actor, level + 1, name(n));
            var map = new Dictionary<int, int> { [actor + 1] = copy };
            foreach (int component in comps) map[component + 1] = Copy(component, copy, cell.ExportName(component));
            foreach (int e in comps.Append(actor)) CopyDeps(cell, e, map[e + 1] - 1, map);
            var data = cell.GetExportData(copy - 1);
            foreach (var (at, index) in refs) BinaryPrimitives.WriteInt32LittleEndian(data.AsSpan(at), map[index]);
            made.Add(copy - 1);
            cell.AddExportDep(level, "CBS", copy);
        }
        cell.SetExportData(level, WithActors(cell, level, [actor, .. beside], made));
        return made;
    }

    /// The export's preload dependencies for its copy, with the copied exports' indices swapped in.
    static void CopyDeps(LegacyPackage cell, int from, int to, Dictionary<int, int> map)
    {
        var deps = cell.ExportDeps(from);
        int[] Of(string k) => deps.Where(d => d.kind == k).Select(d => map.GetValueOrDefault(d.index, d.index)).ToArray();
        cell.SetExportDeps(to, Of("SBS"), Of("CBS"), Of("SBC"), Of("CBC"));
    }

    /// The actor's data with its components' package indices swapped for the copies' (Trigger, SplineLocations and
    /// RootComponent hold them as 4-byte object references). Each must be found: a reference that is not there means
    /// the layout is not what this was written for.
    static byte[] WithRefs(byte[] d, Dictionary<int, int> map, string name)
    {
        var r = (byte[])d.Clone();
        foreach (var (from, to) in map)
        {
            int found = 0;
            for (int p = 0; p + 4 <= r.Length; p++)
                if (BinaryPrimitives.ReadInt32LittleEndian(r.AsSpan(p)) == from)
                {
                    BinaryPrimitives.WriteInt32LittleEndian(r.AsSpan(p), to);
                    found++;
                    p += 3;
                }
            if (found == 0 && from != map.Keys.First()) throw new InvalidDataException($"{name}: no reference to export {from - 1} in its data");
        }
        return r;
    }

    /// RaceSector.Index set to `index` (an int written in the actor's data: the copied split's and the finish's are).
    static byte[] WithIndex(byte[] d, TypeMappings mappings, int index)
    {
        var r = (byte[])d.Clone();
        BinaryPrimitives.WriteInt32LittleEndian(r.AsSpan(IndexAt(d, mappings) ?? throw new InvalidDataException("RaceSector.Index is not written in the actor copied")), index);
        return r;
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
