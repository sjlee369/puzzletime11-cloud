# 퍼즐잠깐 · 디스코드 시안 승인과 YouTube 게시

GitHub Actions가 3D 도트 회전 착시와 Gemini 한국어 나레이션을 합쳐 세로형 시안을 제작합니다. 한국 시간 오후 4시쯤 Discord에 시안을 전송합니다. 승인 기한은 없습니다(시안 파일 보관 90일). 지정된 계정이 19:00 전에 **이 영상 승인**을 누르면 YouTube 쇼츠와 연결된 Instagram 릴스를 19:00에 공개하고, 그 뒤에 누르면 처리가 끝나는 대로 바로 공개합니다. 각 파일은 승인한 시안에 기록된 해시를 사용해 확인합니다. 공개가 확인되면 각 채널 계정으로 첫 댓글을 남깁니다.

> GitHub Actions와 Cloudflare Workers에서 실행하므로 연결을 끝낸 뒤에는 PC를 꺼도 됩니다. GitHub 실행 대기와 각 플랫폼의 영상 처리 시간에 따라 시안 발송과 실제 공개까지 시간이 걸릴 수 있습니다.

## 1. GitHub 비공개 저장소

새 비공개 저장소에 이 폴더의 **내용 전체**를 기본 브랜치에 올립니다. `.github/workflows`도 포함해야 합니다. 저장소의 **Settings → Secrets and variables → Actions**에 다음 값을 추가합니다.

| 구분 | 이름 | 값 |
| --- | --- | --- |
| Secret | `GEMINI_API_KEY` | Google AI Studio에서 발급한 Gemini API 키 |
| Secret | `DISCORD_BOT_TOKEN` | Discord Developer Portal의 봇 토큰 |
| Secret | `APPROVAL_SIGNING_KEY` | 비밀번호 관리자에서 만든 32바이트 이상 무작위 문자열. Cloudflare에도 같은 값을 등록 |
| Secret | `YOUTUBE_OAUTH_JSON` | 아래 YouTube 연결 절차에서 생성한 JSON 전체 |
| Variable | `DISCORD_CHANNEL_ID` | 시안을 받을 디스코드 채널의 숫자 ID |
| Variable | `DISCORD_APPROVER_ID` | 시안을 승인할 본인의 디스코드 숫자 사용자 ID |
| Variable | `PUZZLEJAM_SCHEDULE_ENABLED` | 연결과 수동 시안을 확인한 뒤 `1`로 설정 |
| Variable | `PUZZLEJAM_ALLOW_NO_MUSIC` | BGM 파일 없이 나레이션만 사용하려는 경우에만 `1` |
| Secret | `INSTAGRAM_ACCESS_TOKEN` | 퍼즐잠깐 계정 전용 Meta Business Integration System User 액세스 토큰 |
| Variable | `INSTAGRAM_ACCOUNT_ID` | `@puzzletime11` 프로페셔널 계정의 Instagram 숫자 ID |
| Variable | `PUZZLEJAM_INSTAGRAM_ENABLED` | Instagram 연결 검증 후 `1`로 설정 |

토큰과 OAuth JSON은 각 서비스의 Secrets 항목에 입력하세요. 저장소 파일이나 채팅 메시지에 넣으면 안 됩니다. `publish-log` 브랜치는 첫 게시 때 자동으로 생성됩니다. Actions 권한 정책에서 해당 워크플로의 `contents: write` 사용을 허용해야 합니다.

## 2. 디스코드 버튼 연결

1. [Discord Developer Portal](https://discord.com/developers/applications)에서 전용 앱을 만듭니다. **General Information**에서 Application ID와 Public Key를 확인합니다. **Bot**에서 토큰을 발급합니다. **Installation**에서 Guild Install을 사용하고 `bot` 스코프로 승인 채널이 있는 서버에 설치합니다. 봇에 해당 채널의 View Channel, Send Messages, Attach Files 권한을 부여합니다. 디스코드의 개발자 모드에서 채널 ID와 본인 사용자 ID를 복사할 수 있습니다.
2. GitHub의 **Settings → Developer settings → Personal access tokens → Fine-grained tokens**에서 이 비공개 저장소만 선택하고 **Contents: Read and write** 권한으로 토큰을 만듭니다. 이 토큰은 다음 단계의 Worker에만 등록합니다.
3. Cloudflare에서 Worker를 배포합니다. 명령줄을 쓰는 경우 이 폴더에서 아래 명령을 실행합니다. Cloudflare 대시보드에서 Worker를 만든 뒤 `discord/worker.mjs` 내용을 배포해도 됩니다.

   ```shell
   cd discord
   npx wrangler login
   npx wrangler deploy
   ```

4. Worker의 **Settings → Variables and Secrets**에 아래 값을 등록합니다. Worker를 다시 배포할 때 대시보드 설정을 유지하려면 `npx wrangler deploy --keep-vars`를 사용합니다.

   | 구분 | 값 |
   | --- | --- |
   | Secret | `GITHUB_DISPATCH_TOKEN`, `APPROVAL_SIGNING_KEY` |
   | Variable | `GITHUB_REPOSITORY` (`계정명/저장소명`), `DISCORD_PUBLIC_KEY`, `DISCORD_APPLICATION_ID`, `DISCORD_CHANNEL_ID`, `DISCORD_APPROVER_ID` |

5. Discord Developer Portal의 **General Information → Interactions Endpoint URL**에 `https://<Worker 주소>/interactions`를 등록합니다. 저장 시 디스코드가 서명된 확인 요청을 보내 Worker 연결을 검사합니다. 봇은 GitHub에서 시안을 보내고 Worker는 승인 버튼을 받습니다.

## 3. YouTube와 Gemini 연결

1. Google Cloud 프로젝트에서 **YouTube Data API v3**를 활성화하고 OAuth 동의 화면과 **Desktop app** 유형의 OAuth 클라이언트를 만든 다음 클라이언트 JSON을 내려받습니다. YouTube 브랜드 채널을 고를 때 개인 모드 클라이언트에서 `client_user_mismatch`가 발생하면 외부 유형의 앱을 사용합니다. 외부 앱이 테스트 모드이면 YouTube 권한의 refresh token이 7일 후 만료되므로 장기 연결에는 Google의 프로덕션 게시 및 인증 요건을 확인하세요.
2. 아래 명령은 처음 한 번 PC에서 실행합니다. 브라우저가 열리면 퍼즐잠깐 채널을 소유한 Google 계정으로 로그인하고 퍼즐잠깐 브랜드 채널을 선택합니다. 계정 선택 화면에는 이 채널의 예전 이름인 **프로플레이어 스토리**가 표시될 수 있습니다. 스크립트는 채널 ID를 확인한 뒤 `youtube-oauth.json`을 만듭니다. 해당 파일의 내용은 GitHub `YOUTUBE_OAUTH_JSON`에 저장하고 로컬 사본은 안전한 장소에 보관하세요.

   ```shell
   python -m pip install -r requirements.txt
   python youtube_login.py /path/to/downloaded-client.json
   ```

3. [Google AI Studio](https://aistudio.google.com/apikey)에서 Gemini API 키를 발급해 GitHub에 등록합니다. Actions의 **Verify Puzzlejam connections**에서 `youtube`를 선택하면 GitHub에서 로그인 갱신과 채널 ID를 확인합니다.
4. `soundtrack.py`가 한국 시간 날짜에 따라 Fake It Til You Fake It, Compy Jazz, Flutey Jazz를 돌려 씁니다. Kevin MacLeod가 FreePD에서 CC0로 공개한 곡이며, `assets/`에 반주 구간을 보관합니다. 곡명은 Discord 시안 알림에서 확인할 수 있습니다. YouTube 제목의 이모지 후보 모두에 `#shorts #착시 #신기한영상`을 붙입니다. [작곡가의 공개 기록](https://www.patreon.com/kmacleod/posts/public-domain-6826389) · [FreePD 음원 보관본](https://freepd.cn/music/misc)

`oauth-site/`에 OAuth 앱의 홈페이지와 개인정보처리방침이 있습니다. 두 페이지를 같은 호스트에 배포하고 Google Auth Platform의 브랜딩에 URL을 등록합니다. 도메인 소유권 확인이 요구되면 Google Search Console에서 프로젝트 소유자 계정으로 확인합니다. [Google 브랜딩 요구 사항](https://developers.google.com/identity/verification/authentication-verification)

### 편성표 (2026-12-25부터)

- 날짜별 내용은 [`playlist.py`](playlist.py)의 목록 순서로 정합니다. 회전 물체와 다른 착시(숨은 그림, 잔상, 찾기 퀴즈 등)를 섞고, 목록 안에서 같은 내용은 두 번 나오지 않습니다.
- 회전이 아닌 장면은 [`illusions.py`](illusions.py)가 그립니다. 새 편은 목록 **끝에** 추가하고 `python playlist.py`로 검사합니다. 이미 공개한 소재, 같은 제목, 이틀 연속 같은 종류, 겹치는 나레이션 시간을 걸러 냅니다.
- 새 소재가 7편 이하로 남으면 Discord 시안에 남은 편수를 적고, 다 떨어지면 예전 편을 다시 보냈다고 표시합니다.

### 회전 착시 연출 기준

YouTube의 [생각만으로 회전](https://www.youtube.com/results?search_query=%EC%83%9D%EA%B0%81%EB%A7%8C%EC%9C%BC%EB%A1%9C+%ED%9A%8C%EC%A0%84) 검색에서 중복을 뺀 결과 100개의 제목을 비교했습니다. 그중 12개의 화면을 확인했습니다. [의자](https://www.youtube.com/shorts/GjQzOeSIH4E)는 색을 입힌 좌판으로 형태가 빨리 읽히고, [찻잔](https://www.youtube.com/shorts/yAxrZIaCZAk)과 [큐브](https://www.youtube.com/shorts/Sca-Oc5Zci0)는 접시와 모서리처럼 찾기 쉬운 부분에 시선을 유도합니다. [풍선](https://www.youtube.com/shorts/riUOYBddYGk)처럼 아는 물체와 [점군](https://www.youtube.com/shorts/6P85yd7dL9M)처럼 추상적인 소재를 번갈아 활용할 수 있습니다.

- 첫 프레임부터 회전하는 물체와 짧은 질문을 보여줍니다. 물체에는 흰 점을 주로 쓰고, 포인트 색은 특징을 읽는 데 쓰입니다.
- 약 4초 뒤 물체에 붙은 금빛 점을 따라가도록 안내합니다. 다음 자막은 같은 점의 깊이를 반대로 상상하게 합니다. `앞으로`와 `뒤로`를 한 번씩 강조하고 자막은 물체 아래에 둡니다.
- 카메라 높이는 형체에 맞추고 회전축과 속도는 재생 중 고정합니다. 마지막 구독 또는 팔로우 안내가 사라진 뒤 첫 화면과 이어지도록 회전 주기를 맞춥니다.

## 4. 시안 확인과 매일 실행

**Verify Puzzlejam connections**에서 `discord`를 선택하면 시안 채널에 **연결 확인** 버튼을 보냅니다. 당일 해당 버튼을 누르면 Discord, Cloudflare, GitHub 순서로 검증한 뒤 그 채널에 결과를 알립니다. 이 작업에는 YouTube 인증과 배경음이 필요하지 않습니다.

1. 한국 시간 18:57 전에 Actions의 **Prepare and send Shorts preview → Run workflow**로 수동 시안을 보냅니다. 디스코드에서 첨부 MP4, 제목, 날짜를 확인합니다. 승인 버튼을 누르면 업로드를 시작합니다. 19:00부터 23:55 전까지는 `late_preview` 옵션으로 늦은 시안을 보내고, 승인 후 공개를 바로 시작할 수 있습니다.
2. Actions의 **Publish approved Shorts**와 디스코드의 공개 확인 메시지에서 결과를 확인합니다. 정상 공개 후 각 플랫폼에 댓글이 달립니다. 필요하면 **Check YouTube publication and add comment**를 당일 오후 7시 이후 수동으로 실행할 수 있습니다.
3. 매일 실행하려면 `PUZZLEJAM_SCHEDULE_ENABLED=1`을 설정합니다. 수동 시안을 여러 번 보내도 같은 날 영상은 한 건만 업로드합니다. 승인 이후 연결이 끊겨 게시 기록이 `uploading`에서 멈추면 YouTube Studio에서 해당 날짜 영상을 확인합니다. 상태가 불확실한 동안 중복 업로드는 막힙니다.

## 5. Instagram 릴스 연결

1. Meta 앱의 Instagram API with Unified Login에 `@puzzletime11` 프로페셔널 계정만 지정합니다. `instagram_basic`, `instagram_content_publish`, `instagram_manage_comments` 권한을 부여합니다. Meta가 발급한 토큰의 만료 설정은 앱 대시보드에서 확인합니다.
2. GitHub Secret에 `INSTAGRAM_ACCESS_TOKEN`, Variable에 `INSTAGRAM_ACCOUNT_ID`를 각각 등록합니다. **Publish and verify Instagram Reels → Run workflow → verify**를 실행해 계정과 게시 권한을 확인합니다.
3. 검증이 끝나면 `PUZZLEJAM_INSTAGRAM_ENABLED=1`을 추가합니다. 이후 승인한 새 시안의 릴스 파일을 Meta에 전송합니다. GitHub Actions가 오후 7시 이후 컨테이너를 발행하고, 공개 상태와 댓글을 확인해 Discord에 알립니다.
4. 릴스가 오후 7시 이후에도 처리 중이면 다음 실행에서 동일한 컨테이너를 확인합니다. 같은 날 공개된 영상에는 동일한 댓글을 한 번만 남깁니다. 공개 시각은 GitHub Actions 실행과 Meta의 영상 처리 시간에 따라 늦어질 수 있습니다.

[Meta 계정 인증](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/authentication) · [Meta 릴스 게시](https://developers.facebook.com/documentation/instagram-platform/content-publishing) · [음원 라이선스](https://creativecommons.org/publicdomain/zero/1.0/)

## 쇼츠공장 예약 공개

- `shorts_factory/episodes/YYYY-MM-DD/` 아래에 `1700`, `1900`, `2000`, `2100` 폴더(2026-12-10부터; 12-06~12-09는 `1300`·`1500`·`1700`·`1900`, 이전 편은 `0800`·`2100`)를 만들고 슬롯마다 `episode.json`, `images/`, 선택 `voice-fallback.wav`를 넣습니다. 날짜는 공개일입니다. 파일 규칙과 YouTube 메타데이터는 [쇼츠공장 제작 지침](shorts_factory/GUIDE.md)을 참고하세요.
- 기본 브랜치에 에피소드가 있으면 22:17 KST에 다음 날 슬롯별 시안을 만들고 Discord에 보냅니다. **Shorts Factory daily YouTube reviews**에서 공개일을 입력해 실행하거나 `shorts-factory-batch` dispatch로도 시작할 수 있습니다.
- 승인 마감은 12:50, 14:50, 16:50, 18:50 KST(2026-12-06부터)입니다. 마감 전에 누른 승인 작업이 공개 시각 이후 시작되면 바로 공개합니다. Worker는 공개 후 5분에 첫 댓글 확인을 요청합니다. 다시 확인하려면 **Shorts Factory first comments**를 실행합니다.
- `SHORTS_FACTORY_YOUTUBE_OAUTH_JSON`에는 쇼츠공장 계정의 `youtube_login.py` 출력 JSON을 등록합니다. 기본 확인 채널은 `UC9a0USI3s-RZU0vAHVZ1F0Q`입니다.

## 과학잠깐 로컬 스테이징과 공개

1. 노트북에서 Python 3.12로 `python -m pip install -r requirements.txt`를 실행합니다. `SCIENCE_YOUTUBE_OAUTH_FILE`에 과학잠깐 OAuth JSON 파일 경로를 지정합니다. 같은 계정 JSON을 Actions secret `SCIENCE_YOUTUBE_OAUTH_JSON`에 등록합니다. 기본 확인 채널은 `UCDoO01RJE5DUYbURT3YuTQQ`입니다.
2. 에피소드 폴더에 `main.mp4`, `shorts.mp4`, 선택 `thumb.jpg`, `meta.json`을 만듭니다. 메타데이터 키는 `main_title`, `main_description`, `shorts_title`, `shorts_description`, `comment`, `tags`(문자열 배열), `publish_date`(`YYYY-MM-DD`), 선택 `containsSyntheticMedia`(기본 `false`)입니다. 설명에 출처를 넣고, 첫 댓글은 주제에 대한 의견을 질문한 뒤 “댓글 남겨 주세요”로 끝냅니다.
3. `python science_local.py stage <에피소드폴더>`를 실행하면 비공개 영상 ID를 로컬 `staged.json`에 기록합니다. 같은 파일로 다시 실행하면 ID가 기록된 영상은 건너뜁니다. 쇼츠 설명에는 본편 주소가 붙습니다.
4. 시안을 전달하려면 운영 저장소에서 `main`을 체크아웃한 상태로 `python science_local.py stage <에피소드폴더> --push`를 실행합니다. 이 옵션은 `science-drafts/<공개일>/`의 8 MiB 이하 쇼츠 미리보기와 두 JSON 파일을 커밋·푸시하고 `science-preview` dispatch를 보냅니다. 원본 영상은 노트북에 남습니다. `origin`은 GitHub 저장소이며 Git Credential Manager에 저장소 dispatch 권한이 있는 HTTPS 자격 증명이 있어야 합니다.
5. 정기 시안은 15:53 KST에 시작해 16:00에 발송합니다. 15:50 전 시작한 dispatch는 15:53까지 최대 15분 기다리며, 더 이른 초안은 정기 실행이 처리합니다. 시안 날짜의 19:00 전에 승인하면 두 영상이 19:00에 예약 공개되고, 그 뒤 승인은 날짜가 지나도 즉시 공개합니다(2026-12-14부터, 승인 기한 없음·시안 보관 90일). 첫 댓글은 19:00·19:10 Worker 요청 또는 즉시 공개 직후에 확인합니다. **Science daily YouTube reviews**에서 `check_comments`를 선택하면 공개 확인과 첫 댓글을 다시 시도합니다.
6. `SCIENCE_INSTAGRAM_ENABLED=1`이면 같은 승인 아티팩트의 쇼츠 미리보기를 기존 `science_reels.py`로 공개 시각 이후 릴스 게시에 사용합니다. 과학잠깐 Instagram 연결 검증과 토큰 설정을 마친 뒤 활성화하세요.

## 공식 문서

- [GitHub Actions 이벤트](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows) · [저장소 dispatch API](https://docs.github.com/en/rest/repos/repos#create-a-repository-dispatch-event)
- [Discord 상호작용 수신 및 응답](https://docs.discord.com/developers/interactions/receiving-and-responding) · [Cloudflare Worker 환경 변수](https://developers.cloudflare.com/workers/configuration/environment-variables/)
- [YouTube 업로드 API](https://developers.google.com/youtube/v3/docs/videos/insert) · [공개 예약 상태](https://developers.google.com/youtube/v3/docs/videos#status.publishAt) · [댓글 게시 API](https://developers.google.com/youtube/v3/docs/commentThreads/insert)
- [Google OAuth 토큰 만료](https://developers.google.com/identity/protocols/oauth2#expiration) · [Gemini 음성 생성](https://ai.google.dev/gemini-api/docs/speech-generation)
