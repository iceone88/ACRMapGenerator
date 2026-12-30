using System.Buffers.Binary;
using CUE4Parse.MappingsProvider;

namespace AcrRef;

/// (fork extension) Single-property edits of unversioned export data (Unv.cs): where a property's value is, setting a
/// Vector / Rotator (inserted when the data does not have it), removing a property. Values before the one looked for
/// are stepped over by their type (UnvSlots.FixedSize), also arrays, structs with their own header and
/// soft object paths, as a component can have before its transform.
internal static class UnvEdit
{
    /// The property's value (null when absent or a zero slot), the offset where it is or would be, and the header.
    static (int at, bool there, List<Unv.Slot> slots, int slot, int valuesAt) Find(byte[] d, TypeMappings mappings, string cls, string owner, string property)
    {
        int slot = UnvSlots.Find(mappings, cls, property, owner) ?? throw new InvalidDataException($"{cls}: no {owner}.{property} in the mappings");
        int p = 0;
        var slots = Unv.ReadHeader(d, ref p);
        int at = p;
        foreach (var s in slots.Where(s => s.Index < slot && !s.Zero)) at += SizeAt(d, at, mappings, cls, s.Index);
        return (at, slots.Any(s => s.Index == slot && !s.Zero), slots, slot, p);
    }

    /// Byte size of the value of cls's slot at `at` in the data.
    static int SizeAt(byte[] d, int at, TypeMappings mappings, string cls, int slot) =>
        UnvSlots.Locate(mappings, cls, slot) is var (owner, rel) && owner.Properties.TryGetValue(rel, out var prop)
            ? SizeOf(d, at, mappings, prop.MappingType) : throw new InvalidDataException($"{cls}: slot {slot} is not in the mappings");

    static int SizeOf(byte[] d, int at, TypeMappings mappings, PropertyType type)
    {
        if (UnvSlots.FixedSize(type) is { } n) return n;
        int I(int offset) => BinaryPrimitives.ReadInt32LittleEndian(d.AsSpan(at + offset));
        switch (type.Type)
        {
            case "ArrayProperty" when type.InnerType is { } inner:
                int end = at + 4;
                for (int k = I(0); k > 0; k--) end += SizeOf(d, end, mappings, inner);
                return end - at;
            case "MapProperty" when type.InnerType is { } key && type.ValueType is { } value:
                int m = at + 4;
                for (int k = I(0); k > 0; k--) m += SizeOf(d, m, mappings, key);
                int pairs = BinaryPrimitives.ReadInt32LittleEndian(d.AsSpan(m));
                m += 4;
                for (; pairs > 0; pairs--) { m += SizeOf(d, m, mappings, key); m += SizeOf(d, m, mappings, value); }
                return m - at;
            case "OptionalProperty" when type.InnerType is { } some:
                return 4 + (I(0) != 0 ? SizeOf(d, at + 4, mappings, some) : 0);
            case "SoftObjectProperty":   // package and asset FNames, sub-path string (negative length: UTF-16)
                return 20 + (I(16) < 0 ? -2 * I(16) : I(16));
            case "StructProperty" when type.StructType is { } st && mappings.Types.ContainsKey(st):   // its own header and values
                int p = at;
                foreach (var s in Unv.ReadHeader(d, ref p).Where(s => !s.Zero).ToList()) p += SizeAt(d, p, mappings, st, s.Index);
                return p - at;
        }
        throw new InvalidDataException($"the size of a {type.Type} is not known here");
    }

    /// A SceneComponent's RelativeLocation (X, Y, Z) or RelativeRotation (pitch, yaw, roll); zeros when not written.
    public static double[] Triple(byte[] d, TypeMappings mappings, string cls, string property)
    {
        var (at, there, _, _, _) = Find(d, mappings, cls, "SceneComponent", property);
        return there ? [.. Enumerable.Range(0, 3).Select(i => BinaryPrimitives.ReadDoubleLittleEndian(d.AsSpan(at + 8 * i)))] : [0, 0, 0];
    }

    public static byte[] WithTriple(byte[] d, TypeMappings mappings, string cls, string property, double[] v)
    {
        var (at, there, slots, slot, valuesAt) = Find(d, mappings, cls, "SceneComponent", property);
        var value = new byte[24];
        for (int i = 0; i < 3; i++) BinaryPrimitives.WriteDoubleLittleEndian(value.AsSpan(8 * i), v[i]);
        return Rewrite(d, slots.Where(s => s.Index != slot).Append(new Unv.Slot(slot, false)), valuesAt, at, there ? 24 : 0, value);
    }

    /// The property's value as its bytes are written; null when it is not (its class's default, or zero).
    public static byte[]? Value(byte[] d, TypeMappings mappings, string cls, string owner, string property)
    {
        var (at, there, _, slot, _) = Find(d, mappings, cls, owner, property);
        return there ? d.AsSpan(at, SizeAt(d, at, mappings, cls, slot)).ToArray() : null;
    }

    /// The data with the property's value (its bytes as written: numbers little-endian, a struct from Struct, an array's
    /// count before its values) set, or put in when it is not written.
    public static byte[] With(byte[] d, TypeMappings mappings, string cls, string owner, string property, byte[] value)
    {
        var (at, there, slots, slot, valuesAt) = Find(d, mappings, cls, owner, property);
        return Rewrite(d, slots.Where(s => s.Index != slot).Append(new Unv.Slot(slot, false)), valuesAt, at, there ? SizeAt(d, at, mappings, cls, slot) : 0, value);
    }

    /// A struct's value taken apart: each property's bytes by name, null when it is not written or is a zero slot.
    public static Dictionary<string, byte[]?> Fields(byte[] d, TypeMappings mappings, string type)
    {
        var res = UnvSlots.Of(mappings, type).ToDictionary(x => x.prop.Name, _ => (byte[]?)null);
        int p = 0;
        foreach (var s in Unv.ReadHeader(d, ref p).Where(s => !s.Zero).ToList())
        {
            var (owner, rel) = UnvSlots.Locate(mappings, type, s.Index) ?? throw new InvalidDataException($"{type}: slot {s.Index} is not in the mappings");
            int n = SizeAt(d, p, mappings, type, s.Index);
            res[owner.Properties[rel].Name] = d.AsSpan(p, n).ToArray();
            p += n;
        }
        return res;
    }

    /// The object's direct ObjectProperty references: each value's offset and package index.
    public static List<(int at, int index)> ObjectRefs(byte[] d, TypeMappings mappings, string cls)
    {
        var res = new List<(int, int)>();
        int p = 0;
        foreach (var s in Unv.ReadHeader(d, ref p).Where(s => !s.Zero).ToList())
        {
            var (owner, rel) = UnvSlots.Locate(mappings, cls, s.Index) ?? throw new InvalidDataException($"{cls}: slot {s.Index} is not in the mappings");
            if (owner.Properties[rel].MappingType.Type == "ObjectProperty") res.Add((p, BinaryPrimitives.ReadInt32LittleEndian(d.AsSpan(p))));
            p += SizeAt(d, p, mappings, cls, s.Index);
        }
        return res;
    }

    /// Struct elements of an array value (count followed by elements); none for a null array.
    public static List<byte[]> Items(byte[]? d, TypeMappings mappings, string type)
    {
        var res = new List<byte[]>();
        if (d is null) return res;
        int at = 4, count = BinaryPrimitives.ReadInt32LittleEndian(d);
        for (int k = 0; k < count; k++)
        {
            int p = at;
            foreach (var s in Unv.ReadHeader(d, ref p).Where(s => !s.Zero).ToList()) p += SizeAt(d, p, mappings, type, s.Index);
            res.Add(d.AsSpan(at, p - at).ToArray());
            at = p;
        }
        return res;
    }

    /// A struct's value with the given properties written. Null writes a zero slot.
    public static byte[] Struct(TypeMappings mappings, string type, params (string property, byte[]? value)[] values)
    {
        var slots = values.Select(v => (slot: UnvSlots.Find(mappings, type, v.property) ?? throw new InvalidDataException($"no {type}.{v.property} in the mappings"), v.value))
            .OrderBy(v => v.slot).ToList();
        using var ms = new MemoryStream();
        using var w = new BinaryWriter(ms);
        Unv.WriteHeader(w, slots.Select(v => new Unv.Slot(v.slot, v.value is null)).ToList());
        foreach (var (_, value) in slots) w.Write(value ?? []);
        return ms.ToArray();
    }

    /// The data without the property (so it has its class's default), or as it is when the property is not written.
    public static byte[] Without(byte[] d, TypeMappings mappings, string cls, string owner, string property)
    {
        var (at, there, slots, slot, valuesAt) = Find(d, mappings, cls, owner, property);
        return slots.All(s => s.Index != slot) ? d
            : Rewrite(d, slots.Where(s => s.Index != slot), valuesAt, at, there ? SizeAt(d, at, mappings, cls, slot) : 0, []);
    }

    static byte[] Rewrite(byte[] d, IEnumerable<Unv.Slot> slots, int valuesAt, int at, int cut, byte[] value)
    {
        using var ms = new MemoryStream(d.Length + 32);
        using var w = new BinaryWriter(ms);
        Unv.WriteHeader(w, slots.OrderBy(s => s.Index).ToList());
        w.Write(d, valuesAt, at - valuesAt);
        w.Write(value);
        w.Write(d, at + cut, d.Length - at - cut);
        return ms.ToArray();
    }
}
