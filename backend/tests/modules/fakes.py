"""Minimal in-memory stand-ins for Motor collections, enough for service-level tests."""
import copy
import re
import itertools

from pymongo.errors import DuplicateKeyError

_ids = itertools.count(1)


def reviewing(system: str) -> bool:
    """True for the reviewer's call (knowledge/review.py). A scripted model that gives its answers in turn leaves this one out of the
    count and returns None: no reviewer, so the code's own checks stand alone (tests/modules/knowledge/test_review.py tests it)."""
    return system.startswith("You check a reply before it is sent")



def _get(doc, key):
    """A field, following dotted paths ("dm.id") as Mongo does; through a list of documents ("news.item_id") it gives the list of
    their values, which the array-membership match in `_match` then reads."""
    val = doc
    for part in key.split("."):
        if isinstance(val, list):
            val = [x.get(part) for x in val if isinstance(x, dict)]
            continue
        if not isinstance(val, dict):
            return None
        val = val.get(part)
    return val


def _match(doc, flt):
    for key, cond in flt.items():
        if key == "$or":
            if not any(_match(doc, f) for f in cond):
                return False
            continue
        val = _get(doc, key)
        if isinstance(cond, dict) and isinstance(val, list) and set(cond) <= {"$gte", "$gt", "$lt", "$lte"}:
            # through an array of documents ("history.started_at"): any element that matches, as Mongo does
            if not any(_match({"v": v}, {"v": cond}) for v in val):
                return False
            continue
        if isinstance(cond, dict):
            for op, arg in cond.items():
                if op == "$gte" and not (val is not None and val >= arg):
                    return False
                if op == "$gt" and not (val is not None and val > arg):
                    return False
                if op == "$lt" and not (val is not None and val < arg):
                    return False
                if op == "$lte" and not (val is not None and val <= arg):
                    return False
                if op == "$in" and not (any(v in arg for v in val) if isinstance(val, list) else val in arg):   # as Mongo: any element
                    return False
                if op == "$nin" and val in arg:
                    return False
                if op == "$exists" and (val is not None) != bool(arg):
                    return False
                if op == "$ne" and val == arg:
                    return False
                if op == "$regex" and not (isinstance(val, str) and re.search(arg, val)):
                    return False
        elif isinstance(val, list) and not isinstance(cond, list):
            if cond not in val:  # Mongo array-membership semantics
                return False
        elif val != cond:
            return False
    return True


class _Cursor:
    def __init__(self, docs):
        self.docs = docs

    def sort(self, field, direction=1):
        self.docs.sort(key=lambda d: _get(d, field) if "." in field else d[field], reverse=direction < 0)
        return self

    def limit(self, n):
        self.docs = self.docs[:n]
        return self

    async def to_list(self, length=None):
        return [copy.deepcopy(d) for d in self.docs]

    def __aiter__(self):
        return self._each()

    async def _each(self):
        for d in self.docs:
            yield copy.deepcopy(d)


class _UpdateResult:
    def __init__(self, n):
        self.matched_count = self.modified_count = n


class FakeCollection:
    def __init__(self):
        self.docs = []

    async def insert_one(self, doc):
        doc = copy.deepcopy(doc)
        doc.setdefault("_id", f"id{next(_ids)}")
        if any(d["_id"] == doc["_id"] for d in self.docs):  # like Mongo: _id is unique
            raise DuplicateKeyError(f"E11000 duplicate key: {doc['_id']!r}")
        self.docs.append(doc)
        return type("R", (), {"inserted_id": doc["_id"]})

    async def find_one(self, flt=None, projection=None, sort=None):
        if isinstance(projection, list):   # an older call passed sort second
            projection, sort = None, projection
        found = [d for d in self.docs if _match(d, flt or {})]
        if sort:
            field, direction = sort[0]
            found.sort(key=lambda d: d[field], reverse=direction < 0)
        return copy.deepcopy(found[0]) if found else None

    async def count_documents(self, flt=None):
        return sum(1 for d in self.docs if _match(d, flt or {}))

    def find(self, flt=None, projection=None):
        return _Cursor([d for d in self.docs if _match(d, flt or {})])

    @staticmethod
    def _apply(d, update):
        for k, v in update.get("$set", {}).items():
            *path, last = k.split(".")
            node = d
            for part in path:   # "facts.3": into the dict or list, as Mongo's dotted paths do
                node = node[int(part)] if isinstance(node, list) else node.setdefault(part, {})
            if isinstance(node, list):
                node[int(last)] = v
            else:
                node[last] = v
        for k, v in update.get("$inc", {}).items():
            *path, last = k.split(".")   # "kinds.project": into nested dicts, as Mongo's dotted paths do
            node = d
            for part in path:
                node = node.setdefault(part, {})
            node[last] = node.get(last, 0) + v
        for k, v in update.get("$max", {}).items():
            if d.get(k) is None or v > d[k]:
                d[k] = v
        for k, v in update.get("$addToSet", {}).items():
            if v not in d.setdefault(k, []):
                d[k].append(v)
        for k, v in update.get("$push", {}).items():
            if isinstance(v, dict) and "$each" in v:   # {"$each": [...], "$slice": -n}
                d.setdefault(k, []).extend(v["$each"])
                if "$slice" in v:
                    d[k] = d[k][v["$slice"]:] if v["$slice"] < 0 else d[k][:v["$slice"]]
            else:
                d.setdefault(k, []).append(v)
        for k in update.get("$unset", {}):
            *path, last = k.split(".")   # "enrichment.steps.places": a missing step on the way is nothing to remove
            node = d
            for part in path:
                node = node.get(part) if isinstance(node, dict) else None
            if isinstance(node, dict):
                node.pop(last, None)

    async def delete_one(self, flt):
        for i, d in enumerate(self.docs):
            if _match(d, flt):
                del self.docs[i]
                return type("R", (), {"deleted_count": 1})
        return type("R", (), {"deleted_count": 0})

    async def delete_many(self, flt):
        before = len(self.docs)
        self.docs = [d for d in self.docs if not _match(d, flt)]
        return type("R", (), {"deleted_count": before - len(self.docs)})

    async def update_one(self, flt, update, upsert=False):
        for d in self.docs:
            if _match(d, flt):
                self._apply(d, update)
                return _UpdateResult(1)
        if upsert:   # a new document from the filter's plain fields, then the update
            d = {k: v for k, v in flt.items() if not k.startswith("$") and not isinstance(v, dict)}
            self._apply(d, update)
            d.update(update.get("$setOnInsert", {}))   # only when the upsert inserts, as Mongo does
            self.docs.append(d)
        return _UpdateResult(0)

    async def find_one_and_update(self, flt, update, sort=None, return_document=False, projection=None, upsert=False):
        """Like Motor's: the first match by `sort` (several keys, in order) is updated; the document as it was before, or after
        with return_document=True; None when nothing matches."""
        found = [d for d in self.docs if _match(d, flt or {})]
        for field, direction in reversed(sort or []):
            found.sort(key=lambda d: (d.get(field) is None, d.get(field)), reverse=direction < 0)
        if not found:
            return None
        before = copy.deepcopy(found[0])
        self._apply(found[0], update)
        return copy.deepcopy(found[0]) if return_document else before

    async def replace_one(self, flt, doc, upsert=False):
        for i, d in enumerate(self.docs):
            if _match(d, flt):
                self.docs[i] = copy.deepcopy(doc)
                return _UpdateResult(1)
        if upsert:
            self.docs.append(copy.deepcopy(doc))
        return _UpdateResult(0)

    async def update_many(self, flt, update):
        for d in self.docs:
            if _match(d, flt):
                self._apply(d, update)


class FakeDb:
    def __init__(self):
        self.cols = {}

    def get_collection(self, name):
        return self.cols.setdefault(name, FakeCollection())

    def __getattr__(self, name):   # db.listings, as Motor allows
        if name.startswith("_"):
            raise AttributeError(name)
        return self.get_collection(name)
