# ライセンスと利用規約

このリポジトリは**コード**と**データ**で条件が違います。データはさらに出典ごとに
条件が違い、一部は再配布時の義務（出典の明示・同一条件での提供）を伴います。
配布物を作る前にこのファイルを読んでください。

公開サイト: https://osk-haru.github.io/OSM-disaster-sheaf/

---

## 1. コード

| 対象 | ライセンス |
|---|---|
| このリポジトリで書いたソース（`app/web/core`, `app/web/ui`, `app/web/i18n`, `app/build`, `poc` など） | MIT（[LICENSE](LICENSE)） |

画面の訳文（`app/web/i18n/`）もこのリポジトリで書いたものなので MIT です。
ただし避難場所の名称・住所は翻訳せず国土地理院のデータのまま表示しており、§3 の条件が及びます。

## 2. 同梱ライブラリ

| 対象 | 版 | ライセンス | 全文 |
|---|---|---|---|
| Leaflet | 1.9.4 | BSD-2-Clause | [`app/web/vendor/leaflet/LICENSE`](app/web/vendor/leaflet/LICENSE) |

## 3. 生成・配信しているデータ

対象ファイル: `app/web/data/graph.bin`, `graph.meta.json`, `shelters.json`
（リポジトリには含めず、GitHub Releases で配布しています。§6 を参照）

**このデータは単一のライセンスではありません。** OpenStreetMap 由来の部分と
国土地理院・国土交通省由来の部分が1つのファイルに混ざっています。

| データの中身 | 出典 | 条件 |
|---|---|---|
| 道路・歩道・階段の位置と接続、幅・舗装・点字ブロック等のタグ（`graph.bin` の形状・接続・フラグ、`boundary`） | © OpenStreetMap contributors | **ODbL 1.0** |
| 勾配（`edgeGrade`） | 国土地理院 標高タイル DEM5A / DEM10B | 国土地理院コンテンツ利用規約（出典の明示） |
| 浸水想定・土砂災害警戒区域（`hz_*`） | ハザードマップポータルサイト（国土交通省）重ねるハザードマップ オープンデータ。元データは国土交通省各地方整備局等・都道府県 | 各データの利用規約（出典の明示） |
| 指定緊急避難場所（`shelters.json`） | 国土地理院 指定緊急避難場所データ（市町村の公表情報に基づく） | 国土地理院コンテンツ利用規約（出典の明示） |

### 再配布するときの義務

**ODbL 1.0 について。** `graph.bin` は OpenStreetMap から作った
**派生データベース（Derivative Database）**です。これを配布する場合は

1. ODbL 1.0 と同じ条件で提供する（share-alike）
2. `© OpenStreetMap contributors` と ODbL であることを明示する
3. 改変した場合はその旨を示す

が必要です。このアプリが表示する地図や経路（ODbL でいう Produced Work）を
公開する場合は、出典の表示だけで足り、share-alike は及びません。
本アプリでは地図の右下と「データの出典と日付」に表示しています。

**国土地理院・ハザードマップポータルについて。** いずれも出典の明示が条件です。
勾配・ハザード・避難場所は本アプリが加工した値なので、再配布時は
「国土地理院の標高タイルを加工して作成」のように**加工した旨も**併記してください。
背景地図（淡色地図）は実行時に国土地理院のサーバーから直接読み込んでおり、
本リポジトリでは再配布していません。

- 国土地理院コンテンツ利用規約: https://www.gsi.go.jp/kikakuchousei/kikakuchousei40182.html
- 標高タイル等の一覧: https://maps.gsi.go.jp/development/ichiran.html
- 重ねるハザードマップ オープンデータ: https://disaportal.gsi.go.jp/hazardmapportal/hazardmap/copyright/opendata.html
- 指定緊急避難場所: https://hinanmap.gsi.go.jp/
- ODbL 1.0 全文: https://opendatacommons.org/licenses/odbl/1-0/
- OpenStreetMap の著作権表示: https://www.openstreetmap.org/copyright

## 4. 配信中のデータの出典日

`graph.meta.json` の `osmBase` / `sources` に機械可読な形で記録され、
行政向け画面の「データの出典と日付」に表示されます。2026-12-11 時点の生成物では:

| データ | 時点 |
|---|---|
| OpenStreetMap | 2026-12-11T12:33:21Z |
| 洪水浸水想定区域（想定最大規模） | 2026-12-09 |
| 土砂災害警戒区域（急傾斜地の崩壊） | 2026-07-29 |
| 津波浸水想定 | 2023-06-08 |
| 標高 DEM5A / DEM10B | 2026-03-30 / 2026-03-26 |
| 指定緊急避難場所（洪水・土砂・地震） | 2026-11-24 |
| 指定緊急避難場所（高潮 / 津波） | 2026-09-14 / 2026-07-13 |

高潮浸水想定区域は茨城県が公表していないため、また土石流・地すべりの警戒区域は
ひたちなか市内に指定がないため、該当レイヤは0件です（取得失敗ではありません）。

## 5. 免責

本アプリは行政の確認と支援を目的とした試作であり、**自治体の公式な避難情報では
ありません**。経路のペナルティ倍率は設計上の値で、実測や調査に基づくものでは
ありません（`app/web/core/profiles.js`）。地図・勾配・ハザードのデータは古い場合や
不完全な場合があります。実際の避難では自治体の指示と現地の状況を優先してください。

この性質のため、公開サイトには `noindex` を付けて検索結果に出さないようにしています
（`app/web/index.html`）。

## 6. データの配布場所

`app/web/data/` は Git で追跡していません（`app/.gitignore`）。
2.4MB のバイナリが生成のたびにリポジトリ履歴へ積み上がるのを避けるためです。

- 配布: GitHub Releases の `hitachinaka-data.zip`（`app/web/data/` の中身）
- 公開サイトの `pages` ワークフローは、この成果物を取得して配信します
- 自分で作る場合: `python app/build/build_data.py`（`app/README.md` を参照）

このデータを再配布する場合は §3 の義務が及びます。
