# 整缝扫样的办理约定

扫头和收展员各自提交请求。扫头在展框开始扫描和实际扫完时上报，收展员可等到布置员卸框后再提交所收到的扫样号。现场先后以服务受理的开扫、完扫与装卸为准。

| 入口 | 请求与成功回报 |
| --- | --- |
| `POST /seam-scans` | 交 `checklist_id`、`request_id`。两片均按该清单在位时，回 `scan_id`、`checklist_id`、`mount_ids`。原实装号按清单顺序排列。两片未齐、清单片数与扫样不符或同框已有尚未报完的扫描时返回 409。 |
| `POST /seam-scans/{scan_id}/end` | 扫头实际结束时交 `request_id`、`sample_id`。回 `scan_id`、`checklist_id`、`mount_ids`、`sample_id` 和 `status`。完扫回报的 `status` 为 `valid` 或 `interrupted`。 |
| `GET /seam-scans/{scan_id}` | 回 `scan_id`、`checklist_id`、`mount_ids` 和 `status`。`scanning` 表示未完扫且未中断，`valid` 表示有效完扫，`interrupted` 表示扫样已失格。已报完扫时同时返回 `sample_id`。 |
| `POST /handovers` | 在原字段上可带 `scan_id`。有效完扫签出的原件增加 `scan_id` 和 `sample_id`，原 `lines` 使用完扫所据的两条实装。沿 `GET /handovers/{id}` 可取回同一原件。 |

成功的开扫号和完扫号分别按动作使用。完扫号的参数包含路径中的 `scan_id` 和请求的 `sample_id`。扫样签交沿用 `operation_id`，有无 `scan_id` 及其值均参与同参判断。各写入口的编号字段沿用 README 的字符串规则。普通签交仍使用原回报。完扫后开始的卸夹或重装保持既有完扫结果。通行口径下，扫中已成功卸下任一原实装时可立即查到 `interrupted`，后续报告实际结束即可结束本次在办扫描。

## 扫头和收展交班示例

1. 在样例展框 `EXACT` 用同一张两片清单装好 Z 和 A。扫头发送 `POST /seam-scans`，请求体为 `{"checklist_id":"<领回的清单号>","request_id":"open-scan"}`。沿用响应中的 `scan_id` 和两条原实装号。布置员此时请求卸下 Z。保持口径拒绝首次卸夹。通行口径允许卸下，Z 即使在完扫前以原面夹回原位，后续完扫和查询仍显示 `interrupted`。
2. 另一次扫描全程保持两条原实装，扫头先向 `POST /seam-scans/{scan_id}/end` 发送 `{"request_id":"end-scan","sample_id":"sample-before-unclip"}`，得到 `valid`。布置员再卸下 Z。收展员随后首次向 `POST /handovers` 发送 `{"checklist_id":"<领回的清单号>","operation_id":"sign-late","scan_id":"<完扫的扫样号>"}`。签件列出 `sample-before-unclip` 和开扫时的两条原实装，核销读回包含该签件。

`seam_scan_rehearsal.py` 可在扫样功能完成后串联上述事件。运行 `python3 -B seam_scan_rehearsal.py hold` 演练保持口径，或用 `pass` 演练通行口径。参数对应交付中公布的口径。本工程公布的口径为通行口径，因此 `pass` 演练应通过；`hold` 演练与该口径不符，仅保留作对照。

根目录的 `.pointwise-runtime.json` 提供本地 API 的启动、就绪检查、原业务回归和原业务演示。启动在环回地址提供样例展框，就绪入口为 `/materials/frame/EXACT`。
