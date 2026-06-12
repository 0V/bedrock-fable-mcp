# データ保持と Anthropic への共有

> English: [DATA_RETENTION.md](./DATA_RETENTION.md)

**Fable 5 を有効化・使用する前に、必ずこのドキュメントに目を通してください。** データがどう保持され、Anthropic にどう共有されるかをまとめています。

以下の事実記述はすべて AWS Bedrock ユーザーガイド（データ保持）が出典です: <https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html>。

## 要点

Bedrock 上の Claude Fable 5（および Mythos 5）は、アカウント/プロジェクトのデータ保持モード `provider_data_share` を必須とします。このモードでは入力（プロンプト＋system）とモデル出力が最大30日間保持され、モデルプロバイダ（Anthropic）に共有されます。AWS の境界内には留まりません。通常のモデルに適用される default の挙動とは逆です。

→ **公開／合成データのみ。機密データは絶対に投入しない。**

## 何が保持・共有されるか

- リクエスト（プロンプト＋system）とモデル出力。
- Fable の安全分類器が拒否したときの Opus 4.8 **安全フォールバック応答**も、同じ Fable のやり取りの一部として共有される。
- 保持期間: **最大30日**、その後自動削除。
- 共有先: モデルプロバイダ（Anthropic）。プロバイダ側の悪用検知（リクエスト横断の可視性が必要）のため。

## 保持モード（Bedrock）

| モード | 挙動 |
|--------|------|
| `default` | AWS が安全目的で保持することがある。**プロバイダには渡らない。** |
| `provider_data_share` | 保持し、**プロバイダに共有**。Fable 5 / Mythos 5 が要求。 |
| `none` | ゼロ保持。永続保存もプロバイダ共有もしない。 |
| `inherit` | 上位スコープに委譲（プロジェクト→アカウント→モデル既定）。新規アカウント既定。 |

実効モード = （プロジェクト→アカウント→モデル既定）で最初に `inherit` でない値。実効が `none` / `default` の場合、**Fable 5 は `status: unavailable` で呼び出し不可**（許可されるのは `provider_data_share` のみ）。

## 有効化（初回のみ）

```bash
python3 set_data_retention.py get                      # 現在のモード確認
python3 set_data_retention.py set provider_data_share  # Fable/Mythos を有効化（アカウント単位）
python3 set_data_retention.py set default              # 終了後に戻す（Fableは再び不可）
```

`set_data_retention.py` は Bedrock コントロールプレーンの `/data-retention` を SigV4 署名で叩く（読み取りは `get`＝GET、設定は `set`＝PUT。`aws bedrock` CLI に該当コマンドが無いため）。`FABLE_AWS_PROFILE` / `FABLE_AWS_REGION` を尊重。`set` はこのアカウント全体設定を変える前に確認を求める。`--yes` で省略可（非対話実行では必須で、無いと拒否する）。

## 影響範囲（blast radius）

- アカウント単位の `provider_data_share` は**アカウント全体**に効く。ただし実際に共有するのは共有必須モデル（Fable 5 / Mythos 5）だけで、通常の default モデル（Opus 4.8 等）はアカウントが share モードでもデータを AWS 内に保持する。
- 戻すのは手動 → 気づかず share モードのまま放置されうる。**専用／サンドボックスアカウント**を推奨し、検証期間後は `default` に戻す。
- **プロジェクト単位**でモードを設定し、共有を特定プロジェクトに限定することも可能（AWS doc 参照）。

## ゼロ保持（ZDR）

Fable 5 / Mythos 5 は既定で ZDR（`none`）不可。厳格なゼロ保持要件がある場合は AWS アカウントチームに相談（ZDR はアカウント／モデル単位でプロバイダと調整して評価）。そうでなければ default モデル（Opus 4.8 等）に留まれば ZDR／非共有を維持できる。

## ロックダウン（任意のガバナンス）

IAM で保持モードを強制・制限できる（AWS doc の「Enforcing retention policy with IAM」節を参照）。例: 予期しない `provider_data_share` への切替を防ぐ、特定アカウントでのみ許可する、など。

## 送信前チェックリスト（全項目 YES のときだけ送る）

- PII なし・顧客識別子なし。
- NDA／専有ソースコードなし。
- シークレット／トークン／資格情報なし。
- 生ログなし・アカウントID／ARN なし。
- 迷ったら**送らない**。
