I = importlib

REQUIRED_INTERFACE = [
    I.Func("resolve", args=("name",)),
    I.Func("primary_name", args=("address",)),
    I.Func("owner_of", args=("name",)),
    I.Func("expiry_of", args=("name",)),
    I.Func("get_records", args=("name",)),
]


@export
def is_XSC006(contract: str):
    return I.enforce_interface(I.import_module(contract), REQUIRED_INTERFACE)
