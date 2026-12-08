# 社区拼布展装框与交展服务

社区文化中心举办一日拼布展。教师从布片标签和毫米尺抄录实物号及具名量边，编排员把选定布片排进展框，布置员持冻版清单逐片装夹。收展员按当前实装交展，换班人员凭交展号核对签发时的实装出处。

## 运行

需要 Python 3.11，使用标准库和 SQLite。命令在项目根目录执行。

```sh
python3 -B -m app.display.service init --db exhibit.sqlite3 --samples
python3 -B -m app.display.service serve --db exhibit.sqlite3 --port 8080
```

`init --samples` 补齐 `data/inventory.json` 中缺失的布片和展框。同编号本地维护记录继续生效。登记编号按布片、展框各自区分。服务在 `127.0.0.1` 监听，启动行以 JSON 报告监听端口。端口传 `0` 由系统分配。

```sh
python3 -B check_project.py
python3 -B -m tests.test_workflow
```

第一条通过项目运行入口执行完整回归。第二条用隔离数据库和环回 HTTP 演示，从读取量边开始，经过预览、冻结、领单、装夹、补件、签交、卸框重装，再启动服务并复领原件。任一演示断言失败均返回非零状态。

## JSON API

请求体使用 UTF-8 JSON 对象，字段名区分大小写，面向使用 `front` 或 `back`。业务字符串去首尾空白，额外字段不参与业务判断。路径中的实物编号可按单段做 URL 编码。成功响应为 200，失败响应有 `error` 字段及适用的业务细节。字段类型、无效值和格式错误为 400，未知资源为 404，业务冲突为 409。

### 1. 登记实物

`POST /materials` 按 `kind` 接受布片或展框，返回登记规格。布片的 `height_mm` 与每条 `length_mm` 均为正整数，边名唯一，`width_edge` 引用已列出的量边。展框的 `inner_width_mm` 为正整数，`faces` 非空且唯一，`clamps` 按物理位置登记且编号唯一。已有同类实物编号返回 409。

```json
{"kind":"piece","piece_id":"P","color":"indigo","height_mm":120,"width_edge":"hem","edges":[{"name":"hem","length_mm":80},{"name":"selvage","length_mm":120}]}
```

```json
{"kind":"frame","frame_id":"F","inner_width_mm":190,"faces":["front","back"],"clamps":["left","right"]}
```

`GET /materials/piece/{id}` 和 `GET /materials/frame/{id}` 返回当前登记规格。

### 2. 预览并冻结行式铺面

`POST /layouts` 按 `pieces` 顺序摆放，逐片从指定具名量边取宽。计算使用整数和半开区间 `[start_mm,end_mm)`。第一片从 0 开始，下一片从前一片右端加间距开始，总占宽为最后一片的右端。正反面共用横向尺寸。`gap_mm` 可以为零。清单为空、重复布片、无效间距或非布尔 `freeze` 为 400。展框拒绝目标面、超出内宽或冻结时夹位不足为 409。

```json
{"frame_id":"EXACT","pieces":[{"piece_id":"Z","target_face":"front"},{"piece_id":"A","target_face":"back"}],"gap_mm":10,"freeze":true}
```

从样例取得 Z 的 80 毫米和 A 的 100 毫米。上例返回 `[0,80)` 和 `[90,190)`，`total_width_mm` 为 190。`NARROW` 内宽为 189 且只许可正面，用两片正面及同样间距试办会返回超宽。把间距改为 9 可预览。`freeze: false` 保存独立草稿，`freeze: true` 生成独立冻版。`GET /layouts/{id}` 返回原片区及所用展框、布片规格快照。

### 3. 领布置单

`POST /checklists` 接收 `release_id`、`claimant`、`issue_id`。响应含 `checklist` 和 `receipt`。布片按冻版顺序分别使用冻版展框的前几个夹位。清单保留冻版号、展框、承领者及每片的夹位、目标面与毫米片区。草稿号返回 409。按相同 `issue_id` 和相同参数重投可复领原单，改参返回 409。`GET /checklists/{id}` 单独读取固定清单。

### 4. 装框和卸框

`POST /mounts` 接收 `checklist_id`、`piece_id`、`clamp_id`、`actual_face`、`request_id`。申报须与固定清单行相符，且物理展框夹位空闲。一个物理夹位只容纳一份当前实装，同一展框各布置单共享这项限制。响应含 `receipt`、`installation`、`current`。首次成功时二者所指的实装一致。按原号复领时 `installation` 保留首次实装，`current` 反映此刻该位置的实装，空位返回 `null`。

`POST /mounts/{id}/remove` 接收 `request_id`，按路径中的原实装号卸框，响应含 `receipt` 和 `removal`。未知实装为 404。使用新号卸已经关闭的实装返回 409，当前占位保持。装卸请求号按动作分别使用，相同动作同号改参返回 409。

`GET /frames/{id}/mounts` 按夹位编号返回当前实装。`GET /mounts/{id}` 读取实装原据，`GET /mounts/{id}/removal` 读取对应卸框原据。

### 5. 签交和复领

`POST /handovers` 接收 `checklist_id` 和 `operation_id`。服务按固定清单逐片核对展框、夹位、布片、实际面及清单出处。缺件返回 409 和按清单顺序排列的 `missing_pieces`，本次未签发。齐件时返回固定 `handover_id`、原清单和冻版号，以及每片的实装号、装框请求号、夹位、实际面和片区。交展件和该布置单的核销关联同时保存。

同号同参复领原件，改参返回 409。`GET /handovers/{id}` 按原号读取签发快照。`GET /checklists/{id}/closeouts` 返回签交核销记录。签交后的原清单仍能复领、卸框和重装。

### 6. 整缝扫样

`POST /seam-scans` 接收 `checklist_id`、`request_id`。固定清单须恰为两片且均按该单在位，响应含 `scan_id`、`checklist_id` 和按清单顺序排列的原实装 `mount_ids`。两片未齐、清单片数不为两片或同一展框已有尚未报完的扫描返回 409。

`POST /seam-scans/{scan_id}/end` 接收 `request_id`、`sample_id`，完扫回报 `status` 为 `valid` 或 `interrupted`，并带 `sample_id`。`GET /seam-scans/{scan_id}` 读取状态：`scanning` 未完扫且未中断，`valid` 为有效完扫，`interrupted` 为扫样已失格；已报完扫时同时返回 `sample_id`。

本工程公布的口径为**通行口径**：扫描期间可以正常卸夹，但任一原实装首次成功卸下即令该次扫样永久失格，即使随后以原面夹回原位也仍为 `interrupted`。完扫后才开始的卸夹或重装不改变既有完扫结果，其他夹位的装卸照常。

`POST /handovers` 可带 `scan_id`。只有同一清单的有效完扫才确立签交资格：尚未完扫且未中断返回 202，已中断或扫样与清单不符返回 409，均不签发也不核销。有效完扫按开扫时的两条原实装签发并核销，即使布片此后已卸下或重装。成功开扫、完扫和扫样签交均按原请求号同参复领原件；扫样签交的同参判断包含有无 `scan_id` 及其值。普通签交不带扫样字段，行为不变。

## 状态和业务回归

素材、铺面、布置单、实装和交展各自保存所属事实。请求在 SQLite 事务内校验并提交。已签交的快照保留签发原件，现场人员从当前占位查询现况。

- `tests/test_materials.py` 覆盖登记校验、样例补缺和本地规格保留。
- `tests/test_layout.py` 覆盖量边选取、逆编号顺序、恰好装满、超宽、重新预览与冻版隔离。
- `tests/test_dispatch.py` 覆盖禁止草稿领单、旧冻版定位与同号复领。
- `tests/test_mount.py` 覆盖申报核对、跨单夹位冲突、旧实装保护以及首执和当前事实的区别。
- `tests/test_handover.py` 覆盖缺片、异单实装、卸后再装、核销和重开后复领。
- `tests/test_scan.py` 覆盖开扫条件、同框独占、通行口径的永久失格、202/409 不签交、原实装签交及同号复领。
- `tests/test_workflow.py` 串联同一展样，用独立手算片区和各次实际装框响应核对签交及后续读回。
