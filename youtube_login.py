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
    parser.add_argument("--no-browser", action="store_true", help="Print the link without opening a browser")
    options = parser.parse_args()
    output = Path("youtube-oauth.json")
    if output.exists():
        parser.exit(1, "youtube-oauth.json already exists. Move it to a secure place before replacing it.\n")
    flow = InstalledAppFlow.from_client_secrets_file(
        str(options.client_secrets), ["https://www.googleapis.com/auth/youtube.force-ssl"],
        autogenerate_code_verifier=True,
    )
    credentials = flow.run_local_server(
        host="127.0.0.1", port=0, open_browser=not options.no_browser,
        access_type="offline", prompt="consent", timeout_seconds=600,
    )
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
