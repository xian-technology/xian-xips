# A small free registry that shows the lookups and events of XSC-0006.
# Fees, limits on records and approvals are the choice of each registry.

LEASE_DAYS = 365
MIN_NAME_LENGTH = 3
MAX_NAME_LENGTH = 32
RECORD_KEY_CHARS = "abcdefghijklmnopqrstuvwxyz0123456789._-"

owners = Hash(default_value="")
expiries = Hash()
# Counts how often a name got a new owner. Records and primary names belong to
# one generation, so they end with the ownership they came from.
generations = Hash(default_value=0)
name_records = Hash()
primary_names = Hash()

NameRegisteredEvent = LogEvent(
    "NameRegistered",
    {"name": indexed(str), "owner": indexed(str)},
)
NameRenewedEvent = LogEvent(
    "NameRenewed",
    {"name": indexed(str), "owner": indexed(str)},
)
NameTransferredEvent = LogEvent(
    "NameTransferred",
    {"name": indexed(str), "from": indexed(str), "to": indexed(str)},
)
PrimaryNameChangedEvent = LogEvent(
    "PrimaryNameChanged",
    {"address": indexed(str), "name": indexed(str)},
)
RecordChangedEvent = LogEvent(
    "RecordChanged",
    {"name": indexed(str), "key": indexed(str), "value": str},
)


def require_address(address: str):
    assert address != "", "Account must not be empty."
    key = address.strip().lower()
    assert address == key or len(key) != 64 or key.strip("0123456789abcdef") != "", (
        "Account key must use canonical lowercase hex."
    )


# The stored spelling of a name, or None for text that can never be a name.
def canonical_name(name: str):
    if not (MIN_NAME_LENGTH <= len(name) <= MAX_NAME_LENGTH):
        return None
    if not (name.isascii() and name.isalnum()):
        return None
    return name.lower()


# The stored spelling of a registered name that has not expired, or None.
def active_name(name: str):
    key = canonical_name(name)
    if key is None or owners[key] == "" or now >= expiries[key]:
        return None
    return key


def require_owned_name(name: str):
    key = active_name(name)
    assert key is not None and owners[key] == ctx.caller, (
        "You do not own this name, or it has expired."
    )
    return key


def set_owner(key: str, owner: str):
    owners[key] = owner
    generations[key] += 1


@export
def resolve(name: str):
    return owner_of(name)


@export
def owner_of(name: str):
    key = active_name(name)
    return None if key is None else owners[key]


@export
def primary_name(address: str):
    primary = primary_names[address]
    if primary is None:
        return None
    name = primary["name"]
    if primary["generation"] != generations[name]:
        return None
    return active_name(name)


@export
def expiry_of(name: str):
    key = active_name(name)
    return None if key is None else expiries[key]


@export
def get_records(name: str):
    key = active_name(name)
    if key is None:
        return None
    return name_records[key, generations[key]] or {}


@export
def register(name: str):
    key = canonical_name(name)
    assert key is not None, "A name has 3 to 32 letters (a-z) and digits."
    assert not importlib.exists(key), "This is the name of a contract."
    assert active_name(key) is None, "This name is taken."
    set_owner(key, ctx.caller)
    expiries[key] = now + datetime.timedelta(days=LEASE_DAYS)
    NameRegisteredEvent({"name": key, "owner": ctx.caller})


@export
def renew(name: str):
    key = require_owned_name(name)
    expiries[key] += datetime.timedelta(days=LEASE_DAYS)
    NameRenewedEvent({"name": key, "owner": ctx.caller})


@export
def transfer(name: str, to: str):
    require_address(to)
    key = require_owned_name(name)
    assert to != ctx.caller, "This account already owns the name."
    set_owner(key, to)
    NameTransferredEvent({"name": key, "from": ctx.caller, "to": to})


@export
def set_primary_name(name: str):
    key = require_owned_name(name)
    primary_names[ctx.caller] = {"name": key, "generation": generations[key]}
    PrimaryNameChangedEvent({"address": ctx.caller, "name": key})


# Changes the given records and keeps all others. Empty text removes a record.
@export
def set_records(name: str, records: dict):
    key = require_owned_name(name)
    current = get_records(key)
    for field, value in records.items():
        assert field != "" and field.strip(RECORD_KEY_CHARS) == "", "Invalid record key."
        if value == "":
            current.pop(field, None)
        else:
            current[field] = value
        RecordChangedEvent({"name": key, "key": field, "value": value})
    name_records[key, generations[key]] = current
