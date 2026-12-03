# Excel 导入预览确认实施记录

> 对照：P5-A（预览确认 + ZIP + 批次）  
> Alembic：`20261124_0024`（`question_import_batches`）  
> 日期：2026-11-24

## 已落地

| 项 | 说明 |
|---|---|
| `POST /questions/import/excel/preview` | 解析 `.xlsx` / `.zip`；坏行可跳过；指纹重复标注；创建导入批次 |
| 多工作表 | 官方按题型分表（单选/多选/判断/填空/编程/问答；选项/填空横填）+ 可选「编程用例 / 问答评分」；仍兼容旧「题目」单表 +「选项 / 填空答案」明细 |
| 内嵌配图 | 「题干图片」列：单元格内图片（WPS/Excel DISPIMG + `xl/cellimages.xml`）与浮动图片（drawing）均按行提取入库为 `asset://` |
| ZIP 配图 | 备选：`questions.xlsx` + `assets/*` → `asset://`（DB 二进制） |
| 导入批次 | `question_import_batches`；列表/详情/取消；错误 XLSX 下载；确认回写成功/审核数 |
| 前端 | 确认页带 `batch_id`；`/admin/questions/import/batches` 批次页；菜单「导入批次」 |
| 直连导入 | `POST /questions/import` 仍为全有或全无（仅 xlsx，兼容） |

## 验证

- `alembic upgrade head` → `20261124_0024`
- `pytest tests/test_question_import.py` → 含 preview/commit/批次/ZIP/多表合并

## 仍未做（后续 P5-A）

异步大文件、更新原题/版本策略。
