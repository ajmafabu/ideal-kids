"""
IDEAL KIDS – one-time YouTube login.

Run on your PC (in C:\\Users\\welcome\\ideal-kids-autobot):
    python get_token.py

It prints a long link. Copy it, open it in your INCOGNITO window
(logged in as idealkidstamil@gmail.com), and allow access.
It then saves token.json and checks that the channel is Ideal Kids Tamil.
Never upload token.json or client_secret.json to GitHub.
"""
import json
import os
import sys

from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]
EXPECTED_CHANNEL_ID = "UCkQQo4LBRH5jSY0jPo23hnA"   # Ideal Kids Tamil
CLIENT_FILE = "client_secret.json"
TOKEN_FILE = "token.json"


def main():
    if not os.path.exists(CLIENT_FILE):
        print(f"ERROR: {CLIENT_FILE} not found in this folder.")
        print("Put the downloaded OAuth JSON here and rename it to client_secret.json")
        sys.exit(1)

    flow = InstalledAppFlow.from_client_secrets_file(CLIENT_FILE, SCOPES)
    print("\n=== IDEAL KIDS login ===")
    print("1. A link will appear below.")
    print("2. Copy it and open it in your INCOGNITO window (idealkidstamil@gmail.com).")
    print("3. Choose the Ideal Kids account, then 'Advanced' -> 'Go to Ideal Kids Autobot', then Allow.\n")
    creds = flow.run_local_server(
        port=0,
        open_browser=False,
        access_type="offline",
        prompt="consent",
        authorization_prompt_message="Open this link in Incognito:\n\n{url}\n",
        success_message="Login done! You can close this tab and go back to the black window.",
    )

    with open(TOKEN_FILE, "w", encoding="utf-8") as f:
        f.write(creds.to_json())

    # Check which channel we logged into
    yt = build("youtube", "v3", credentials=creds)
    res = yt.channels().list(part="snippet", mine=True).execute()
    items = res.get("items", [])
    if not items:
        print("\nWARNING: this Google account has no YouTube channel.")
        sys.exit(1)

    ch = items[0]
    name, cid = ch["snippet"]["title"], ch["id"]
    print(f"\nLogged in to channel: {name}  ({cid})")

    if cid != EXPECTED_CHANNEL_ID:
        os.remove(TOKEN_FILE)
        print("\nWRONG CHANNEL! token.json deleted.")
        print("Run again and choose the idealkidstamil@gmail.com account.")
        sys.exit(1)

    if not json.loads(creds.to_json()).get("refresh_token"):
        print("\nWARNING: no refresh_token saved. Run again (it must ask for consent).")
        sys.exit(1)

    print("\nSUCCESS: token.json saved for Ideal Kids Tamil.")
    print("Keep token.json private. Never upload it to GitHub.")


if __name__ == "__main__":
    main()
