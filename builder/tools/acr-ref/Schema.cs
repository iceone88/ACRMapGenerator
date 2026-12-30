using CUE4Parse.MappingsProvider;
using CUE4Parse.MappingsProvider.Usmap;

namespace AcrRef;

/// Prints the unversioned serialization schema of usmap types: own properties first, then each super's,
/// which is the index order used by FUnversionedHeader.
internal static class Schema
{
    public static int Run(Options o)
    {
        var mappings = new FileUsmapTypeMappingsProvider(o.Usmap, StringComparer.OrdinalIgnoreCase).MappingsForGame!;
        foreach (var name in o.Positional)
        {
            if (!mappings.Types.TryGetValue(name, out var s)) { Console.WriteLine($"{name}: not in mappings"); continue; }
            Console.WriteLine($"== {name}");
            int baseIndex = 0;
            for (var cur = s; cur is not null; cur = cur.Super?.Value)
            {
                foreach (var (index, p) in cur.Properties.OrderBy(kv => kv.Key))
                    Console.WriteLine($"  {baseIndex + index,4}  {cur.Name}.{p.Name}{(p.ArraySize > 1 ? $"[{p.ArraySize}]" : "")} : {Describe(p.MappingType)}");
                baseIndex += cur.PropertyCount;
            }
        }
        return 0;
    }

    static string Describe(PropertyType t) => t.Type switch
    {
        "StructProperty" => $"Struct<{t.StructType}>",
        "ArrayProperty" or "SetProperty" => $"{t.Type[..^8]}<{Describe(t.InnerType)}>",
        "MapProperty" => $"Map<{Describe(t.InnerType)}, {Describe(t.ValueType)}>",
        "EnumProperty" => $"Enum<{t.EnumName}, {(t.InnerType is null ? "?" : Describe(t.InnerType))}>",
        "ByteProperty" when t.EnumName is not null => $"ByteEnum<{t.EnumName}>",
        _ => t.Type,
    };
}

/// fork extension: the unversioned slots of a usmap class, in FUnversionedHeader's index order (the class's own
/// properties first, then each super's): one walk for the property readers (Splines, Scenery, GameMeshInstances),
/// which each had their own, and one table of value sizes, which had drifted apart.
internal static class UnvSlots
{
    /// Each property of cls and its supers with its slot, in slot order; nothing when cls is not in the mappings.
    public static IEnumerable<(int slot, Struct owner, PropertyInfo prop)> Of(TypeMappings mappings, string cls)
    {
        if (!mappings.Types.TryGetValue(cls, out var s)) yield break;
        int b = 0;
        for (var cur = s; cur is not null; cur = cur.Super?.Value)
        {
            foreach (var (i, p) in cur.Properties.OrderBy(kv => kv.Key)) yield return (b + i, cur, p);
            b += cur.PropertyCount;
        }
    }

    /// Slot of a property by name on cls or its supers (on owner only, when given); null when none.
    public static int? Find(TypeMappings mappings, string cls, string prop, string? owner = null) =>
        Of(mappings, cls).Where(x => x.prop.Name == prop && (owner is null || x.owner.Name == owner)).Select(x => (int?)x.slot).FirstOrDefault();

    /// The struct in cls's chain whose properties hold slot, and slot's index among them; null when cls or slot is not
    /// in the mappings.
    public static (Struct owner, int rel)? Locate(TypeMappings mappings, string cls, int slot)
    {
        if (!mappings.Types.TryGetValue(cls, out var s)) return null;
        for (var cur = s; cur is not null; cur = cur.Super?.Value)
        {
            if (slot < cur.PropertyCount) return (cur, slot);
            slot -= cur.PropertyCount;
        }
        return null;
    }

    /// Byte size of a value of type t in unversioned serialization; null when it depends on the data.
    public static int? FixedSize(PropertyType? t) => t?.Type switch
    {
        "BoolProperty" or "ByteProperty" or "Int8Property" => 1,
        "Int16Property" or "UInt16Property" => 2,
        "IntProperty" or "UInt32Property" or "FloatProperty" or "ObjectProperty" or "ClassProperty" => 4,
        "Int64Property" or "UInt64Property" or "DoubleProperty" or "NameProperty" => 8,
        "EnumProperty" => t.InnerType is null ? 1 : FixedSize(t.InnerType),
        "StructProperty" => t.StructType switch
        {
            "Color" => 4, "Vector2D" or "LinearColor" or "Guid" => 16, "Vector" or "Rotator" => 24, "Quat" => 32, "Box" => 49, _ => null,
        },
        _ => null,
    };
}
