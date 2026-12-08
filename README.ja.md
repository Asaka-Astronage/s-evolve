# S-EVOLVE

[English](./README.md) | 日本語 (Japanese)

**S-EVOLVE** は、Apple Silicon（例：Mac Studio M5 Max 128 GB 上の DeepSeek-V4.1-Flash）で動くローカル LLM に、**決定論的な CPU / Lean 4 検証器・Markdown 数値表の自動監査・テンプレート固定の FunSearch 型探索**を組み合わせる、外部依存ゼロ（Python 標準ライブラリのみ）の軽量研究ハーネスです。

ローカル LLM の生出力や未検証の圧縮記憶をそのまま信用せず、「生成」と「採択」の間に厳格な決定論的フィルタを挟む設計になっています。

## 主な機能

1. **決定論的検証器（`s_evolve/verifier.py`）**：Python 隔離実行ヘルパ（`python -I`）および `sorry` / `admit` / `axiom` / `native_decide` を自動拒否する Lean 4 + Mathlib 検証器。（※`python -I` は起動環境・`sys.path` の隔離のみであり OS レベルのファイル/ネットワーク遮断ではありません。信頼できない候補コードは OS サンドボックス内で実行し、`bench_capset.py` のように親プロセス側で構造化出力を採点してください）
2. **LLM 呼び出しゼロの Lean 4 プリパス（`s_evolve/lean_prepass.py`）**：CPU 側で `exact?` → `grind` を先に実行。Lean 4.37+ の複数行 `Try this:` をパースし、証明本文中の `have ... := by` を壊さず定理宣言のみ固定して再検証します。
3. **Markdown 数値表の自動監査（`s_evolve/table_audit.py`）**：科学記法（`1e-3`）・分数（`31/240`）・`\|` エスケープに対応したセル全体パーサ。欠測・ゼロ分母・曖昧列・範囲外をすべて行番号付きで報告し、不整合または未検証行があれば必ず `ok=False` を返します。
4. **テンプレート固定 FunSearch（`s_evolve/bench_capset.py`, `s_evolve/pfr_funsearch.py`）**：群演算や構成ロジックを CPU 側に固定し、ローカル LLM には短い優先度/生成関数のみを書かせ、親プロセス側で決定論的に採点します。
5. **条件付きドメイン分離バンク＆案 C 実証人索引（`s_evolve/bank.py`）**：`condition`（適用条件）付きの JSONL 補題・反例ストアに加え、`version`・`supersedes`・`evidence_type`・`artifact_hash`・`replay_cmd` 付きの実証人索引（独立再生 7/7 PASS）。自動コミットは既定 OFF。
6. **常駐 Lean 4.37 REPL＋8B QLoRA＆全材料エスカレーション（`s_evolve/lean_escalation.py`）**：Mathlib 一度読み込みの常駐 Lean 4.37 REPL＋4-bit MLX 8B タクティクエンジンに、非リーク全定義・先行補題渡し＋REPL エラー修復＋再帰 `sorry` 確定を組み合わせた 3 段証明パイプライン。

## 実測結果（Mac Studio M5 Max 128 GB・2026年12月）

ローカル推論：`DeepSeek-V4.1-Flash-1017`（`mlx-serve v26.12.1`・2.81 bpw EXL3・`--kv-quant 8` は 64K 枠・固定入力・温度 0・1,500 生成トークンで出力ハッシュ先頭 8 桁 `027530e4` 一致を確認・MTP depth 3・専用常駐シードでホールドアウト SSD ミス `-4.05%`）。純デコード **43〜52 tok/s**、プレフィル込みの短い研究往復 **37〜44 tok/s**。

| モジュール / 実験 | ベースライン | S-EVOLVE | 実測のポイント（正確な範囲） |
|---|---|---|---|
| **Cap Set $\mathbb{F}_3^6$、探索予算180秒（3 seed）** | CPU 局所探索のみ（約2.3万評価/seed）：中央値 **`82`** / 最大 **`82`** *(5D×$\{0,1\}$ = `90`、理論最大 `112`)* | 非同期 CPU ＋ バッチ FunSearch（5関数/call）：**中央値 `96`（+14）/ 最大 `112`（理論最大到達！）** | 各 seed の最大は順に96点（貪欲法）、84点（並行CPU探索）、112点（局所探索後）。[112点の座標・独立検算・各試行の結果](data/capset_benchmark.md) |
| **Lean 4 12問ベンチ**（`lean4:v4.37.0-rc1`） | 4 / 12（1-shot） | **9 / 12**（+5問） | `exact?` プリパス 7 問（**LLM ゼロ**・各 2.7〜5.9 秒）＋ 1-shot 既達 2 問。修正ループの追加成功は 0 |
| **Markdown 数値表監査**（`table_audit.py`） | 目視確認 | 未知研究タスク 8 問中 5 チェックで**警報 3 件** | PFR 第 6 回の 253 行照合は別スクリプトで食い違い 0 を確認 |
| **$\zeta(7)$ 配置探索 FunSearch**（実研究） | `+30.85`（人手 P2, $z=6$）/ `+28.37`（乱択 600 点） | **`+11.47`**（第3世代・累計 600+0+600 評価・69〜81 秒/世代） | 指定範囲 `z=0..12`（乱択上位 `z=4` 提示済み）内で $z=0$ を発見。最良点の対数行列式の和が独立 80 桁和と 10 桁一致。Fauzan 超えは 0 件 |
| **Integer PFR $\mathbb{Z}/59\mathbb{Z}$ FunSearch** | `0.6262`（ベースライン $\eta_{\mathrm{thr}}$） | **`0.2719`**（第1世代・45.4 秒） | 別の第 6 回走行では出発値 `0.27240`＋CPU 磨きで既報 Gauss 族付近の `0.25757` に到達 |
| **（オプション）動的メモリ PoC**（`MemT-1.0-Nano` 4-bit MLX） | `memory=off`: 日常 0/3・研究 0/12 | 日常 **3/3**・20 ターン **11/12** / 研究ストレス **厳密 2/12**（人手意味判定 6/12） | Peak 21.2 GB・4.5 秒書き込み。**別ターン間の数値混線を確認**（`0.25757`＋`4.05%` → `4.0575`、`24.5` → `24.57`） |

## 正直な限界と実地試験から得た教訓

- **未解決問題の証明ではない**：$\zeta(7)$（Fauzan 超え 0 件、$z=0$ は 2 進の得を失う）も PFR も新定理の証明には至っていません。価値は API コストゼロの高速探索・自動検算・素早い損切りにあります。
- **圧縮記憶単体では数値・数式が混線する**：`MemT-1.0-Nano` の実研究試験（`0.25757`＋`4.05%` → `4.0575`）および外部 PHOTON 実装（`Altena-Works/Lux` v0.5：圧縮のみ `0.0%` vs 動的 Raw 復元 `88.8%`）の双方が、厳密な数値・条件は必ず一次原文（ID・条件・版・ハッシュ）と照合すべきことを示しています。
- **評価器 I/F の固定が打率を決める**：群演算を CPU 側に固定した Cap Set $\mathbb{F}_3^6$ は 15/15 エラーゼロだった一方、高次元有限群（$F_3^n, F_5^n$）の添字処理まで書かせた PFR 第 6 回ではタイムアウトと添字バグで空振りしました。

## クイックスタート

コア機能は **Python 3.10+ の標準ライブラリのみ**で動作します（`dependencies = []`）：

```bash
git clone https://github.com/Asaka-Astronage/s-evolve.git
cd s-evolve

# 1. 依存ゼロの CPU 単体テスト（7/7）を実行
python3 -m unittest discover -s tests -v

# 2. Cap Set F_3^6 の 96 点集合（4行純greedy）を LLM なしで独立検算（全 142,880 組を総当たり検証）
python3 s_evolve/verify_capset_96.py

# 既知の最大値を達成する112点を再構成し、全227,920組を検査する。
python3 s_evolve/verify_capset_112.py --replay

# 3. Cap Set F_3^6 の CPU ベースライン実行（ローカル LLM サーバーがあれば --baseline-only を外して実行）
python3 s_evolve/bench_capset.py --n 6 --baseline-only
```

## 公開数学研究データセット（`data/`）

実験に使用した知識バンクのうち、**数学研究データのみ**（金融・トレード関連は完全に除外）を同梱しています：
- `data/math_verified_lemmas.jsonl`（**59 件**）：Integer PFR・$\zeta(7)$・Frankl・Erdős–Turán に関する検証済み補題・帰着・数値確認。
- `data/math_counterexamples.jsonl`（**114 件**）：棄却された予想・誤り・墓場（dead-end）の記録。

## ライセンス

本リポジトリの `s_evolve` コアコードは **MIT ライセンス**（`LICENSE`）で公開しています。
`scripts/` 内のオプション外部バックエンド連携スクリプト（`tak633b/memt-mlx` を参照する `setup_memt_poc.example.sh` 等）は参照先プロジェクトのライセンス（PolyForm Noncommercial 等）に従い、MIT コアには同梱していません。
