# Zoom クラウド録画 View Count 取得

Zoom API と連携し、クラウド録画の **再生回数（views）** と **ダウンロード回数（downloads）** を取得して CSV / Excel に出力するツールです。

既存プロジェクト [Zoom-to-Vimeo](https://github.com/Kosoko-Hidefumi/Zoom-to-Vimeo) の認証・設定パターンを踏襲しています。

## プロジェクト構成（案）

```
View_count/
├── main.py                      # ランチャー（python main.py auth など）
├── README.md
├── .gitignore
├── output/                      # 出力 CSV / Excel（git 除外）
└── zoom_view_count/             # アプリ本体
    ├── __init__.py
    ├── config.py                # 設定・.env 読み込み
    ├── auth.py                  # Server-to-Server OAuth 認証
    ├── zoom_client.py           # 録画一覧・Analytics API 呼び出し
    ├── analytics.py             # 再生/ダウンロード集計
    ├── exporter.py              # CSV / Excel 出力
    ├── main.py                  # CLI 本体
    ├── requirements.txt
    └── .env.example
```

## Zoom API について（重要）

| 用途 | エンドポイント | 備考 |
|------|----------------|------|
| 録画一覧 | `GET /users/{userId}/recordings` | トピック・開始日時・play_url など |
| 特定ミーティングの録画 | `GET /meetings/{meetingId}/recordings` | meetingId は数値 ID または UUID |
| **再生/ダウンロード回数（集計）** | `GET /meetings/{meetingId}/recordings/analytics_summary` | `views_total_count`, `downloads_total_count` |
| 視聴者詳細 | `GET /meetings/{meetingId}/recordings/analytics_details` | 氏名・メール・視聴時間など |

録画一覧 API のレスポンスには `play_count` フィールドは含まれません。再生/ダウンロード回数は **analytics_summary** を使い、日次データを合算して総数を出します。

### 必要な Scopes（Server-to-Server OAuth）

既存のダウンロード用スコープに加え、Analytics 用を追加してください。

- `cloud_recording:read:list_user_recordings:admin`
- `cloud_recording:read:list_recording_files:admin`
- `cloud_recording:read:recording_analytics_summary:admin`
- （詳細まで取る場合）`cloud_recording:read:recording_analytics_details:admin`

## セットアップ

```powershell
cd d:\code4biz\View_count\zoom_view_count
pip install -r requirements.txt
copy .env.example .env
# .env に ZOOM_ACCOUNT_ID / ZOOM_CLIENT_ID / ZOOM_CLIENT_SECRET を記入
```

## 使い方

```powershell
cd d:\code4biz\View_count

# 認証テスト
python main.py auth

# 期間指定で取得（CSV 出力）
# PowerShell では --from が解釈されることがあるため、= 形式を推奨
python main.py fetch --from=2025-05-01 --to=2025-05-31

# Excel 出力
python main.py fetch --from 2025-05-01 --to 2025-05-31 --format xlsx

# 特定ミーティングのみ
python main.py fetch --meeting-id 6840331990

# 一覧表示のみ（ファイル出力なし）
python main.py fetch --from 2025-05-01 --to 2025-05-31 --dry-run

# 録画メタデータのみ（Analytics スコープ未設定時）
python main.py fetch --from 2025-05-01 --to 2025-05-31 --no-analytics
```

`zoom_view_count` 直下からも実行できます:

```powershell
cd d:\code4biz\View_count\zoom_view_count
python main.py --from 2025-05-01 --to 2025-05-31
```

## 初期実装ステップ（ロードマップ）

| Step | 内容 | 状態 |
|------|------|------|
| 1 | プロジェクト構成・`.env.example`・`auth.py` | ✅ 完了 |
| 2 | `zoom_client.py` — 期間指定で録画一覧取得 | ✅ 完了 |
| 3 | `analytics.py` — 各ミーティングの analytics_summary 集計 | ✅ 完了 |
| 4 | `exporter.py` — pandas で CSV / Excel 出力 | ✅ 完了 |
| 5 | `main.py` CLI — `--from` / `--to` / `--meeting-id` | ✅ 完了 |
| 6 | （任意）簡易 Web UI | 未着手 |

### Step 2 以降の出力イメージ

| ミーティングID | トピック | 開催日 | 再生回数 | ダウンロード回数 | 試聴URL |
|----------------|----------|--------|----------|------------------|---------|

## 環境変数

`zoom_view_count/.env.example` を参照してください。
