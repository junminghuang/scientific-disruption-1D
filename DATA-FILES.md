# Data files: every download link

All 257 data files of the package (36.8 GB) and their manifest, hosted at `https://www.junminghuang.com/disrupt/`.
Each link below is the complete URL of one file. Sizes and sha256 are those of the published manifest; verify a download with
`sha256sum <file>` or let `python3 code/download-data.py` do it (it fetches, verifies and resumes). Nothing here needs a login.

Quick picks: to regenerate the figures you need **data-stat** (0.8 GB, 136 files) and **benchmarks.csv**; to audit the statistics
you need **data-raw** (36 GB, 121 files). The `data-stat/.stageF-busy/` files are hidden files (leading dot); they are part of the package.

| Group | Files | Size |
|---|---|---|
| data-raw: main-part-{0..9}.parquet | 10 | 2,579.4 MB |
| data-raw: SI-part-{0..9}.parquet | 10 | 7,511.2 MB |
| data-raw: randomized-replica-{0..9}-part-{0..9}.parquet | 100 | 25,877.9 MB |
| data-raw: benchmarks.csv | 1 | 244.8 KB |
| data-stat: Stage M tables | 64 | 811.0 MB |
| data-stat: merged-c tables | 6 | 91.9 KB |
| data-stat: Stage H2 benchmark validation | 63 | 2.8 MB |
| data-stat: award team-size statistics | 3 | 273.2 KB |
| manifest | 1 | 1.5 MB |

## Manifest

| File | Size | sha256 |
|---|---|---|
| [2026-12-09-data-publisher-manifest-merged.json](https://www.junminghuang.com/disrupt/2026-12-09-data-publisher-manifest-merged.json) | 1.5 MB | (see the file itself; it lists every other file's sha256) |

## data-raw: main-part-{0..9}.parquet

Paper-level, real citation network, unrestricted window. One row per paper; part k = OpenAlex ids ending in k. Columns: openalex_id, teamsize, domain, pub_year, reference_count, citation_count, network_outdegree, network_indegree, oneD, DI, DI_HX, N_B, N_F, N_R.

| File | Size | Rows | sha256 |
|---|---|---|---|
| [data-raw/main-part-0.parquet](https://www.junminghuang.com/disrupt/data-raw/main-part-0.parquet) | 257.7 MB | 8,766,797 | `c9bf060675db1ddbbf0c0c0fb7efadec2fb7f07ee19af496685add96d31be19d` |
| [data-raw/main-part-1.parquet](https://www.junminghuang.com/disrupt/data-raw/main-part-1.parquet) | 257.7 MB | 8,763,084 | `0c68679d83b852065ab4407562befbd109a27f7c274d2812c988d660ef5ab04d` |
| [data-raw/main-part-2.parquet](https://www.junminghuang.com/disrupt/data-raw/main-part-2.parquet) | 258.2 MB | 8,767,152 | `0905d7731409c73405f574a2c7163440930ae2ff8c5ef99800d685695b039c95` |
| [data-raw/main-part-3.parquet](https://www.junminghuang.com/disrupt/data-raw/main-part-3.parquet) | 257.7 MB | 8,759,379 | `53232e034564ba837e1b06e960f4fc6be35d8f838dd1bf135755cb945830dcc3` |
| [data-raw/main-part-4.parquet](https://www.junminghuang.com/disrupt/data-raw/main-part-4.parquet) | 257.7 MB | 8,759,495 | `cfa84dd1ce76b29e7273b092c269447688a27950b700df5b8a443d721eecc0d5` |
| [data-raw/main-part-5.parquet](https://www.junminghuang.com/disrupt/data-raw/main-part-5.parquet) | 258.1 MB | 8,767,582 | `65d1cf50ad25cb4e8580336b6f7d5f7ec9e3cbd8c0637260b324e4bb4fd9d095` |
| [data-raw/main-part-6.parquet](https://www.junminghuang.com/disrupt/data-raw/main-part-6.parquet) | 257.9 MB | 8,760,268 | `986dd92d8c63aba36cf6614d755bd46e877eb7b67a23426d499972e1a0a22c37` |
| [data-raw/main-part-7.parquet](https://www.junminghuang.com/disrupt/data-raw/main-part-7.parquet) | 258.0 MB | 8,764,444 | `f230fbc599cbd16ea80a35eff2b2c547d3c51e4a2c876886804fd359fcfc37b5` |
| [data-raw/main-part-8.parquet](https://www.junminghuang.com/disrupt/data-raw/main-part-8.parquet) | 257.9 MB | 8,762,759 | `a8970a22fce4401b7de1764f2ec29640c89d36ac498e82b998d8636a0a7e2f69` |
| [data-raw/main-part-9.parquet](https://www.junminghuang.com/disrupt/data-raw/main-part-9.parquet) | 258.4 MB | 8,766,808 | `9fb72349a72e691a2d6984fddb178915c9b2a958aca47c16c17e58363148dbd1` |

## data-raw: SI-part-{0..9}.parquet

Same rows as main-part-k. Finite citation windows (2, 5, 10, 20, 30 years) of oneD, DI_HX, N_F, N_B, N_R, and the citation-weighted 1D (unrestricted).

| File | Size | Rows | sha256 |
|---|---|---|---|
| [data-raw/SI-part-0.parquet](https://www.junminghuang.com/disrupt/data-raw/SI-part-0.parquet) | 750.2 MB | 8,766,797 | `0580f03fe98a2c06d6b06f3fec45c0684aa1b01d9259f141107b17a7758517a0` |
| [data-raw/SI-part-1.parquet](https://www.junminghuang.com/disrupt/data-raw/SI-part-1.parquet) | 750.7 MB | 8,763,084 | `26b163b59eddd1479687ae30207a58b4b8b202b6683d4ed52a0bd09856c3a838` |
| [data-raw/SI-part-2.parquet](https://www.junminghuang.com/disrupt/data-raw/SI-part-2.parquet) | 751.8 MB | 8,767,152 | `8ba9ab69a9941967b2423b0b827adf8e7cbf118a5b8a3716cbe0d70a72af1e67` |
| [data-raw/SI-part-3.parquet](https://www.junminghuang.com/disrupt/data-raw/SI-part-3.parquet) | 750.5 MB | 8,759,379 | `1ed14600d3589b8291799579a465dd0fee58ef6133fa5e7820b544ada236a1c9` |
| [data-raw/SI-part-4.parquet](https://www.junminghuang.com/disrupt/data-raw/SI-part-4.parquet) | 750.7 MB | 8,759,495 | `d2859d3b043fb9066e76bb3e27fc25034c8396a6763997b9fec54df80c3254b0` |
| [data-raw/SI-part-5.parquet](https://www.junminghuang.com/disrupt/data-raw/SI-part-5.parquet) | 751.5 MB | 8,767,582 | `4e66dd5fddf84e11ad5e9492c114602ff8f2a3a2d337cb66d2ceebdfe6849388` |
| [data-raw/SI-part-6.parquet](https://www.junminghuang.com/disrupt/data-raw/SI-part-6.parquet) | 750.9 MB | 8,760,268 | `f5e83b1b2e4b97f1dd6ae502e7864dfe7b2ccf1dd553f1f6ef0540647dc550de` |
| [data-raw/SI-part-7.parquet](https://www.junminghuang.com/disrupt/data-raw/SI-part-7.parquet) | 751.0 MB | 8,764,444 | `7c9aa6868cc8eba2919f6623a36e47d9adc003001723eaf92243c99c299fc5b2` |
| [data-raw/SI-part-8.parquet](https://www.junminghuang.com/disrupt/data-raw/SI-part-8.parquet) | 751.2 MB | 8,762,759 | `2db7fcdb5cb6629ef0dee6d8c003b154497dbd6fb4b421dde341bbfeae1d1b57` |
| [data-raw/SI-part-9.parquet](https://www.junminghuang.com/disrupt/data-raw/SI-part-9.parquet) | 752.6 MB | 8,766,808 | `4b12f232c2dfd5e06bf0542b2c588205348b32876fa1e2ae6deb3af4d4605e6b` |

## data-raw: randomized-replica-{0..9}-part-{0..9}.parquet

Same rows; scores on the ten degree-preserving randomized networks (null model), unrestricted window: oneD, DI_HX, N_F, N_B, N_R, oneD_weighted.

| File | Size | Rows | sha256 |
|---|---|---|---|
| [data-raw/randomized-replica-0-part-0.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-0-part-0.parquet) | 258.7 MB | 8,766,797 | `9aebe2e812cc8eb7d35cf1563866175fe9c7a021fa303cca7dc842f82c661bd9` |
| [data-raw/randomized-replica-0-part-1.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-0-part-1.parquet) | 258.6 MB | 8,763,084 | `d99991f9aea04e0c6d80b4909e16acc41a91f5955d453aeb9cdc9ccb77b6303c` |
| [data-raw/randomized-replica-0-part-2.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-0-part-2.parquet) | 258.9 MB | 8,767,152 | `505a1c0b412fb8d845784792da50bdc42a663fcde52b1599c993cb6918f6ecb2` |
| [data-raw/randomized-replica-0-part-3.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-0-part-3.parquet) | 258.6 MB | 8,759,379 | `012c4a07ec6050462cf7d96fd68bd4b2411183f00194a6b9bec73885583c5be2` |
| [data-raw/randomized-replica-0-part-4.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-0-part-4.parquet) | 258.6 MB | 8,759,495 | `7e192299967bb5485b7cd414fc1cf5e76520bdc800824ac59ac04dd0b185a6d6` |
| [data-raw/randomized-replica-0-part-5.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-0-part-5.parquet) | 258.9 MB | 8,767,582 | `fa1bfe6657acf61cec230b645ef114aa569ee047ba3095daf1800e8aaa8b92d2` |
| [data-raw/randomized-replica-0-part-6.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-0-part-6.parquet) | 258.7 MB | 8,760,268 | `1d3d7efc7a38d9ceea03d5c7959f425f39702f8b845362436c3465fd1a5045c8` |
| [data-raw/randomized-replica-0-part-7.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-0-part-7.parquet) | 258.8 MB | 8,764,444 | `38729828b85b69d734dfe02f7408e87d66e38dd70b1f1225f80624df2d6e6319` |
| [data-raw/randomized-replica-0-part-8.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-0-part-8.parquet) | 258.8 MB | 8,762,759 | `afb40a14929dd04edc285e5d36c2bb1bb99f04dc7e9a8cfa454d18b916f1aca3` |
| [data-raw/randomized-replica-0-part-9.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-0-part-9.parquet) | 259.1 MB | 8,766,808 | `d586d9122677e5651eccb5b6bd623b7f8508e1c7dcfdfb77ae8497d0fcd45853` |
| [data-raw/randomized-replica-1-part-0.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-1-part-0.parquet) | 258.7 MB | 8,766,797 | `093af8a6b58bf27a5d49a5c5105f0b587c49edcbc270be4cc4f858972d5e4f56` |
| [data-raw/randomized-replica-1-part-1.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-1-part-1.parquet) | 258.6 MB | 8,763,084 | `e088e4301207c266311c8277e8b9c55d34f2cd073a64a73b05e37f431f9e2c1e` |
| [data-raw/randomized-replica-1-part-2.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-1-part-2.parquet) | 258.9 MB | 8,767,152 | `b2c819d2b769c8109ff187997cd2ced52d18a4fcddf3c75aace4898a31674987` |
| [data-raw/randomized-replica-1-part-3.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-1-part-3.parquet) | 258.6 MB | 8,759,379 | `10918dd66477b51ad6e73bf12b89529830fde6d2266923b8c8cf26cc8cf6f5df` |
| [data-raw/randomized-replica-1-part-4.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-1-part-4.parquet) | 258.6 MB | 8,759,495 | `fc5e5eb21c19670f7c961d1e11a9c36541883ec45421c133105b08f4943422a0` |
| [data-raw/randomized-replica-1-part-5.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-1-part-5.parquet) | 258.8 MB | 8,767,582 | `674706f8a7b174a9148990ceb369cb88e210cdb14e13e463958aa648af8746b3` |
| [data-raw/randomized-replica-1-part-6.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-1-part-6.parquet) | 258.7 MB | 8,760,268 | `99af9d832d2e996de37d3fd0e1183b7aa588056c651a620850930a21e80ec068` |
| [data-raw/randomized-replica-1-part-7.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-1-part-7.parquet) | 258.8 MB | 8,764,444 | `436baaf3fc31e9893095c5236603e765a5d87e8294dcbc67f653823622b6b4a3` |
| [data-raw/randomized-replica-1-part-8.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-1-part-8.parquet) | 258.8 MB | 8,762,759 | `2e0e14bb542e15c343b285874f282ab5750bea472429f90a50538e3821ad81c2` |
| [data-raw/randomized-replica-1-part-9.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-1-part-9.parquet) | 259.1 MB | 8,766,808 | `f4ebc37fb474d18c49182f451e0d4df845efac36d038222a72d9990ccf6bb2ae` |
| [data-raw/randomized-replica-2-part-0.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-2-part-0.parquet) | 258.7 MB | 8,766,797 | `4aad41318e6987dd90030f6e960a440bacb3cc8b63691cf297b64da02851f445` |
| [data-raw/randomized-replica-2-part-1.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-2-part-1.parquet) | 258.6 MB | 8,763,084 | `832da637fc1acd6f9c1ef0046adb44d21e35d59dbf7cfe794a387a011b43bae3` |
| [data-raw/randomized-replica-2-part-2.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-2-part-2.parquet) | 258.9 MB | 8,767,152 | `69fb114b7aaf35e56a43ab2361307aa2bfa443ff65254122159f7c29108b922f` |
| [data-raw/randomized-replica-2-part-3.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-2-part-3.parquet) | 258.6 MB | 8,759,379 | `eddda163c7d3c1ae67ae58adc873c83f3e72ac544639f7151553b492fd1ebffa` |
| [data-raw/randomized-replica-2-part-4.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-2-part-4.parquet) | 258.6 MB | 8,759,495 | `374d07d7902145966d75f1076a70d2fb2e11a9d7bce8fa8d4a8c50cf94ab16cf` |
| [data-raw/randomized-replica-2-part-5.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-2-part-5.parquet) | 258.9 MB | 8,767,582 | `5e2c598f5b19cae191014e7761f992032b316a782b8aa329be8723556cb575b3` |
| [data-raw/randomized-replica-2-part-6.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-2-part-6.parquet) | 258.8 MB | 8,760,268 | `7386e12c00dee9362b533d97787c505764db13bac9412e13ea95d8e770c2ff2a` |
| [data-raw/randomized-replica-2-part-7.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-2-part-7.parquet) | 258.8 MB | 8,764,444 | `c8c726cfa08c23727f362077b9fdc736f36599e0f76745923dbc17403bcc6895` |
| [data-raw/randomized-replica-2-part-8.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-2-part-8.parquet) | 258.8 MB | 8,762,759 | `599a5d424be659f3754d899d994d22363a6e27b486768da5ab3c975ffb6d0714` |
| [data-raw/randomized-replica-2-part-9.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-2-part-9.parquet) | 259.1 MB | 8,766,808 | `c1c5fbc354770960c0e8237cab326e70f98605c97fdafc8d6a18abe7087005b8` |
| [data-raw/randomized-replica-3-part-0.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-3-part-0.parquet) | 258.7 MB | 8,766,797 | `30ddb4d916f9bc4304056d6190e9837d9da22493f7e52457a86f81a3eb6f55dc` |
| [data-raw/randomized-replica-3-part-1.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-3-part-1.parquet) | 258.6 MB | 8,763,084 | `98831b6aec865ce8d3be8c4e6777f5f327d2012304393ba2592d37558ed530ed` |
| [data-raw/randomized-replica-3-part-2.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-3-part-2.parquet) | 258.9 MB | 8,767,152 | `dd33b8408ad3e3f390ee1c0fcebfb527a071ff7bd9e57b146f44938adb8c8d30` |
| [data-raw/randomized-replica-3-part-3.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-3-part-3.parquet) | 258.6 MB | 8,759,379 | `fd655a84cceebc43758031f6019e2cf8921583d73b4341d747e1ccbc7706b328` |
| [data-raw/randomized-replica-3-part-4.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-3-part-4.parquet) | 258.6 MB | 8,759,495 | `0faa291309cc9854cbebe2107363b9fd5c904d85d1a60ece7307a87967ab8d45` |
| [data-raw/randomized-replica-3-part-5.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-3-part-5.parquet) | 258.9 MB | 8,767,582 | `53c8883cfe44b950b45957592429973a18a266ba18dfbc69493f57787663b1e2` |
| [data-raw/randomized-replica-3-part-6.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-3-part-6.parquet) | 258.7 MB | 8,760,268 | `71d94151f6139faf5f6168c48f46b61388272719442057c6516dc40709f2bcb3` |
| [data-raw/randomized-replica-3-part-7.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-3-part-7.parquet) | 258.8 MB | 8,764,444 | `0be09a24c9d70d27fa35027653d8f34d5733116941cafcf7cea9e49022c4af21` |
| [data-raw/randomized-replica-3-part-8.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-3-part-8.parquet) | 258.8 MB | 8,762,759 | `f83ecbbd86964881fa7bcd5c7c71694e24a74c29617e67e09d56c471ad41f7f1` |
| [data-raw/randomized-replica-3-part-9.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-3-part-9.parquet) | 259.1 MB | 8,766,808 | `161ce8e9eab465a5cfd96df096241633a95801d46211feb8ba2dbc89a32017dd` |
| [data-raw/randomized-replica-4-part-0.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-4-part-0.parquet) | 258.7 MB | 8,766,797 | `0dcb32206c26dcde1bdf8c1a52f857c387ac6af13521d49c89c68dbc35ca43ce` |
| [data-raw/randomized-replica-4-part-1.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-4-part-1.parquet) | 258.7 MB | 8,763,084 | `c2308053deef22e8f77294e7dc3fbbcb962c97d85902d5f8d1e1a251a3cc5eb6` |
| [data-raw/randomized-replica-4-part-2.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-4-part-2.parquet) | 259.0 MB | 8,767,152 | `e61240a5ce09b0ce951781fa9f3ecb2d2349dbcf3a9065688be549f608269941` |
| [data-raw/randomized-replica-4-part-3.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-4-part-3.parquet) | 258.6 MB | 8,759,379 | `75fbe4930e8edf710950707215ade2163a3e425938dc5cffcee4a62cc209190c` |
| [data-raw/randomized-replica-4-part-4.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-4-part-4.parquet) | 258.6 MB | 8,759,495 | `6e16b11be94a33633bb8ade4f664f1b505c85fad02f4b48377052005315a7178` |
| [data-raw/randomized-replica-4-part-5.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-4-part-5.parquet) | 258.9 MB | 8,767,582 | `3d7bfaa52ff1017d7125de8dc40970aea786008afdc12d8a1edd0e8557b6add1` |
| [data-raw/randomized-replica-4-part-6.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-4-part-6.parquet) | 258.7 MB | 8,760,268 | `7b8aeb25b1fd716bbeed81f734a032848697203593fbb9029e7b353939c76d48` |
| [data-raw/randomized-replica-4-part-7.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-4-part-7.parquet) | 258.8 MB | 8,764,444 | `04bd58f1b8d8f4a9ca8828681afc163c4f3d30c7abae43ba1080bdf93a33d15f` |
| [data-raw/randomized-replica-4-part-8.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-4-part-8.parquet) | 258.9 MB | 8,762,759 | `8d1b8a040eceb9675952fa821118a4662a4ddd21eea9c0d667a31ca3154a3637` |
| [data-raw/randomized-replica-4-part-9.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-4-part-9.parquet) | 259.1 MB | 8,766,808 | `077a576fbae2984a8853842a7e9003e13f680f9946e4ad680b7c92530e383423` |
| [data-raw/randomized-replica-5-part-0.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-5-part-0.parquet) | 258.7 MB | 8,766,797 | `d1e84fe0b2ccd7588dc0c7c5ec338af86d28cf35861425de56b743975678e051` |
| [data-raw/randomized-replica-5-part-1.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-5-part-1.parquet) | 258.6 MB | 8,763,084 | `97926351cf49460c8c500723be8d93e3e3ad48495e8f62e1d75775d04eaf8e99` |
| [data-raw/randomized-replica-5-part-2.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-5-part-2.parquet) | 258.9 MB | 8,767,152 | `e95e4d9a7cc9fc1a8a17e6162bbe5cac709da417d116f60aff86782105251cf9` |
| [data-raw/randomized-replica-5-part-3.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-5-part-3.parquet) | 258.6 MB | 8,759,379 | `f715a37c3e3bec3d7d49530fb3d992b6c5d5e65a1fc06e88968ebd1a4dfceabb` |
| [data-raw/randomized-replica-5-part-4.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-5-part-4.parquet) | 258.6 MB | 8,759,495 | `0d4519c6a23a5b75c28fd37bfe9d6766fd2265c003b602f6ff721077ac7f5445` |
| [data-raw/randomized-replica-5-part-5.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-5-part-5.parquet) | 258.8 MB | 8,767,582 | `50eabd36035167cc6c9c37d32738391f32ed6ac667240975c68e46e4f94728c0` |
| [data-raw/randomized-replica-5-part-6.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-5-part-6.parquet) | 258.8 MB | 8,760,268 | `f3ae405f770bd6028809d1525b0db0c47bb9e92f7197d9e08d049a5d9d2e2ca2` |
| [data-raw/randomized-replica-5-part-7.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-5-part-7.parquet) | 258.8 MB | 8,764,444 | `b11a50901c94a130fd9146bdfdef77721984d275165be26f529893ba160419b5` |
| [data-raw/randomized-replica-5-part-8.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-5-part-8.parquet) | 258.8 MB | 8,762,759 | `f12a869fb7150536052807c5c715525e2a17ad631a4d0d761bd11dffd12f969e` |
| [data-raw/randomized-replica-5-part-9.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-5-part-9.parquet) | 259.1 MB | 8,766,808 | `ab27ae94406e94adbea3c548db9a4e0b615247110a3b43d46f76a6466a126864` |
| [data-raw/randomized-replica-6-part-0.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-6-part-0.parquet) | 258.7 MB | 8,766,797 | `2f0869d3dd0e254ea09c61fec1f6fb38309acf0c6c8eb54f7d6d47e3f1380cd1` |
| [data-raw/randomized-replica-6-part-1.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-6-part-1.parquet) | 258.6 MB | 8,763,084 | `8073fb90871beb651978c8025887257a1de876fd7244725770906431b37c403b` |
| [data-raw/randomized-replica-6-part-2.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-6-part-2.parquet) | 258.9 MB | 8,767,152 | `bd3447b30fc1667950b0a7b85597402612e7f8686863d0f02d94186a3c20bbfe` |
| [data-raw/randomized-replica-6-part-3.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-6-part-3.parquet) | 258.6 MB | 8,759,379 | `beb7f58cd56800b2cb1dce07759765a35c1338d14f927770e262e70a0b87a9c7` |
| [data-raw/randomized-replica-6-part-4.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-6-part-4.parquet) | 258.6 MB | 8,759,495 | `aa33e5564a6954a657fcd1db15d12b78c672935e6863339543e9dc8a86d72c9c` |
| [data-raw/randomized-replica-6-part-5.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-6-part-5.parquet) | 258.9 MB | 8,767,582 | `d234638976eb66c5eaf0a24f3ee7505df5fe5182bb75f619a894fae45cee0a95` |
| [data-raw/randomized-replica-6-part-6.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-6-part-6.parquet) | 258.7 MB | 8,760,268 | `38c6507646ebe161a16b61fe26f63f9cb5f49c7efd5450f9d473555b2ffa6492` |
| [data-raw/randomized-replica-6-part-7.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-6-part-7.parquet) | 258.8 MB | 8,764,444 | `7c9d692fd46c3ab73abaac59e90318a737e3f646a28c0168fc0b9aba68ba5dcb` |
| [data-raw/randomized-replica-6-part-8.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-6-part-8.parquet) | 258.8 MB | 8,762,759 | `a41faf896aa5db91bbae0ff37c8cc708e2c2b24975ffa71d667848a993e2ede2` |
| [data-raw/randomized-replica-6-part-9.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-6-part-9.parquet) | 259.1 MB | 8,766,808 | `ca64e6d6a3e7d616ec38bf63c8adaca7ce5bbf1f30e8f0a08d579e43469f119f` |
| [data-raw/randomized-replica-7-part-0.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-7-part-0.parquet) | 258.7 MB | 8,766,797 | `adc76ea21a5499000492c3ed8a93298071c199f84e7c0d9ba145c2d5f79a30b8` |
| [data-raw/randomized-replica-7-part-1.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-7-part-1.parquet) | 258.7 MB | 8,763,084 | `8c7c1d32ba404ee7a183d8aab1bd9968d6aecb47edd9733d22c044201a111d5a` |
| [data-raw/randomized-replica-7-part-2.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-7-part-2.parquet) | 258.9 MB | 8,767,152 | `606e8b0385044e53ce8c6eec951198e7e2213e8bee0f435cf4f7f74ccd2b1488` |
| [data-raw/randomized-replica-7-part-3.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-7-part-3.parquet) | 258.6 MB | 8,759,379 | `e217b7df2c7728bd6809c1a713a95c261e2927a6a04518ceca3c3c4ed3fa96ea` |
| [data-raw/randomized-replica-7-part-4.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-7-part-4.parquet) | 258.6 MB | 8,759,495 | `9c3eef69220bd91d5a3b7e25d275005e6346867f58f55e91b6a4517435870dc1` |
| [data-raw/randomized-replica-7-part-5.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-7-part-5.parquet) | 258.8 MB | 8,767,582 | `f1d7deb633c385ad5462127a6008a8cf1d393ae69c95dd7671025eaee0a5885f` |
| [data-raw/randomized-replica-7-part-6.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-7-part-6.parquet) | 258.7 MB | 8,760,268 | `e106e9c4c002e30cdb48e498f1ec9875a547a0db5d9ae9a05a93ca8cc616d290` |
| [data-raw/randomized-replica-7-part-7.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-7-part-7.parquet) | 258.8 MB | 8,764,444 | `cb6ab65b0709faced8596a873eb7981704fe9b92957fef2d3b134d4ffac3f641` |
| [data-raw/randomized-replica-7-part-8.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-7-part-8.parquet) | 258.8 MB | 8,762,759 | `7268a0308acaabc69b972a6686557d464a38bbc984f73d6ae325a1c8e78daa71` |
| [data-raw/randomized-replica-7-part-9.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-7-part-9.parquet) | 259.1 MB | 8,766,808 | `c70206da606ed13672cf12afceabd58aa96cac14a050dd5815f2f2d2cde38e59` |
| [data-raw/randomized-replica-8-part-0.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-8-part-0.parquet) | 258.7 MB | 8,766,797 | `b6c36209ad4b8e809af5d0dd39de38b32eccdfbc24ffa0a2509b1f16068dac6d` |
| [data-raw/randomized-replica-8-part-1.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-8-part-1.parquet) | 258.6 MB | 8,763,084 | `65c9112b209b4dfd6afd99bca0e24175efefc692c1ed7cbd95a5a68197f402ac` |
| [data-raw/randomized-replica-8-part-2.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-8-part-2.parquet) | 258.9 MB | 8,767,152 | `9b9c53a2b9ad6e53b2f200064547e78cb0730b96c149a3b05ac4fb8b400f390b` |
| [data-raw/randomized-replica-8-part-3.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-8-part-3.parquet) | 258.6 MB | 8,759,379 | `231600077b37c01748bcd74f230897fda2306f889c6440e0e78e5358b3769073` |
| [data-raw/randomized-replica-8-part-4.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-8-part-4.parquet) | 258.6 MB | 8,759,495 | `a6ec50078e52e188fbecab7b3caf1a5afdb6e418a5eed83d972189a87d74b230` |
| [data-raw/randomized-replica-8-part-5.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-8-part-5.parquet) | 258.9 MB | 8,767,582 | `5652b9bb5a2bfe1b8aad0e345cd2c738898cf3bf38aca4e8e9bd2424bb9cfa01` |
| [data-raw/randomized-replica-8-part-6.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-8-part-6.parquet) | 258.7 MB | 8,760,268 | `c3421a476c8247135ec46900d334b0f1dbde138826335d7f4b2dd07772f78a3d` |
| [data-raw/randomized-replica-8-part-7.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-8-part-7.parquet) | 258.8 MB | 8,764,444 | `70634277b5e2961caf691a04472ace3f8b41d690c8d81be8b5ad525bc6e80629` |
| [data-raw/randomized-replica-8-part-8.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-8-part-8.parquet) | 258.8 MB | 8,762,759 | `ba24ba7a5db125fd3ffe522a245d3d82a46afcb1ad96bc56ffbda7a8c95d060b` |
| [data-raw/randomized-replica-8-part-9.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-8-part-9.parquet) | 259.1 MB | 8,766,808 | `3c577584af65d6eeca716d278d1c8c3658adabc6daf433878f994115c7b059c8` |
| [data-raw/randomized-replica-9-part-0.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-9-part-0.parquet) | 258.6 MB | 8,766,797 | `72caab42af9b9b55ef3276c731c7d869a2c9ecf4e9e7e56fcc3dbb1f286d1b2a` |
| [data-raw/randomized-replica-9-part-1.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-9-part-1.parquet) | 258.6 MB | 8,763,084 | `5e755bf573b07c6b382eee6eaabb923693f50c4bd9f4ccaf53f264ac05387c6f` |
| [data-raw/randomized-replica-9-part-2.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-9-part-2.parquet) | 258.9 MB | 8,767,152 | `0d7d741fec4bb9809841f5402bcc33185a71e93cee94146eedfefc27a1e73d99` |
| [data-raw/randomized-replica-9-part-3.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-9-part-3.parquet) | 258.6 MB | 8,759,379 | `90ca2526bb3c25d46e4def67ec7ddb8f6b94b59d4656f6fee33aad372d955ff9` |
| [data-raw/randomized-replica-9-part-4.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-9-part-4.parquet) | 258.5 MB | 8,759,495 | `c47caa55e6b9d3ca2faf65fa95ce36ccf735c34654a119f0e6ee4fa6b49932c9` |
| [data-raw/randomized-replica-9-part-5.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-9-part-5.parquet) | 258.9 MB | 8,767,582 | `4f5ffd66e2ed96e003ba327722ce5a2ffb6379cbbe189720889ece563cfca882` |
| [data-raw/randomized-replica-9-part-6.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-9-part-6.parquet) | 258.7 MB | 8,760,268 | `6c9e26d517d27c2a8a3d3ec4c9a03df34c832aa64c10ce7d74ad8e83015fd118` |
| [data-raw/randomized-replica-9-part-7.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-9-part-7.parquet) | 258.8 MB | 8,764,444 | `6f5fd311dc7ae90a086ebd34c2d7a9593b8e0bf8972f9dd4b7fd1552e42fff4e` |
| [data-raw/randomized-replica-9-part-8.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-9-part-8.parquet) | 258.8 MB | 8,762,759 | `430d22699cae824b4ca6820d8e4d071c18db1c8bba812749611c91b0b6f86751` |
| [data-raw/randomized-replica-9-part-9.parquet](https://www.junminghuang.com/disrupt/data-raw/randomized-replica-9-part-9.parquet) | 259.1 MB | 8,766,808 | `04be45a096a1fb482d490a7d88878ff13ddb3ceb6f0573a2163fca720a56e810` |

## data-raw: benchmarks.csv

The six curated breakthrough benchmarks, one row per (openalex_id, dataset): title, doi, year, match_method, status.

| File | Size | Rows | sha256 |
|---|---|---|---|
| [data-raw/benchmarks.csv](https://www.junminghuang.com/disrupt/data-raw/benchmarks.csv) | 244.8 KB | 1,939 | `931b55076c262505b43f79a14dc7d2d217d5dbb79708f71cc2f5af9301f8b8b8` |

## data-stat: Stage M tables

Grouped statistics (domain x decade x team size x reference count x in-network citers) of every score, window and null replica; `.stageF-busy/*.seeds` list the replicas behind each pooled null table.

| File | Size | Rows | sha256 |
|---|---|---|---|
| [data-stat/.stageF-busy/di-algo1-di10-long.csv.seeds](https://www.junminghuang.com/disrupt/data-stat/.stageF-busy/di-algo1-di10-long.csv.seeds) | 0.2 KB | | `7f1714bdea6972931ca5db878c20e5ab6745e9f98f47b8145f72ef9de3243ec9` |
| [data-stat/.stageF-busy/di-algo1-di2-long.csv.seeds](https://www.junminghuang.com/disrupt/data-stat/.stageF-busy/di-algo1-di2-long.csv.seeds) | 0.2 KB | | `7f1714bdea6972931ca5db878c20e5ab6745e9f98f47b8145f72ef9de3243ec9` |
| [data-stat/.stageF-busy/di-algo1-di20-long.csv.seeds](https://www.junminghuang.com/disrupt/data-stat/.stageF-busy/di-algo1-di20-long.csv.seeds) | 0.2 KB | | `7f1714bdea6972931ca5db878c20e5ab6745e9f98f47b8145f72ef9de3243ec9` |
| [data-stat/.stageF-busy/di-algo1-di30-long.csv.seeds](https://www.junminghuang.com/disrupt/data-stat/.stageF-busy/di-algo1-di30-long.csv.seeds) | 0.2 KB | | `7f1714bdea6972931ca5db878c20e5ab6745e9f98f47b8145f72ef9de3243ec9` |
| [data-stat/.stageF-busy/di-algo1-di5-long.csv.seeds](https://www.junminghuang.com/disrupt/data-stat/.stageF-busy/di-algo1-di5-long.csv.seeds) | 0.2 KB | | `7f1714bdea6972931ca5db878c20e5ab6745e9f98f47b8145f72ef9de3243ec9` |
| [data-stat/.stageF-busy/di-algo1-diInf-long.csv.seeds](https://www.junminghuang.com/disrupt/data-stat/.stageF-busy/di-algo1-diInf-long.csv.seeds) | 0.2 KB | | `7f1714bdea6972931ca5db878c20e5ab6745e9f98f47b8145f72ef9de3243ec9` |
| [data-stat/.stageF-busy/di-shuffled1Du-diInf-long.csv.gz.seeds](https://www.junminghuang.com/disrupt/data-stat/.stageF-busy/di-shuffled1Du-diInf-long.csv.gz.seeds) | 0.1 KB | | `62c9de227579fc2a141cb9ac5220c8d2ec61d9f8d6018f5578d3def3cda5a43b` |
| [data-stat/.stageF-busy/di-shuffled1Du-diInf-long.csv.seeds](https://www.junminghuang.com/disrupt/data-stat/.stageF-busy/di-shuffled1Du-diInf-long.csv.seeds) | 0.0 KB | | `26607077dc40d5c1231b076e1ce70852a31976468e0d079ba1ddf473103208ad` |
| [data-stat/.stageF-busy/di-shuffled1Dwc-diInf-long.csv.gz.seeds](https://www.junminghuang.com/disrupt/data-stat/.stageF-busy/di-shuffled1Dwc-diInf-long.csv.gz.seeds) | 0.1 KB | | `62c9de227579fc2a141cb9ac5220c8d2ec61d9f8d6018f5578d3def3cda5a43b` |
| [data-stat/.stageF-busy/di-shuffled1Dwc-diInf-long.csv.seeds](https://www.junminghuang.com/disrupt/data-stat/.stageF-busy/di-shuffled1Dwc-diInf-long.csv.seeds) | 0.0 KB | | `26607077dc40d5c1231b076e1ce70852a31976468e0d079ba1ddf473103208ad` |
| [data-stat/.stageF-busy/di-shuffledDI-diInf-long.csv.gz.seeds](https://www.junminghuang.com/disrupt/data-stat/.stageF-busy/di-shuffledDI-diInf-long.csv.gz.seeds) | 0.1 KB | | `62c9de227579fc2a141cb9ac5220c8d2ec61d9f8d6018f5578d3def3cda5a43b` |
| [data-stat/.stageF-busy/di-shuffledDI-diInf-long.csv.seeds](https://www.junminghuang.com/disrupt/data-stat/.stageF-busy/di-shuffledDI-diInf-long.csv.seeds) | 0.1 KB | | `62c9de227579fc2a141cb9ac5220c8d2ec61d9f8d6018f5578d3def3cda5a43b` |
| [data-stat/di-1Du-di10-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-1Du-di10-long.csv.gz) | 10.7 MB | 354,517 | `5242b69b56e635476fb0df2f9eec7046eea06a98e38c5d83b07531c6a1235a7d` |
| [data-stat/di-1Du-di2-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-1Du-di2-long.csv.gz) | 12.2 MB | 398,200 | `c7baad83786076c3a169043ef54cc240b16ce06065ac4a056d2db35e17e5c332` |
| [data-stat/di-1Du-di20-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-1Du-di20-long.csv.gz) | 8.2 MB | 280,306 | `9d11ad562d4ee43f26864ac1324def8f1ccd1cb7f38e62bfe0469813c6ad3064` |
| [data-stat/di-1Du-di30-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-1Du-di30-long.csv.gz) | 6.1 MB | 213,358 | `964bc80787026ad6a0412fecadbf92b15f9515c6d7f3e93fccb2dd9f4d806ec4` |
| [data-stat/di-1Du-di5-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-1Du-di5-long.csv.gz) | 12.5 MB | 417,548 | `1f5ad646733c434a7d912f9afdecf2969c4429dbf844baefee120b4d0a57d0dd` |
| [data-stat/di-1Du-diInf-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-1Du-diInf-long.csv.gz) | 12.9 MB | 427,944 | `5d53780844018af9d165b7a54fc6d50285a9f6f6bba125fa5fb50d700d4b1041` |
| [data-stat/di-1Dwc-di10-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-1Dwc-di10-long.csv.gz) | 10.8 MB | 354,517 | `65200c971482cff0bd32f8dbe873c437720463f83b8339d4120a64db161de36b` |
| [data-stat/di-1Dwc-di2-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-1Dwc-di2-long.csv.gz) | 12.3 MB | 398,200 | `e8f2c1c8c06ad455efd5259ff52c6396203b8b854da197c998b3341d81e794d7` |
| [data-stat/di-1Dwc-di20-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-1Dwc-di20-long.csv.gz) | 8.3 MB | 280,306 | `25ef382d8529606220a77bb590fbee9b071f54663e792e43be82972d2abb3996` |
| [data-stat/di-1Dwc-di30-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-1Dwc-di30-long.csv.gz) | 6.2 MB | 213,358 | `9623ef84c54f282067bae446db642ecf785be16232f195ada0fa2863750d9178` |
| [data-stat/di-1Dwc-di5-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-1Dwc-di5-long.csv.gz) | 12.6 MB | 417,548 | `531afbeaf42149f6882cf80d06393cb6bca1ff8857468122ce94c80121bf2f2b` |
| [data-stat/di-1Dwc-diInf-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-1Dwc-diInf-long.csv.gz) | 13.0 MB | 427,944 | `0f52516119e838c46f1bc3672aba9608d94009b81f8eb1b43a73347f7910c02d` |
| [data-stat/di-nature2019-builtin-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-nature2019-builtin-long.csv.gz) | 12.8 MB | 413,309 | `199a5c8cfc73541f9f639b0fae79a2d2d7a40e2897d8bbdbe08ae7f75194f2b9` |
| [data-stat/di-nature2019-di10-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-nature2019-di10-long.csv.gz) | 21.4 MB | 354,517 | `71a8ffc2bb8bf80e5a7c63db65550502ef0b8757952e3c2168f82e30b828e679` |
| [data-stat/di-nature2019-di2-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-nature2019-di2-long.csv.gz) | 24.2 MB | 398,200 | `9f0d7474c7a554ea6e22a6c8407d79439d726a96ce73c3db324c588617ea5d7b` |
| [data-stat/di-nature2019-di20-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-nature2019-di20-long.csv.gz) | 16.6 MB | 280,306 | `d83d00dcf7f8749fc5a363a01c97711fd6f447643f43f3ffaee1c1539226a40f` |
| [data-stat/di-nature2019-di30-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-nature2019-di30-long.csv.gz) | 12.3 MB | 213,358 | `83002e7bdc7c20c797a68b27a2d7a8779e817e114c5da3e49ea6757721ab864e` |
| [data-stat/di-nature2019-di5-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-nature2019-di5-long.csv.gz) | 25.3 MB | 417,548 | `0acd54a69541c6f7cb7548d122744b012580323f6f99bb1884afdd039f20197c` |
| [data-stat/di-nature2019-diInf-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-nature2019-diInf-long.csv.gz) | 26.6 MB | 427,944 | `56e21f028444b0b2677e97bac3e6ed7c33394dcc8f69a79d26d97087e430bd60` |
| [data-stat/di-shuffled1Du-diInf-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffled1Du-diInf-long.csv.gz) | 12.3 MB | 427,945 | `f3da48868351b5d1ac0db35bfdc17b400463521e28211d1fee38be0cf15c787d` |
| [data-stat/di-shuffled1Du-diInf-replica-0-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffled1Du-diInf-replica-0-long.csv.gz) | 12.4 MB | 427,944 | `ff2327b2ed2a36dc5734fe0c4f31ec70ac9bb61a5189cb6dbd95b9ae3a377bc7` |
| [data-stat/di-shuffled1Du-diInf-replica-1-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffled1Du-diInf-replica-1-long.csv.gz) | 12.4 MB | 427,944 | `073232ae6e20cd2ce9a2aae698cb1ab2b70ae9c95456d27a8f81d7a3c92dfd73` |
| [data-stat/di-shuffled1Du-diInf-replica-2-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffled1Du-diInf-replica-2-long.csv.gz) | 12.4 MB | 427,944 | `1b5983a1893e838a35103f535ef5edc5fd44c9507789ca7505d5d727194067ed` |
| [data-stat/di-shuffled1Du-diInf-replica-3-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffled1Du-diInf-replica-3-long.csv.gz) | 12.9 MB | 427,944 | `1feb9c08de36df6445c343363deb20e64e0c4800fde44a407a631a78abf03964` |
| [data-stat/di-shuffled1Du-diInf-replica-4-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffled1Du-diInf-replica-4-long.csv.gz) | 12.9 MB | 427,944 | `73d9ac92421659778fde961727a75b68f63c4a186bec08ee2843d405ed0c043b` |
| [data-stat/di-shuffled1Du-diInf-replica-5-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffled1Du-diInf-replica-5-long.csv.gz) | 12.9 MB | 427,944 | `df256788c4d3118589b20c0919cb3e5f3d6cf6dff0e9b9978a31e5118a741280` |
| [data-stat/di-shuffled1Du-diInf-replica-6-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffled1Du-diInf-replica-6-long.csv.gz) | 12.9 MB | 427,944 | `5df047e28af8b3257fc9edddf946e2c5d546e61e750040df5fa155bef95559a0` |
| [data-stat/di-shuffled1Du-diInf-replica-7-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffled1Du-diInf-replica-7-long.csv.gz) | 12.9 MB | 427,944 | `cc094e0bf1bbd5d2c36753634b512350f48fadd11855ad7f18d508f76223dc6f` |
| [data-stat/di-shuffled1Du-diInf-replica-8-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffled1Du-diInf-replica-8-long.csv.gz) | 12.9 MB | 427,944 | `2a7618e19c00a53bbd910d000d758e3111898bdc2c2acaab09d3bc02c5326321` |
| [data-stat/di-shuffled1Du-diInf-replica-9-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffled1Du-diInf-replica-9-long.csv.gz) | 12.9 MB | 427,944 | `50522f0bf6d4dd75ca1c2be57233cbb9dbae961cfe3fdbbda4ab08f54a891eb9` |
| [data-stat/di-shuffled1Dwc-diInf-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffled1Dwc-diInf-long.csv.gz) | 12.6 MB | 427,945 | `469de476e141f219db5402e581e1c1ec84fa631db51d73144a28d21ae7523923` |
| [data-stat/di-shuffled1Dwc-diInf-replica-0-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffled1Dwc-diInf-replica-0-long.csv.gz) | 13.1 MB | 427,944 | `6d9f8ba406140e730d41a04cfe2843d415c86d0a5a00c831a8575a707c85ea33` |
| [data-stat/di-shuffled1Dwc-diInf-replica-1-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffled1Dwc-diInf-replica-1-long.csv.gz) | 13.1 MB | 427,944 | `8cf0e0fcccd646fbd242844fc5722bbc40171f0b37ed9ab28c95139df6c69275` |
| [data-stat/di-shuffled1Dwc-diInf-replica-2-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffled1Dwc-diInf-replica-2-long.csv.gz) | 13.1 MB | 427,944 | `0f4e41ab61bd9a6d8091edca67443ff23482e7abf53308cbbaf6dc013b9dfd12` |
| [data-stat/di-shuffled1Dwc-diInf-replica-3-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffled1Dwc-diInf-replica-3-long.csv.gz) | 13.1 MB | 427,944 | `7b18e4409e945e8fdd11481c5db9d1fc0c26e82d2fa8e0351664dacaa0528786` |
| [data-stat/di-shuffled1Dwc-diInf-replica-4-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffled1Dwc-diInf-replica-4-long.csv.gz) | 13.1 MB | 427,944 | `0bb4791fef01cf67814d02d0da29e05366ca3e97e5acd251d30fc7dc56ea3646` |
| [data-stat/di-shuffled1Dwc-diInf-replica-5-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffled1Dwc-diInf-replica-5-long.csv.gz) | 13.1 MB | 427,944 | `670c6766facfe3efd8668421a7e440067496b7ba7ffb63887badaa9d3b17ab95` |
| [data-stat/di-shuffled1Dwc-diInf-replica-6-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffled1Dwc-diInf-replica-6-long.csv.gz) | 13.1 MB | 427,944 | `1f044c84a0cd2c5fdba90db594bad849f2e89294f18ea8424dbed93fd779ed71` |
| [data-stat/di-shuffled1Dwc-diInf-replica-7-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffled1Dwc-diInf-replica-7-long.csv.gz) | 13.1 MB | 427,944 | `e12054f5b2144a926013b1e8f8d36ab3a14a242661db812bb01e5997c0f147a7` |
| [data-stat/di-shuffled1Dwc-diInf-replica-8-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffled1Dwc-diInf-replica-8-long.csv.gz) | 13.1 MB | 427,944 | `e8b28b86800372f48dce25b1163ed62c1743594bad178caacd02d6fcb2486e5c` |
| [data-stat/di-shuffled1Dwc-diInf-replica-9-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffled1Dwc-diInf-replica-9-long.csv.gz) | 13.1 MB | 427,944 | `558178064cfc92f22c04f43a94420e6ec7b22382babf9dd2778ff8d5ed70f359` |
| [data-stat/di-shuffledDI-diInf-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffledDI-diInf-long.csv.gz) | 24.8 MB | 427,945 | `6595eb242ecee18b8f24f7b8ec5913813d6ab8d733195025d45e719fadeb713f` |
| [data-stat/di-shuffledDI-diInf-replica-0-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffledDI-diInf-replica-0-long.csv.gz) | 23.8 MB | 427,944 | `139cc7834e6b14062be668f31f6f65183cbac2ca3df5c50a29cbf2a1ec0b9b45` |
| [data-stat/di-shuffledDI-diInf-replica-1-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffledDI-diInf-replica-1-long.csv.gz) | 23.8 MB | 427,944 | `dc0166d3dc47d91ea3d6e993bf15a95b39c2e2856595eec36cc43ed4ddb6768a` |
| [data-stat/di-shuffledDI-diInf-replica-2-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffledDI-diInf-replica-2-long.csv.gz) | 23.2 MB | 427,944 | `2736cb39754ae892fae4177d11f6e9cd439dfeced9598bd61afb6c0160cff740` |
| [data-stat/di-shuffledDI-diInf-replica-3-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffledDI-diInf-replica-3-long.csv.gz) | 23.8 MB | 427,944 | `88b36a73114735026bd9f615dad69e9ef6580ed3faef61a3cf2b5e14aab6e798` |
| [data-stat/di-shuffledDI-diInf-replica-4-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffledDI-diInf-replica-4-long.csv.gz) | 23.8 MB | 427,944 | `924c1d776a158da8e746f05e676dcb8d07ab14c3feba02b9a079f882234c7f7b` |
| [data-stat/di-shuffledDI-diInf-replica-5-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffledDI-diInf-replica-5-long.csv.gz) | 23.8 MB | 427,944 | `f25fe2ba1ded5d96b1ab7bcd6e44f812798bb2b81a799b94469ab72506551786` |
| [data-stat/di-shuffledDI-diInf-replica-6-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffledDI-diInf-replica-6-long.csv.gz) | 23.8 MB | 427,944 | `6e77e645e5fc83619feb5e7e184d5afa68f884415b30dd2aba80fde0ca2c2865` |
| [data-stat/di-shuffledDI-diInf-replica-7-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffledDI-diInf-replica-7-long.csv.gz) | 23.8 MB | 427,944 | `272ab4306d4506dbceaa90647ca8b807e4f4142485936463232bfc847664fe8e` |
| [data-stat/di-shuffledDI-diInf-replica-8-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffledDI-diInf-replica-8-long.csv.gz) | 23.8 MB | 427,944 | `93f1e728173f836c28d89ce31643279d4dc34ace71335bf883983b970723d85a` |
| [data-stat/di-shuffledDI-diInf-replica-9-long.csv.gz](https://www.junminghuang.com/disrupt/data-stat/di-shuffledDI-diInf-replica-9-long.csv.gz) | 23.8 MB | 427,944 | `8bdd99711d95e332369864c24ba1e66df38fe5066376a65a449a44e7d8a4b344` |

## data-stat: merged-c tables

Citation-stratified curves and slopes (Figures 3 and 4) and the cohort check.

| File | Size | Rows | sha256 |
|---|---|---|---|
| [data-stat/cohort-check.csv](https://www.junminghuang.com/disrupt/data-stat/cohort-check.csv) | 0.4 KB | 3 | `6bd678b0594efa8ab856033f6dcaff454290e00aba97e9d9be1bc0213c490669` |
| [data-stat/extra-slopes.csv](https://www.junminghuang.com/disrupt/data-stat/extra-slopes.csv) | 1.6 KB | 18 | `16d10a97c3512862ddcd620500547f28d5fcf1be8787575ae19932371a169856` |
| [data-stat/merged-groups-curves-vs-reflen.csv](https://www.junminghuang.com/disrupt/data-stat/merged-groups-curves-vs-reflen.csv) | 72.0 KB | 780 | `a2ff61b61dcd71ecc9d2c99db96f9dea4deaa12ecd37176cd156e4fa4eddcb8f` |
| [data-stat/merged-groups-curves-vs-teamsize.csv](https://www.junminghuang.com/disrupt/data-stat/merged-groups-curves-vs-teamsize.csv) | 13.6 KB | 150 | `6ee97a96baa466accb20a2f5ac57b1e66beb2d9cdbc0e32d9d7ddad899f76eaa` |
| [data-stat/merged-groups-definition.csv](https://www.junminghuang.com/disrupt/data-stat/merged-groups-definition.csv) | 0.3 KB | 5 | `a2f30902112f4390318ce68c72d0c78406126bc105e665712c59bf517294189f` |
| [data-stat/merged-groups-slopes.csv](https://www.junminghuang.com/disrupt/data-stat/merged-groups-slopes.csv) | 4.0 KB | 30 | `ef943f4a0efed316f15860a3be30007b76567f5b40815b39ab2c6542d2ae1668` |

## data-stat: Stage H2 benchmark validation

AUC and ROC of DI, 1D, weighted 1D, reference count and citations against the six benchmarks; one folder per citation window and one for the reflen >= 10 sample.

| File | Size | Rows | sha256 |
|---|---|---|---|
| [data-stat/window-10y/stageH2-auc.csv](https://www.junminghuang.com/disrupt/data-stat/window-10y/stageH2-auc.csv) | 5.2 KB | 42 | `e9c3df3f49df18a6acbe2183221cbc51a3a4a1c384fed0cdaf658ad67f7872bf` |
| [data-stat/window-10y/stageH2-positives-aps_milestones.csv](https://www.junminghuang.com/disrupt/data-stat/window-10y/stageH2-positives-aps_milestones.csv) | 39.8 KB | 291 | `4057c83927bb3512cee738caf7d38b9952583efe759cc884ed0d95ae0ae69d6c` |
| [data-stat/window-10y/stageH2-positives-cs_test_of_time.csv](https://www.junminghuang.com/disrupt/data-stat/window-10y/stageH2-positives-cs_test_of_time.csv) | 43.4 KB | 319 | `be430566197b09a22ea7eed4361bd80f9c1ea1b376ef64afe1949a0644b7b19f` |
| [data-stat/window-10y/stageH2-positives-lasker.csv](https://www.junminghuang.com/disrupt/data-stat/window-10y/stageH2-positives-lasker.csv) | 15.1 KB | 109 | `68775e2a3aba4effdd4349e75141265f5a0e2ffad34657aa59e9951f255a8150` |
| [data-stat/window-10y/stageH2-positives-nobel.csv](https://www.junminghuang.com/disrupt/data-stat/window-10y/stageH2-positives-nobel.csv) | 76.6 KB | 574 | `f170699ae1069d780a8d01bc1f0be290adb355900e36cf90d9d004e9580192dc` |
| [data-stat/window-10y/stageH2-positives-science_breakthrough.csv](https://www.junminghuang.com/disrupt/data-stat/window-10y/stageH2-positives-science_breakthrough.csv) | 45.0 KB | 325 | `0a66e6566a636a979e9991fdc860a2e885a6bd30119314bb0ea02332b6f65e58` |
| [data-stat/window-10y/stageH2-positives-turing_award.csv](https://www.junminghuang.com/disrupt/data-stat/window-10y/stageH2-positives-turing_award.csv) | 7.2 KB | 54 | `f76adc0a8c99dc7c382a3d5532e55e36001acdbd6f639fb1465fcfbcc147ab08` |
| [data-stat/window-10y/stageH2-roc.csv.gz](https://www.junminghuang.com/disrupt/data-stat/window-10y/stageH2-roc.csv.gz) | 190.8 KB | 19,072 | `142527b316da07ffb44b9cef00a5c9ef80e98f3f829704ec6936cf5e66253ca3` |
| [data-stat/window-10y/stageH2-sample-ledger.csv](https://www.junminghuang.com/disrupt/data-stat/window-10y/stageH2-sample-ledger.csv) | 1.2 KB | 28 | `40085f2949cec57b2a0fc466c5d0c1f30d988c8b83520700c45e1deb8d2660a2` |
| [data-stat/window-20y/stageH2-auc.csv](https://www.junminghuang.com/disrupt/data-stat/window-20y/stageH2-auc.csv) | 5.2 KB | 42 | `5bc622004b952eef55a84a7e3175e216bfa69dc0dd1aa5bb364664582abb354b` |
| [data-stat/window-20y/stageH2-positives-aps_milestones.csv](https://www.junminghuang.com/disrupt/data-stat/window-20y/stageH2-positives-aps_milestones.csv) | 39.9 KB | 291 | `cafbb80eda2a1a51727dec5058b14f731c1341f9aa30efcb88cfd44a571642da` |
| [data-stat/window-20y/stageH2-positives-cs_test_of_time.csv](https://www.junminghuang.com/disrupt/data-stat/window-20y/stageH2-positives-cs_test_of_time.csv) | 43.5 KB | 319 | `5f627979d9ad8d627960ed6556f8c9010accb433c9900168f22e73d3d307b516` |
| [data-stat/window-20y/stageH2-positives-lasker.csv](https://www.junminghuang.com/disrupt/data-stat/window-20y/stageH2-positives-lasker.csv) | 15.1 KB | 109 | `7f7aa2364596210cb137b56f2e38a89143af7adf880943f8587dc2bc31d14470` |
| [data-stat/window-20y/stageH2-positives-nobel.csv](https://www.junminghuang.com/disrupt/data-stat/window-20y/stageH2-positives-nobel.csv) | 76.7 KB | 574 | `f943dec1186e582897132da87e928e5b12e021f2640d2e634f3c105b179fe9bb` |
| [data-stat/window-20y/stageH2-positives-science_breakthrough.csv](https://www.junminghuang.com/disrupt/data-stat/window-20y/stageH2-positives-science_breakthrough.csv) | 45.1 KB | 325 | `410a999180bc25ca2d63085c4405269d78d07a85c6b63fbe16520c1993f62c3f` |
| [data-stat/window-20y/stageH2-positives-turing_award.csv](https://www.junminghuang.com/disrupt/data-stat/window-20y/stageH2-positives-turing_award.csv) | 7.3 KB | 54 | `dff24facceb42f0575d7acc18e67b47f6dc02731f47b8d281cdbdcbbf6fd50b0` |
| [data-stat/window-20y/stageH2-roc.csv.gz](https://www.junminghuang.com/disrupt/data-stat/window-20y/stageH2-roc.csv.gz) | 155.1 KB | 16,118 | `1c6d67e2be571e6de1566ad2a749baedbb1faa8e79b7cb05be3eb81051986176` |
| [data-stat/window-20y/stageH2-sample-ledger.csv](https://www.junminghuang.com/disrupt/data-stat/window-20y/stageH2-sample-ledger.csv) | 1.2 KB | 28 | `3f066b9804331c394ffea32c4cb2510cc368276a0f00f27ad431d21709a45fc9` |
| [data-stat/window-2y/stageH2-auc.csv](https://www.junminghuang.com/disrupt/data-stat/window-2y/stageH2-auc.csv) | 5.1 KB | 42 | `0606b562f11d72b776e4ad915ca7f9d3da48dea9c03230c690d3bac548b5a011` |
| [data-stat/window-2y/stageH2-positives-aps_milestones.csv](https://www.junminghuang.com/disrupt/data-stat/window-2y/stageH2-positives-aps_milestones.csv) | 39.8 KB | 291 | `6b2dd7ccf4502db6040ea6023e72d303437bc81156ebfa8dbcb6744cde0bff6c` |
| [data-stat/window-2y/stageH2-positives-cs_test_of_time.csv](https://www.junminghuang.com/disrupt/data-stat/window-2y/stageH2-positives-cs_test_of_time.csv) | 43.2 KB | 319 | `00ac60766b4ef874b0e7f698eb1ddc94ba0dce09d3d6d5bd14e4ae2958ec467c` |
| [data-stat/window-2y/stageH2-positives-lasker.csv](https://www.junminghuang.com/disrupt/data-stat/window-2y/stageH2-positives-lasker.csv) | 15.1 KB | 109 | `65bc26e7d410c7b49ebec027946332ab1f9134602428d9eedc41226c4aac8a9f` |
| [data-stat/window-2y/stageH2-positives-nobel.csv](https://www.junminghuang.com/disrupt/data-stat/window-2y/stageH2-positives-nobel.csv) | 76.0 KB | 574 | `d753d35a2237b1b63c9bbd01bd2606be61fee747b73b0bf9a194e2136b2d49ef` |
| [data-stat/window-2y/stageH2-positives-science_breakthrough.csv](https://www.junminghuang.com/disrupt/data-stat/window-2y/stageH2-positives-science_breakthrough.csv) | 44.9 KB | 325 | `c9955994e44228a195378a5ffffd666f251005b09cddc31c858fda529a77244c` |
| [data-stat/window-2y/stageH2-positives-turing_award.csv](https://www.junminghuang.com/disrupt/data-stat/window-2y/stageH2-positives-turing_award.csv) | 7.1 KB | 54 | `69f3d30bc9685b2b0959448ae4aef66acdbeaae4dbc484ad9a521ed3609de3d1` |
| [data-stat/window-2y/stageH2-roc.csv.gz](https://www.junminghuang.com/disrupt/data-stat/window-2y/stageH2-roc.csv.gz) | 175.9 KB | 18,124 | `4a8cb9f1946c331e3af504fe665e5d0224440b99af77da386591d13d691737cd` |
| [data-stat/window-2y/stageH2-sample-ledger.csv](https://www.junminghuang.com/disrupt/data-stat/window-2y/stageH2-sample-ledger.csv) | 1.2 KB | 28 | `1c4d2e8523ecb88b66fe7bb1efa28c711c70c185e1b11d9b2d2e5f12d8d63635` |
| [data-stat/window-30y/stageH2-auc.csv](https://www.junminghuang.com/disrupt/data-stat/window-30y/stageH2-auc.csv) | 5.0 KB | 42 | `a4bf66187f7ebae2dbffa09a61756022f5088d288d4070bd52d6e1f02d81bc6c` |
| [data-stat/window-30y/stageH2-positives-aps_milestones.csv](https://www.junminghuang.com/disrupt/data-stat/window-30y/stageH2-positives-aps_milestones.csv) | 40.0 KB | 291 | `063024e4240e64e920e7121d174758d6f3ab5ac008d90320458c8617251212f4` |
| [data-stat/window-30y/stageH2-positives-cs_test_of_time.csv](https://www.junminghuang.com/disrupt/data-stat/window-30y/stageH2-positives-cs_test_of_time.csv) | 43.6 KB | 319 | `eba02000cf36dadf13a2dc03bf7698ecc8a11d13ff47a137f727b9b45adf4466` |
| [data-stat/window-30y/stageH2-positives-lasker.csv](https://www.junminghuang.com/disrupt/data-stat/window-30y/stageH2-positives-lasker.csv) | 15.2 KB | 109 | `cc604befc74b2a81e6edb4fc3dd4879336a36277a29755a4b6315f35eb47cad7` |
| [data-stat/window-30y/stageH2-positives-nobel.csv](https://www.junminghuang.com/disrupt/data-stat/window-30y/stageH2-positives-nobel.csv) | 76.8 KB | 574 | `6258496aa2c7b5cf7eb548f2b65fbefdb51a88b53c2ac22d8f482e184bf27b3d` |
| [data-stat/window-30y/stageH2-positives-science_breakthrough.csv](https://www.junminghuang.com/disrupt/data-stat/window-30y/stageH2-positives-science_breakthrough.csv) | 45.3 KB | 325 | `8bee7d6a06521021b6c6b887926d9ad47ef715ff93fbb5bc10cbdf3b8c471fca` |
| [data-stat/window-30y/stageH2-positives-turing_award.csv](https://www.junminghuang.com/disrupt/data-stat/window-30y/stageH2-positives-turing_award.csv) | 7.3 KB | 54 | `13d2ff852bb9044964e3eaee736d4596bc79a2a26032320dac362849cc963685` |
| [data-stat/window-30y/stageH2-roc.csv.gz](https://www.junminghuang.com/disrupt/data-stat/window-30y/stageH2-roc.csv.gz) | 101.4 KB | 10,938 | `f71418b11156522edcf9e73870876f31ae7f8e4448e23853dc98483164754a11` |
| [data-stat/window-30y/stageH2-sample-ledger.csv](https://www.junminghuang.com/disrupt/data-stat/window-30y/stageH2-sample-ledger.csv) | 1.2 KB | 28 | `3c64ffb0b4cd97b7c654202b2150cf16373191559a348e861012be924f3d787f` |
| [data-stat/window-5y/stageH2-auc.csv](https://www.junminghuang.com/disrupt/data-stat/window-5y/stageH2-auc.csv) | 5.0 KB | 42 | `bf3273542ee7412631b083f08e080085a6d0cbec28c2af93d2940ee546ec5f1f` |
| [data-stat/window-5y/stageH2-positives-aps_milestones.csv](https://www.junminghuang.com/disrupt/data-stat/window-5y/stageH2-positives-aps_milestones.csv) | 39.8 KB | 291 | `1d232d464662cd5ab157e7e527db99887a233003346c51415fc1916dc10813a3` |
| [data-stat/window-5y/stageH2-positives-cs_test_of_time.csv](https://www.junminghuang.com/disrupt/data-stat/window-5y/stageH2-positives-cs_test_of_time.csv) | 43.3 KB | 319 | `ecf60d98af76e4617dbf3bb51bf94cfaf2ac4bab0e5848c28c3d86fdfba9d1b6` |
| [data-stat/window-5y/stageH2-positives-lasker.csv](https://www.junminghuang.com/disrupt/data-stat/window-5y/stageH2-positives-lasker.csv) | 15.1 KB | 109 | `336601d0ec8a6e934b9c8e25976dab48150e79f8283e55f9cbf37cbafa063ae7` |
| [data-stat/window-5y/stageH2-positives-nobel.csv](https://www.junminghuang.com/disrupt/data-stat/window-5y/stageH2-positives-nobel.csv) | 76.3 KB | 574 | `e589ddf72b697db094f5d2e241a297fa8c642e1f8aeec4868db4943b8e08c17e` |
| [data-stat/window-5y/stageH2-positives-science_breakthrough.csv](https://www.junminghuang.com/disrupt/data-stat/window-5y/stageH2-positives-science_breakthrough.csv) | 44.9 KB | 325 | `a8dc2c4e9b1e8cadf5f84f98f1826880fca461bd1036b2a9436d10c57c32012c` |
| [data-stat/window-5y/stageH2-positives-turing_award.csv](https://www.junminghuang.com/disrupt/data-stat/window-5y/stageH2-positives-turing_award.csv) | 7.2 KB | 54 | `aa977c16b2ce47022143a731e77159d51d3fdc969134670309fb050a50952964` |
| [data-stat/window-5y/stageH2-roc.csv.gz](https://www.junminghuang.com/disrupt/data-stat/window-5y/stageH2-roc.csv.gz) | 183.8 KB | 18,834 | `3e3cc0885449bf6852927492d95067b90d7906b1026e1ebd540482d997b5904e` |
| [data-stat/window-5y/stageH2-sample-ledger.csv](https://www.junminghuang.com/disrupt/data-stat/window-5y/stageH2-sample-ledger.csv) | 1.2 KB | 28 | `37ff28ea81ffc6d6798400248f15f17fbeebc9b0195732802254783baf72653e` |
| [data-stat/window-unrestricted-ref10/stageH2-auc.csv](https://www.junminghuang.com/disrupt/data-stat/window-unrestricted-ref10/stageH2-auc.csv) | 5.2 KB | 42 | `5b67696d8724aa51694ac9f5a817d70a82df3a7cf4b02be056f5adff9dc88410` |
| [data-stat/window-unrestricted-ref10/stageH2-positives-aps_milestones.csv](https://www.junminghuang.com/disrupt/data-stat/window-unrestricted-ref10/stageH2-positives-aps_milestones.csv) | 40.0 KB | 291 | `327a8b6f461c33efd78a285e22817d9ed8f060c7adfd5922b6ea748a46496879` |
| [data-stat/window-unrestricted-ref10/stageH2-positives-cs_test_of_time.csv](https://www.junminghuang.com/disrupt/data-stat/window-unrestricted-ref10/stageH2-positives-cs_test_of_time.csv) | 43.5 KB | 319 | `81005126d61baca8b3ce9d2a0478f82b967dcdcdc3edde0affc787b510f50936` |
| [data-stat/window-unrestricted-ref10/stageH2-positives-lasker.csv](https://www.junminghuang.com/disrupt/data-stat/window-unrestricted-ref10/stageH2-positives-lasker.csv) | 15.1 KB | 109 | `bf0098a99ecb024561271fcc3e1eb4b89faa256eab5cf30a5036b90b98ab03e3` |
| [data-stat/window-unrestricted-ref10/stageH2-positives-nobel.csv](https://www.junminghuang.com/disrupt/data-stat/window-unrestricted-ref10/stageH2-positives-nobel.csv) | 77.3 KB | 574 | `50154ddca79d7ea52f9bc41730378f5bd29f2083a7a59d837acdb7c651680b80` |
| [data-stat/window-unrestricted-ref10/stageH2-positives-science_breakthrough.csv](https://www.junminghuang.com/disrupt/data-stat/window-unrestricted-ref10/stageH2-positives-science_breakthrough.csv) | 45.0 KB | 325 | `d041decfa9b9876d0c54495ec6da52b3c7847d76e797e8adb15e3426e0998a20` |
| [data-stat/window-unrestricted-ref10/stageH2-positives-turing_award.csv](https://www.junminghuang.com/disrupt/data-stat/window-unrestricted-ref10/stageH2-positives-turing_award.csv) | 7.3 KB | 54 | `c94f3295549ea32a6f11cf98560b83de6d01dfda27e6c4b5070f0d2beef96768` |
| [data-stat/window-unrestricted-ref10/stageH2-roc.csv.gz](https://www.junminghuang.com/disrupt/data-stat/window-unrestricted-ref10/stageH2-roc.csv.gz) | 154.6 KB | 15,908 | `c9fae801a13c4e12b5e2c49d9fa6358f8285da083072e98ba7a270cda6e6238b` |
| [data-stat/window-unrestricted-ref10/stageH2-sample-ledger.csv](https://www.junminghuang.com/disrupt/data-stat/window-unrestricted-ref10/stageH2-sample-ledger.csv) | 1.3 KB | 28 | `d2035de4081cf500eb772cac4ed259c1e4013de027f9f58ff32ef6a636c026ef` |
| [data-stat/window-unrestricted/stageH2-auc.csv](https://www.junminghuang.com/disrupt/data-stat/window-unrestricted/stageH2-auc.csv) | 5.2 KB | 42 | `982f4aab2ce53917466767ecec3ab0945438a77a545292a7ff74638e41c25308` |
| [data-stat/window-unrestricted/stageH2-positives-aps_milestones.csv](https://www.junminghuang.com/disrupt/data-stat/window-unrestricted/stageH2-positives-aps_milestones.csv) | 39.9 KB | 291 | `eff005606f9a6dd8b818fcae0111b7e6bd7be5f882bac813e4e6a8ae35d95ee8` |
| [data-stat/window-unrestricted/stageH2-positives-cs_test_of_time.csv](https://www.junminghuang.com/disrupt/data-stat/window-unrestricted/stageH2-positives-cs_test_of_time.csv) | 43.5 KB | 319 | `7c1655dbc549e9f9f21b053ebacda13bbbfb8f9159711774e09990613f1a2c7e` |
| [data-stat/window-unrestricted/stageH2-positives-lasker.csv](https://www.junminghuang.com/disrupt/data-stat/window-unrestricted/stageH2-positives-lasker.csv) | 15.1 KB | 109 | `02cb70f3c160bc2fc2a0fd95bba8a6b53cf6d0e5f46b72ddc2309bd29c62fdfb` |
| [data-stat/window-unrestricted/stageH2-positives-nobel.csv](https://www.junminghuang.com/disrupt/data-stat/window-unrestricted/stageH2-positives-nobel.csv) | 77.1 KB | 574 | `f265b05f63292685b1e12c8464951d153902b9d936ce79fc8382117588f0540f` |
| [data-stat/window-unrestricted/stageH2-positives-science_breakthrough.csv](https://www.junminghuang.com/disrupt/data-stat/window-unrestricted/stageH2-positives-science_breakthrough.csv) | 45.0 KB | 325 | `1db01c6164c56dfd75e93b3da40326250c0822800ec262346dc30568e240f93a` |
| [data-stat/window-unrestricted/stageH2-positives-turing_award.csv](https://www.junminghuang.com/disrupt/data-stat/window-unrestricted/stageH2-positives-turing_award.csv) | 7.3 KB | 54 | `8b5d9cc15a94fde494a91c570d33ce227e897477826965033ce19b721bf98daa` |
| [data-stat/window-unrestricted/stageH2-roc.csv.gz](https://www.junminghuang.com/disrupt/data-stat/window-unrestricted/stageH2-roc.csv.gz) | 192.0 KB | 19,714 | `bb94917ea24beacac08feb89cb7fe6fc3c1fbf183edc9bada05c0e3140717b7f` |
| [data-stat/window-unrestricted/stageH2-sample-ledger.csv](https://www.junminghuang.com/disrupt/data-stat/window-unrestricted/stageH2-sample-ledger.csv) | 1.3 KB | 28 | `8d7ed5f3dcc665b0011252dc97e8132b349c4852f892ed90539606221fb604d6` |

## data-stat: award team-size statistics

Team sizes of award-winning papers vs their domain x decade cohort (Figure 1a).

| File | Size | Rows | sha256 |
|---|---|---|---|
| [data-stat/award-teamsize-by-group.csv](https://www.junminghuang.com/disrupt/data-stat/award-teamsize-by-group.csv) | 28.8 KB | 389 | `6e87c41d37a8be38d75f23ac8446b1a40d1eb682619be308d8d70823ab343441` |
| [data-stat/award-teamsize-papers.csv](https://www.junminghuang.com/disrupt/data-stat/award-teamsize-papers.csv) | 242.7 KB | 3,794 | `f4cdd839e56e6c242874a1b6f1f8fbf95ac75c424444e74269910c20f13e82f5` |
| [data-stat/award-teamsize-summary.csv](https://www.junminghuang.com/disrupt/data-stat/award-teamsize-summary.csv) | 1.6 KB | 8 | `3fc4af3157f7dd37496d22b2b9cd414fbbc2f0159a730985d27594bf5afae377` |
