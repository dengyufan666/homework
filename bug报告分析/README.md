# requests 库 Bug 报告规律分析

《开源软件基础》2026 年大作业——开源软件仓库规律分析方向。本项目对 Python 流行 HTTP 库
`psf/requests` 的 4208 条 issue（已剔除 Pull Request）做全量采集、清洗入库、多维统计与可视化，
总结其 bug 报告在时间演化、生命周期、标签、文本、社区互动和提交者结构上的规律。

同时按课程“鼓励使用 libcst/ast/pysnooper/z3-solver 等库实现程序静态/动态分析工具”的要求，
实现了四种互补的程序分析：

- `src/code_analysis.py`：用标准库 **`ast`** 对 requests 源码做静态分析（异常抛出点、异常继承体系、圈复杂度、公共 API，并映射到 16 类 bug 报告主题）；
- `src/libcst_analysis.py`：用 **`libcst`** 解析具体语法树（CST），提取公开函数/类/方法签名、docstring 与类型注解覆盖率、`__all__` 与再导出，并与 ast 结果逐项交叉校验；
- `src/symbolic_analysis.py`：用 **`z3-solver`** 对 `PreparedRequest.prepare_url` 的校验分支与 `utils.should_bypass_proxies` 的 `no_proxy` 匹配规则做符号建模与 SAT/UNSAT 证明；
- `src/dynamic_trace.py`：用 **`sys.settrace`** 聚合调用次数与异常事件，并用 **`pysnooper`** 对 `Session.request`、`PreparedRequest.prepare_url`、`Response.raise_for_status` 做逐行日志追踪，在本地回环 HTTP 服务上还原 4 个请求场景的调用链与异常传播。

## 1. 数据来源与口径

- 数据源：GitHub REST API，仓库 `psf/requests`（https://github.com/psf/requests）。
- 采集接口：`GET /repos/psf/requests/issues?state=all&sort=created&direction=asc&per_page=100&page=N`。
- 采集时间：2026-12-24；数据范围：2011-02-14 至 2026-12-19。
- 抓取结果：75 页共 7250 条记录，其中 **issue 4208 条**、Pull Request 3042 条（占 41.96%）。
- 清洗口径：`/issues` 接口会同时返回 PR，按原始记录是否含 `pull_request` 字段剔除 PR；
  同一编号去重后按编号升序保存。4208 条 issue 与 GitHub Search API
  `repo:psf/requests is:issue` 的 `total_count` 完全一致。
- 时间字段以 UTC 存储；星期/小时分布转换为 UTC+8 后统计。
- “关闭”只代表 issue 状态变为 closed（含 `completed` / `not_planned` / `duplicate`），不等同于已修复。

## 2. 目录结构

```
requests_bug_analysis/
├── README.md
├── requirements.txt
├── src/
│   ├── config.py            # 路径与常量（数据库 data/requests_issues.db、表 issues）
│   ├── collect.py           # GitHub API 采集：分页/并发/重试/限流等待/断点续传/代理前缀
│   ├── clean.py             # 解析时间、去重、剔除 PR、导出 CSV
│   ├── models.py            # 核心数据类 Issue（对应 issues 表）
│   ├── database.py          # SQLite 存储层：requests_issues.db / issues 表
│   ├── text_features.py     # 模板字段检测、主题关键词分类、版本号提取
│   ├── analyze.py           # 多维统计分析并输出 JSON/CSV
│   ├── code_analysis.py     # ast 源码静态分析：raise 点/异常继承/圈复杂度/主题映射
│   ├── libcst_analysis.py   # libcst 公共 API 面、__all__/再导出还原、与 ast 交叉校验
│   ├── symbolic_analysis.py # z3-solver 符号验证：prepare_url 路径与 no_proxy 匹配规则
│   ├── dynamic_trace.py     # sys.settrace + pysnooper 动态追踪：本地 4 个请求场景
│   ├── charts.py            # matplotlib 图表（架构图 + 12 张统计图 + 2 张程序分析图，共 15 张）
│   ├── pipeline.py          # 一键流水线：清洗→入库→统计→静态/符号/动态分析→图表
│   ├── docx_helpers.py      # Word 排版辅助（三线表、题注、目录域、页码域）
│   └── build_report.py      # 生成 Word 分析报告（6 章 16 表 15 图）
├── tests/                   # unittest 单元测试（48 项）
├── data/
│   ├── raw/requests_issues_raw.json.gz   # 75 页原始 API 响应合并包（7250 条，单文件）
│   ├── requests_issues.db            # SQLite 数据库（核心表 issues）
│   ├── requests_issues.csv    # 清洗后的 issue 明细（Excel 可直接打开）
│   └── results/
│       ├── analysis_results.json / *.csv   # 多维统计结果与 11 个明细 CSV
│       ├── code_analysis.json              # ast 静态分析
│       ├── libcst_analysis.json            # libcst 公共 API 与交叉校验
│       ├── symbolic_analysis.json          # z3 13 条性质验证
│       ├── dynamic_trace.json              # sys.settrace 聚合 + pysnooper 解析
│       └── pysnooper_logs/*.log            # 9 个逐行追踪日志
├── docs/
│   ├── figures/             # fig00_architecture.png ~ fig14_toolchain_analysis.png（共 15 张）
│   └── requests_bug报告规律分析报告.docx
```

SQLite 数据库文件为 `data/requests_issues.db`，核心表为 `issues`，对应实体类为 `Issue`。

## 3. 环境与运行

环境：Python 3.10+（实测 3.13），Windows / Linux / macOS 均可。

主要依赖：`requests>=2.31`、`matplotlib>=3.7`、`numpy>=1.24`、`python-docx>=1.0`、
`libcst>=1.4`、`pysnooper>=1.2`、`z3-solver>=4.13`（本次实测版本：requests 2.34.2、
libcst 1.10.0、pysnooper 1.2.3、z3-solver 5.5.0）。

```bash
pip install -r requirements.txt

# 1) 采集原始数据（已附带 data/raw 合并包，可跳过；重跑时自动跳过已存在的页）
#    如需重新生成合并包：python -m src.clean
python -m src.collect --workers 5
# 若所在网络无法直连 api.github.com，可走 URL 前缀代理（本项目数据即通过此方式采集）：
python -m src.collect --workers 5 --proxy-prefix https://gh-proxy.com/
# 也支持 GITHUB_TOKEN 环境变量或 --token 提高 API 配额

# 2) 清洗 → 入库 → 统计 → ast/libcst 静态分析 → z3 符号验证 → sys.settrace + pysnooper 动态追踪 → 图表
python -m src.pipeline

# 可单独运行各程序分析工具（均不访问外网）
python -m src.code_analysis       # ast 静态分析
python -m src.libcst_analysis     # libcst 公共 API 分析与交叉校验
python -m src.symbolic_analysis   # z3 符号验证（13 条性质）
python -m src.dynamic_trace       # sys.settrace + pysnooper（仅访问本机回环地址）

# 3) 运行单元测试
python -m unittest discover -s tests -v

# 4) 生成 Word 报告
python -m src.build_report
```

`data/raw` 已包含完整原始响应（75 页合并为 requests_issues_raw.json.gz），离线即可复现所有统计结果、程序分析结果与图表。
流水线全量运行约 30 秒，单元测试约 14 秒。

## 4. 分析维度

| 模块 | 内容 |
| --- | --- |
| 总体概况 | issue 与 PR 比例、开闭状态、state_reason、标签覆盖率、空正文比例 |
| 时间维度 | 年度/月度新增、季节性与 12 月移动平均、星期×小时热力分布 |
| 生命周期 | 关闭耗时分布（中位数/P90/分桶）、逐年关闭效率、未关闭 issue 存续时长 |
| 标签维度 | 标签频次、关闭率、标签与关闭耗时关系、共现组合、标签活跃度演化 |
| 文本维度 | 标题/正文长度、官方模板 5 字段覆盖率、16 类主题关键词、版本号提及 |
| 互动维度 | 评论量分布、零评论比例、提交者集中度、author_association 构成 |
| 对比分析 | 狭义 Bug 标签 issue 与其他 issue 的生命周期和质量差异 |
| 程序分析（ast） | 19 个文件 / 6385 行 / 52 个类 / 267 个函数 / 65 个 raise 点 / 81 个 except / 9 个警告点；异常→报告主题映射、圈复杂度 Top10 |
| 程序分析（libcst） | 73 个公开函数 / 51 个公开类 / 108 个公开方法；docstring 79.74%、注解 77.59%；`__all__` 25 项还原定义位置；7 项结构统计与 ast 完全一致 |
| 符号验证（z3） | `prepare_url` 8 条性质（路径可达 SAT / 互斥与穷尽 UNSAT）+ `no_proxy` 5 条性质（含 `*` 通配不生效、`.a.com` 与 `a.com` 等价），共 13/13 通过 |
| 程序分析（动态） | `sys.settrace` 追踪本地 4 个场景（200、404+raise_for_status、非法 URL、连接被拒）；`pysnooper` 逐行日志记录 3 个关键函数的调用/行/返回/异常事件 |

## 5. 主要结果速览（数据截至 2026-12-24）

- 4208 条 issue 中已关闭 4029 条（95.75%），仍开启 179 条（4.25%）。
- 年度新增在 2017 年达到峰值 432 条，2025 年降至 104 条；整体呈“早期高发—近年收敛”趋势。
- 关闭耗时中位数仅 0.55 天，56.24% 的 issue 在 1 天内关闭；但 P90 为 174.79 天，长尾明显。
- 仅 12.36% 的 issue 带标签，130 条带 `Bug` 标签；`Bug` 标签 issue 的关闭耗时中位数为
  54.47 天，远高于无该标签 issue 的 0.49 天。
- 17.04% 的 issue 完整填写了官方 Bug 模板至少 4 个字段，70.58% 未命中任何模板字段。
- 主题关键词 Top5：超时与连接（40.68%）、URL 与参数（39.59%）、响应对象（35.03%）、
  编码与解码（33.56%）、Cookie 与会话（30.42%）。
- 提交者高度分散：3304 位作者中 89.01% 只提交过 1 条；Top10 作者合计仅占 8.10%。
- 未关闭 issue 明显老化：54.19% 的 open issue 已超过 5 年。
- 静态分析（ast）：requests 2.34.2 源码 65 个 raise 点中 adapters（23）与 models（21）合计占 67.7%；
  URL 与参数（10 个 raise 点）、超时与连接（7 个）与报告热点最吻合；认证、文件上传、平台与环境、HTTP 方法
  四类主题没有专属异常抛出点。
- 公共 API（libcst）：解析 19 个文件、6385 行、73,239 个 CST 节点；`__all__` 25 项 = 9 个函数
  （8 个来自 api.py + sessions.session）+ 13 个类 + 1 个变量 codes + 2 个子模块（packages、utils）；
  docstring 覆盖率 79.74%、类型注解比例 77.59%；7 项结构统计及 raise 分布与 ast 完全一致。
- 符号验证（z3）：`prepare_url` 中 MissingSchema 只可能出现在不含冒号的裸域名上，且与
  InvalidURL(No host) 互斥、五条路径两两互斥且穷尽；`no_proxy='*'` 对任何不含 `*` 的非空主机名
  都不匹配（通配符不生效），`.example.com` 与 `example.com` 写法等价，相似域名不误放行；
  13 条性质全部验证通过。
- 动态追踪（sys.settrace + pysnooper）：4 个场景共 697 次 requests 内部调用、23 个异常事件；
  pysnooper 写出 9 个日志、192 个逐行事件与 4 个 exception 事件；MissingSchema@models.py:514 →
  sessions.py:635、HTTPError@models.py:1167、ConnectionError@sessions.py:651 的传播链与静态 raise 站点一一对应。

完整数字、图表与结论见 `docs/requests_bug报告规律分析报告.docx` 与 `data/results/` 下的 5 个 JSON。