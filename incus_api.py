from utils import get_client


def get_instances():
    return get_client().request("GET", "/1.0/instances?recursion=2")
