import getpass
import os
import time

from dotenv import load_dotenv

load_dotenv(".env", override=True)

import httpx
from fastapi.security import HTTPAuthorizationCredentials

import auth
import db

url = os.environ["SUPABASE_URL"].rstrip("/")
key = os.environ["SUPABASE_PUBLISHABLE_KEY"]


def step(name, fn):
    t = time.time()
    try:
        out = fn()
        print(f"OK   {name}: {time.time() - t:.1f}s")
        return out
    except Exception as exc:
        print(f"FAIL {name}: {time.time() - t:.1f}s -> {type(exc).__name__}: {exc}")
        return None


email = input("Email: ")
password = getpass.getpass("Password: ")
body = {"email": email, "password": password}
token = step("sign in", lambda: httpx.post(f"{url}/auth/v1/token?grant_type=password",
             headers={"apikey": key}, json=body, timeout=15).json()["access_token"])
step("verify token (backend check)", lambda: auth.get_current_user(
    HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)))
conv = step("create conversation", lambda: db.create_conversation(token, "diagnostic"))
if conv:
    step("save exchange", lambda: db.save_exchange(token, conv["id"], "q", "a", {}))
    step("list conversations", lambda: db.list_conversations(token))
    step("delete conversation", lambda: db.delete_conversation(token, conv["id"]))
