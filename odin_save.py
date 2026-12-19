"""Reader for the Odin Serializer binary format that BALL x PIT uses for its save files."""
import struct
import uuid

PRIMITIVES = {
    15: "<b", 17: "<B", 19: "<h", 21: "<H", 23: "<i", 25: "<I",
    27: "<q", 29: "<Q", 31: "<f", 33: "<d", 37: "<H", 43: "<?",
}
END_NODE, START_ARRAY, END_ARRAY, PRIMITIVE_ARRAY, END_STREAM = 5, 6, 7, 8, 49


class Reader:
    def __init__(self, data):
        self.data = data
        self.pos = 0
        self.types = {}
        self.nodes = {}

    def unpack(self, fmt):
        value = struct.unpack_from(fmt, self.data, self.pos)[0]
        self.pos += struct.calcsize(fmt)
        return value

    def take(self, size):
        if size < 0 or self.pos + size > len(self.data):
            raise ValueError(f"Unexpected end of save at byte {self.pos}")
        self.pos += size
        return self.data[self.pos - size:self.pos]

    def string(self):
        wide = self.unpack("<B")
        length = self.unpack("<i")
        return self.take(length * 2).decode("utf-16-le") if wide else self.take(length).decode("latin-1")

    def type_name(self):
        tag = self.unpack("<B")
        if tag == 46:
            return None
        type_id = self.unpack("<i")
        if tag == 47:
            self.types[type_id] = self.string()
        elif tag != 48:
            raise ValueError(f"Unexpected type tag {tag} at byte {self.pos}")
        return self.types[type_id]

    def entry(self):
        """Return (tag, name, value) for the next entry."""
        tag = self.unpack("<B")
        if tag in (END_NODE, END_ARRAY, END_STREAM):
            return tag, None, None
        if tag == START_ARRAY:
            self.unpack("<q")
            return tag, None, self.children(END_ARRAY)[1]
        if tag == PRIMITIVE_ARRAY:
            count, size = self.unpack("<i"), self.unpack("<i")
            raw = self.take(count * size)
            fmt = {1: "B", 2: "h", 4: "i", 8: "q"}.get(size)
            return tag, None, list(struct.unpack(f"<{count}{fmt}", raw)) if fmt else raw

        named = tag % 2 == 1 if tag < 47 else tag == 50
        base = tag if named else tag - 1
        name = self.string() if named else None
        if base in (1, 3):
            type_name = self.type_name()
            node = {"$type": type_name}
            if base == 1:
                self.nodes[self.unpack("<i")] = node
            fields, items = self.children(END_NODE)
            node.update(fields)
            if items:
                node["$items"] = items
            return tag, name, node
        if base == 9:
            return tag, name, self.nodes.get(self.unpack("<i"))
        if base == 11:
            return tag, name, self.unpack("<i")
        if base in (13, 41):
            return tag, name, str(uuid.UUID(bytes_le=self.take(16)))
        if base == 35:
            return tag, name, self.take(16)
        if base in (39, 50):
            return tag, name, self.string()
        if base == 45:
            return tag, name, None
        if base in PRIMITIVES:
            return tag, name, self.unpack(PRIMITIVES[base])
        raise ValueError(f"Unknown entry tag {tag} at byte {self.pos}")

    def children(self, end_tag):
        fields, items = {}, []
        while True:
            tag, name, value = self.entry()
            if tag == end_tag:
                return fields, items
            if tag in (END_NODE, END_ARRAY, END_STREAM):
                raise ValueError(f"Unexpected end tag {tag} at byte {self.pos}")
            if name is not None:
                fields[name] = value
            elif tag in (START_ARRAY, PRIMITIVE_ARRAY):
                items = value
            else:
                items.append(value)


def load(path):
    with open(path, "rb") as handle:
        return Reader(handle.read()).entry()[2]
