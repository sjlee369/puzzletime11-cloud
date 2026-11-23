"""Run once on the owner's computer to authorize the 퍼즐잠깐 channel."""

from argparse import ArgumentParser
import json
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from pipeline import TARGET_CHANNEL


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("client_secrets", type=Path, help="Downloaded Desktop OAuth client JSON")
    source = parser.parse_args().client_secrets
    output = Path("youtube-oauth.json")
    if output.exists():
        parser.exit(1, "youtube-oauth.json already exists. Move it to a secure place before replacing it.\n")
    flow = InstalledAppFlow.from_client_secrets_file(str(source), ["https://www.googleapis.com/auth/youtube.force-ssl"])
    credentials = flow.run_local_server(host="127.0.0.1", port=0, access_type="offline", prompt="consent")
    service = build("youtube", "v3", credentials=credentials, cache_discovery=False)
    channels = service.channels().list(part="id", mine=True).execute().get("items", [])
    if TARGET_CHANNEL not in {channel["id"] for channel in channels} or not credentials.refresh_token:
        parser.exit(1, "Select the 퍼즐잠깐 YouTube channel and grant offline access. No credentials were saved.\n")
    info = json.loads(credentials.to_json())
    info.pop("token", None)
    info.pop("expiry", None)
    with output.open("x", encoding="utf-8") as stream:
        json.dump(info, stream, separators=(",", ":"))
    print("Verified 퍼즐잠깐. Save the contents of youtube-oauth.json as the GitHub secret YOUTUBE_OAUTH_JSON.")


if __name__ == "__main__":
    main()
