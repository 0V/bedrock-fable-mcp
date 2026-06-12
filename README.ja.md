# bedrock-fable-mcp

> English: [README.md](./README.md)

Amazon Bedrock 上の **Claude Fable 5** を、コマンドラインや任意の MCP クライアント（Kiro / Claude Desktop など）から呼び出すツール。Fable 5 は高い推論能力を持つモデルで、コード/設計レビュー、レッドチーム、難所のデバッグ、反証探しの「第二の分析役」として使える。

## ⚠️ データの扱い（最初に必読）

Fable 5 は Bedrock のデータ保持モード `provider_data_share` が必須で、このモードでは入力・出力（Fable の安全分類器がクエリを拒否すると Opus 4.8 にフォールバックし、その応答も含まれます）が最大30日間保持され、モデルプロバイダ（Anthropic）に共有されます。default モードのモデルがデータを自アカウント内に保持するのとは異なり、AWS の境界内には留まりません（出典: [AWS Bedrock — Data retention](https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html)）。

**公開／合成データのみ使用。機密データは絶対に投入しない**（PII・専有ソースコード・シークレット・生ログ・アカウントID/ARN は不可）。

📄 **有効化手順と注意点の詳細: [DATA_RETENTION.ja.md](./DATA_RETENTION.ja.md)。**

## 必要環境

- Python 3.10+ と `boto3`（`pip install -r requirements.txt`）。
- Fable 5 のモデルアクセスが有効なアカウントの AWS クレデンシャル（Fable inference profile に対する `bedrock:InvokeModel` 権限）。
- MCP サーバを使う場合は `mcp`（`pip install mcp`）。

## 設定（環境変数）

| 変数 | 既定値 | 意味 |
|------|--------|------|
| `FABLE_AWS_PROFILE` | （標準クレデンシャルチェーン） | 使用する AWS プロファイル |
| `FABLE_AWS_REGION`  | **(必須)** | Fable が有効なリージョン（例: `us-west-2`） |
| `FABLE_MODEL_ID`    | `us.anthropic.claude-fable-5` | inference profile / model id |
| `FABLE_PRICE_IN` / `FABLE_PRICE_OUT` | （無効） | 100万トークンあたりの入力/出力 USD。両方設定すると footer に概算コストも表示 |

> **`FABLE_AWS_REGION` は `FABLE_MODEL_ID` のジオと揃えてください。** 既定の `us.anthropic.claude-fable-5` は US のクロスリージョン推論プロファイルなので、リージョンも US（例: `us-west-2`）にします。`us.` プロファイルを US 以外のソースリージョンから呼ぶと失敗します。EU/APAC で使うなら、モデル ID を `eu.` / `apac.` 接頭辞のものに変え、リージョンもそのジオに合わせます。両方を一緒に変えてください。

## アカウントで Fable を有効化（初回のみ）

Fable 5 はアカウントのデータ保持モードが `provider_data_share` のときだけ動作します。モードが `none` や `default` の場合、モデルは unavailable として扱われ呼び出しがブロックされます（出典: [AWS Bedrock — Data retention](https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html)）。

```bash
python3 set_data_retention.py get                     # 現在のモード確認
python3 set_data_retention.py set provider_data_share # Fable/Mythos を有効化
# 後で戻す:
python3 set_data_retention.py set default
```

`set` はアカウント全体のプライバシー設定を変えるため確認を求めます。`--yes` でプロンプトを省略できます（非対話シェルでは `--yes` が無いと実行を拒否します）。

`provider_data_share` はアカウント単位の設定ですが、実際に共有するのはそれを必須とするモデル（Fable 5 / Mythos 5）だけで、default モードのモデルはアカウントがこのモードでもデータを AWS 内に保持します（出典: [AWS Bedrock — Data retention](https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html)）。検証が終わったら戻してください。専用／サンドボックスアカウントを推奨します。

## 使い方

### CLI

```bash
python3 fable_call.py "プロンプト"
python3 fable_call.py --system "簡潔なレビュアー" --max-tokens 6000 "プロンプト"
echo "長いプロンプト" | python3 fable_call.py -
```

`--max-tokens` の既定は 4096 です。推論が重いタスクでは `>= 6000` にしてください（後述のコツ参照）。

### MCP クライアント（汎用）

`fable_mcp.py` を stdio MCP サーバとして登録します:

```json
{
  "mcpServers": {
    "fable": {
      "command": "python3",
      "args": ["/abs/path/to/bedrock-fable-mcp/fable_mcp.py"],
      "env": { "FABLE_AWS_PROFILE": "your-profile", "FABLE_AWS_REGION": "us-west-2" }
    }
  }
}
```

公開ツールは1つ: `fable_generate(prompt, system="", max_tokens=4096, cache=False)`。

### Kiro（IDE / CLI）

```bash
cp -r bedrock-fable-mcp ~/.kiro/skills/fable
cd ~/.kiro/skills/fable && ./install-kiro.sh [aws-profile]
```
`install-kiro.sh` が `~/.kiro/settings/mcp.json` に MCP サーバを登録します。`SKILL.md` は Kiro のスキルマニフェストです。呼び出しごとに承認を求められます（Anthropic にデータが渡るため自動承認しない設定）。

## トークン・コスト節約

Bedrock は入力・出力トークン単位で課金され、Bedrock 上の Anthropic モデルは出力トークン単価が入力単価の数倍に設定されているため、Fable のような推論モデルでは出力が支配的なコストになります（出典: [Amazon Bedrock の料金](https://aws.amazon.com/bedrock/pricing/)）。次のいくつかの工夫で支出を大きく削れます:

- **簡潔な出力を指示する。** 形式と長さを指定（箇条書き、結論1行など）。推論は内部で行われるので、読まない長文の生成代を払わずに済みます。
- **ファイル全体でなく抜粋を送る。** 入力は出力より安いが積み上がる。関係する箇所だけ。
- **繰り返し呼ぶならプロンプトキャッシュ。** `--cache`（CLI）/ `cache=true`（ツール）で system プロンプトをキャッシュ。同じ system テキストをキャッシュ TTL 内で再利用する繰り返し呼び出しは安いキャッシュ読みレートで課金され、初回はわずかなキャッシュ書き込み割増がかかります（出典: [Amazon Bedrock プロンプトキャッシュ](https://docs.aws.amazon.com/bedrock/latest/userguide/prompt-caching.html)）。効果があるのは system プロンプトがあるときだけで、`--cache` を `--system` 無しで使うと no-op です。単発呼び出しでも効果なし。
- **`max_tokens` を適正化。** 課金は実生成トークンであり上限値ではないので高めでOK。ただし推論が途中で切れない程度に（空応答 / `stop=max_tokens` は1回分丸ごと無駄）。
- **Fable は難所の推論専用に。** 単純抽出・定型文は安いモデルへ。

**コスト可視化:** 毎回フッターに 入力/出力/キャッシュ別トークン数が出ます。`FABLE_PRICE_IN` / `FABLE_PRICE_OUT`（100万トークンあたり USD、[Bedrock 料金ページ](https://aws.amazon.com/bedrock/pricing/) 参照）を設定すると1回あたりの概算 USD も表示されます。価格は同梱しません（変動するため）。

```bash
# 繰り返し呼び出しで再利用する system プロンプトをキャッシュ（--system 必須）:
FABLE_PRICE_IN=10 FABLE_PRICE_OUT=50 python3 fable_call.py \
  --system "あなたは簡潔なコードレビュアー。" --cache "スニペットAをレビュー"
# 初回はキャッシュを書き込む（フッターは cached_write>0 / cached_read=0）。
# 同じ --system での後続呼び出しが安いキャッシュ読みで課金され、その呼び出しの
# フッターは次のようになる:
# [fable-5 stop=end_turn in=320 out=180 cached_read=140 cached_write=0 latency=2100ms est=$0.0093]
```

## コツ

- 推論タスクは `max_tokens >= 6000`。Fable は内部推論が出力トークンを消費するため、低すぎると推論途中で打ち切られ空応答／`stop=max_tokens` になる（観察された挙動であり、文書化された制限ではありません）。
- 1リクエスト1タスク。「何を達成するか／制約／判断基準」を書き、解き方は任せる。
- **Fable の出力は鵜呑みにせず判定する**。学習データが新しいサービスより古い場合があり、新機能について自信満々に誤った「事実」を述べることがある。

## なぜ MCP か（Skill ではなく）

*（事実ではなく設計判断の説明です。）* このツールの本質は「Fable 5 にプロンプトを送って補完を返す」という単一のランタイム操作です。**読んで学ぶ手順**ではなく**呼ぶ能力**なので、Skill ではなく MCP ツールに対応します。

- **型付きのツール呼び出し**。`fable_generate(prompt, system, max_tokens, cache)` の構造化引数＋戻り値は MCP のツール契約そのもの。スキーマが仕様書で、段階的開示は不要。
- **移植性**。MCP サーバなら任意の MCP クライアント（Claude Desktop / Kiro / Cline …）で同一動作。Skill 化はエージェント固有（例: Kiro）。
- **実行経路が綺麗**。Skill 主体だと「SKILL.md を読む → CLI をシェル実行」となり、プロンプトのエスケープ・stdout パース・場当たり的な認証処理が増えるだけで能力は増えない。
- **設定はサーバ側に集約**。region・model id・認証はサーバ設定であり、モデルが毎回渡す引数ではない。

Skill にも役割はあります。「いつ第二分析役に上げるか」「レッドチームのプロンプトの組み方」といった*使い方の判断*を、この MCP サーバを**参照する**薄いガイド層として持つ形です（= 同梱の `SKILL.md`）。よって MCP ファースト＋Skill は任意の上載せ層、という整理で、名前も `bedrock-fable-mcp` としています。

## ライセンス

MIT。[LICENSE](./LICENSE) を参照。
