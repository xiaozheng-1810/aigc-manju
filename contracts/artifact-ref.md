# 产物引用与指纹规范（contracts v1.0）

## ref:// 格式

```
ref://<artifactType>/<runNo>/<stepKey>
```

- `artifactType`：小写字母/数字/下划线/连字符，如 `script`、`storyboard`、`image`、`video`、`film`
- 同一 ref 修订一次多一个版本，`(ref_uri, version)` 唯一（`artifact_version.uk_ref_ver`）
- 下游任务信封只带 ref，不带正文；正文由运行时按 ref + 最新版本从产物库读取
- 文件类产物本体落 `data/runs/<runNo>/<stepKey>/`，按 run 隔离，历史 run 不覆盖；`content` 里放 `{path, ...}` 元数据

## canonical JSON（跨语言指纹口径，Java/Python 必须一致）

对任意 JSON 值做规范化序列化，再算 sha256（hex 小写）：

1. 对象键按 Unicode 码点升序排序（递归所有层级）
2. 无多余空白：分隔符固定为 `,` 和 `:`
3. **非 ASCII 字符原样输出 UTF-8，不做 \\uXXXX 转义**
   - Python：`json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)`
   - Java：Jackson `ObjectMapper` 开 `SerializationFeature.ORDER_MAP_ENTRIES_BY_KEYS`，默认紧凑输出、不转义非 ASCII
4. 数字建议只用整数与一位小数（时长 0.5 步进）；避免高精度浮点进入指纹对象
5. `sha256` 输入是上述字符串的 UTF-8 字节

## 两个指纹

| 指纹 | 对象 | 用途 |
|---|---|---|
| `payload_fp` | 整个 ResultEnvelope（canonical JSON） | `wf_event.uk_task_event(task_id, event_type, payload_fp)` 去重，重复回执直接丢弃 |
| `content_fp` | 单个 artifact 的 `content` | `artifact_version.content_fp`；也是幂等键的"上游产物指纹"输入 |

## 幂等键派生（Java 侧唯一实现）

```
idempotencyKey = sha256_hex( runNo + "|" + stepKey + "|" + revisionNo + "|" + upstreamFp )
upstreamFp     = sha256_hex( join(",", 上游各产物最新版本 content_fp 按 refUri 排序) )   # 无上游时为空串
taskId         = "t-" + idempotencyKey[0:12]
```

重试（同一步骤同一修订轮次、上游未变）派生出同一个 key；`wf_step.uk_idem` 与 `gen_task.uk_idem` 兜底防重。

## 信封传输

- 子进程 stdin 一行任务信封 JSON（UTF-8，无 BOM），stdout 一行结果信封 JSON
- 日志走 stderr；stdout 除结果信封外不得输出任何内容
- schemaVersion 不匹配（≠"1.0"）双侧都直接拒绝