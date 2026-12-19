# WISE 100 评测运行手册

[实验任务与具体设置](EXPERIMENT.md) · [默认参数](settings.json) · [100 题评分点](criteria.tsv) · [训练交接](../HANDOFF.md)

本目录独立评测 Emu3.5 Base 和项目的 SFT 权重。每份权重跑 100 题 × 5 组。生成和裁判分开运行，先冻结清单，之后每张最终图只盲评一次。这里提供的是评测代码和协议，尚无正式分数。

| 目的 | 从哪一步开始 | 所需资源 |
|---|---|---|
| 看题、审查评分点、跑通模拟流程 | 1、2 | Python 3.12，首次获取 WISE 公开数据需联网或拷入缓存 |
| 在新服务器生图 | 1 至 5 | Linux、GPU、完整官方代码、Base 或 SFT 权重、IBQ |
| 继续评分、汇总结果 | 4 至 6 | 已冻结清单与对应的运行目录，汇总无需 GPU 或凭据 |

## 1. 重建固定题单

以下命令使用 Bash。若已克隆项目，直接进入 `FA/evaluation`。后续命令都在这个目录执行。使用单独的 Python 环境，训练依赖不变。

```bash
git clone https://github.com/Jing-2237/FA.git
cd FA/evaluation
umask 077
python3.12 -m venv .eval
export EVAL_PY="$PWD/.eval/bin/python"
"$EVAL_PY" -m pip install -r requirements.txt
"$EVAL_PY" -m pip check
"$EVAL_PY" prepare.py
"$EVAL_PY" rubric.py
"$EVAL_PY" probe.py
"$EVAL_PY" -B -m unittest -v
```

`prepare.py` 只获取固定提交中的三个 WISE 原版 JSON，按 `criteria.tsv` 第一列选择题目。预期输出 `100 questions, 500 jobs, three SHA-256 checks passed`。所有生成物在本地。`probe.py` 不带参数仅检查配置，未填写凭据时显示 False 属正常情况。模拟用例会打印五组 55 分，这是测试输入的预期值。

离线服务器可先在联网机器上运行 `prepare.py`，把 `private/` 下的 `cultural_common_sense.json`、`spatio-temporal_reasoning.json` 和 `natural_science.json` 拷到目标机同名位置再执行。下载源与 SHA-256 见 [prepare.py](prepare.py)。

| 自动生成的文件 | 用途 |
|---|---|
| `private/legacy/questions.jsonl` | 原题、原始 ID 和种子 |
| `private/legacy/jobs.jsonl` | 五组任务。模型输入不含答案解释 |
| `private/legacy/judge_only.jsonl` | 仅供清单和裁判使用的原版解释 |
| `private/legacy/manifest.json` | 上游版本、各类题数和三个文件的指纹 |
| `review.html` | 可离线打开的审核页，逐题展示原题、解释、评分点及歧义提示 |

如需复核训练集重合情况，可额外执行下列命令。训练数据只在本机读取，核验结果写入 `private/legacy/overlap.local.json`。没有训练数据时跳过。

```bash
export FA_PAYLOAD="$(realpath ../../payload)"
"$EVAL_PY" prepare.py --train "$FA_PAYLOAD/dataset/AB.jsonl" \
  --index "$FA_PAYLOAD/dataset/index.csv"
```

## 2. 人工审核与冻结

1. 先确认 [settings.json](settings.json) 中的模型、参数和可选费率。需要调整时，调整后重新执行 `rubric.py`。使用全新目录开始不同版本的实验。
2. 在审核电脑的评测目录启动本机看板。运行 `"$EVAL_PY" review_server.py` 后，用浏览器打开 [本机看板](http://127.0.0.1:18761/)。请保持服务运行。Windows 上已安装 Python 3.12 和依赖时可用 `py -3.12 review_server.py`。服务只监听回环地址，草稿写到 `private/legacy/review-state.json`。避免多开标签页。出现冲突先下载进度备份再刷新。
3. 搜索框输入 `#577` 可定位原始题号，筛选按钮可限定类别或只看歧义题。核对英文原题、官方解释和评分点。中文译文、装饰插画和审核备注不传入模型。点击文字编辑，按回车新增评分点。核心与次要组内自动均分。展开“真实性与美观度”勾选适用项。可将有疑问的题标记“稍后复核”。
4. 点击“通过并继续”或按 Ctrl / ⌘ + Enter。修改已通过题目的评分项需要重新通过。随时可在“导出清单”中下载进度备份。全部 100 题通过后填写审核人代号，确认提交。本机服务生成 `reviewed.json` 并切换为只读。提交不启动推理或调用外部服务。
5. **离线备选**　也可单独复制 `review.html` 到本机打开。离线进度存在当前浏览器，和本机服务分开。更换浏览器或切换到本机服务前先下载进度备份，再点“导入进度”。离线完成审核后，手动将导出的 `reviewed.json` 放进评测目录。
6. 确认审核结束后执行下列命令一次。脚本核对 100 道题、原文、配置、审核标记和评分点。生成端会拒绝未审核或被改动的清单。

```bash
"$EVAL_PY" rubric.py --freeze reviewed.json
```

保留 `private/legacy/rubric.json`、`approved.json` 和原始导出件。必须在看到模型输出前完成审核。Base 与 SFT 复用同一份冻结文件。分机评测时连同 `private/legacy/` 整目录、同一提交和同一份设置一起迁移。不要重新审核两套。

## 3. 独立 GPU 推理环境

训练用 `payload/official` 只包含部分代码。推理需要完整 [EMU-Agentic-PostTrain](https://github.com/bubble65/EMU-Agentic-PostTrain/tree/c4a122136a2621070e58cec7ae4ce574f79b7381)。新机安装需要 Git、uv、Python 3.12、兼容 PyTorch 2.8 的 CUDA 驱动、Bash 和 flock。默认目录约定沿用训练手册。

```bash
export FA_PAYLOAD="$(realpath ../../payload)"
export EMU_OFFICIAL="$PWD/private/official"
export GPU_PY="$PWD/.gpu/bin/python"
bash setup.sh
```

`setup.sh` 克隆完整仓库、固定上游版本、按 `requirements-gpu.txt` 建立独立环境、应用上游 vLLM 补丁，并在隐藏 GPU 后检查导入、特殊 Token 和 100 题模板。它拒绝对既有 `.gpu` 重复打补丁。若已有相同提交与已打补丁的 vLLM 0.11.0 推理环境，可让 `EMU_OFFICIAL` 和 `GPU_PY` 分别指向它们，直接运行 `bash gpu.sh --check`。不要将 `GPU_PY` 指向训练环境。

默认读取 `$FA_PAYLOAD/checkpoints/Emu3.5` 和 `$FA_PAYLOAD/checkpoints/Emu3.5-VisionTokenizer`。实际运行前确认检查点、分片索引、可用 GPU 和主机内存。GPU 数量由显式分配的 `CUDA_VISIBLE_DEVICES` 决定。CPU 预检通过不能证明 GPU 显存足够。

## 4. 配置外部服务

公开代码只读环境变量。仓库未附服务地址、密钥、代理或私人配置。通过服务器的密钥管理器注入所需变量，不要把值写入脚本或命令历史。

| 变量 | 格式与使用范围 |
|---|---|
| `SERPER_API_KEY` | Serper 凭据。A1、A2、P 生成及独立联网核实使用 |
| `SERPER_URL`、`SERPER_IMAGES_URL` | 分别为文字、图片搜索的完整 HTTPS POST 端点。传入 q 和 num，读取 organic 或 images |
| `PAGE_READER_URL` | 网页转文本 HTTPS 前缀，脚本在末尾拼接斜杠和完整来源 URL。A1、P 使用 |
| `READER_URL`、`READER_API_KEY` | 支持 Chat Completions 的完整 HTTPS 端点与凭据，用于网页或片段总结 |
| `JUDGE_URL`、`JUDGE_API_KEY` | 支持多图、JSON 输出的完整 HTTPS Chat Completions 端点与凭据，评分进程独立使用 |

不得在地址中放入用户名、查询参数、密钥或片段。搜索请求、公开来源页、评分图和文本会发往对应服务。只有取得访问授权后再运行真实调用。S 与 F 的生图阶段无需外部服务。A2 仅在生成时禁用 GPT 总结，之后仍需独立裁判。费率缺失时估算费用留空。

```bash
"$EVAL_PY" probe.py
# 下一条会调用裁判一次，用随机四格色块检查模型路由、读图和 JSON
"$EVAL_PY" probe.py --live-judge
```

## 5. 先跑一题，再续跑整组

协议 `wise100-v4` 采用[官方验证命令](https://github.com/bubble65/EMU-Agentic-PostTrain/blob/c4a122136a2621070e58cec7ae4ce574f79b7381/Agentic_Image_Gen/README_rollout_validation.md)的轮次和工具默认参数。A1、A2 最多 5 轮自主决策，第 6 轮强制绘图。单轮可批量查询，每条图片查询最多回传一张图，跨轮复用 URL 编号。P 保留原题固定预检索。详见[检索与上下文](EXPERIMENT.md#检索与上下文)。

原有评分清单和审核进度继续有效。新协议使用独立检索缓存，生成和评分应使用新运行目录。旧推理环境需按当前 `requirements-gpu.txt` 补齐 qwen-agent 和 python-dateutil 等依赖。`bash gpu.sh --check` 会在禁用 GPU 的情况下调用上游代码，用模拟结果检查提示词、Serper 参数及筛选规则。该检查不发送真实搜索请求。

以下命令会使用 GPU 和付费服务。重连后恢复 `EVAL_PY`、`GPU_PY`、`EMU_OFFICIAL`、`FA_PAYLOAD` 和所需服务变量。首次测试用第 10 题。它属于正式题集，验证工程链路时保留原输出，不得根据成绩修改提示词或挑图。

```bash
# 仅当实际分配到 0 和 1 时使用此示例
export CUDA_VISIBLE_DEVICES=0,1
unset EMU_MODEL_PATH
bash gpu.sh --live --run base --id 10 --limit 5
"$EVAL_PY" judge.py --live --run base --kind all --id 10 --all-pending
"$EVAL_PY" report.py --run base
```

确认五组有记录，能区分未搜索、有效搜索、兜底和缺图。先核对 JSON 结构和故障日志，不以分数决定是否重试。`--limit` 只限制这次新增的任务数或裁判记录数，不是费用上限。`--modes S F` 可只跑两组无检索生成。下列函数可在同一 Bash 会话中继续两份权重的实验。

```bash
evaluate_checkpoint() {
    local run="$1"
    bash gpu.sh --live --run "$run" --limit 500 || return 1
    "$EVAL_PY" judge.py --live --run "$run" --kind image --limit 500 || return 1
    "$EVAL_PY" judge.py --live --run "$run" --kind agent --limit 200 || return 1
    "$EVAL_PY" judge.py --live --run "$run" --kind returns --all-pending || return 1
    "$EVAL_PY" report.py --run "$run"
}

unset EMU_MODEL_PATH
evaluate_checkpoint base
```

SFT 权重合并并独立加载验证后再执行下面的命令。选定一个导出目录，整轮不得覆盖其中的文件。

```bash
read -rp '合并后 SFT 权重的绝对路径 > ' EMU_MODEL_PATH
export EMU_MODEL_PATH
test -s "$EMU_MODEL_PATH/model.safetensors.index.json" && evaluate_checkpoint sft
"$EVAL_PY" report.py --run base --compare sft
```

## 6. 验收、恢复与交付

结果位于 `runs/legacy/<运行名>/`。题目目录按 `题号/模式/` 划分。至少保留 `protocol.json`、`weights.json`、成图、视觉码、`result.json`、裁判回复、独立核实证据、`private/search/` 和 `private/independent/`。报告不发起联网请求。

| 交付物 | 验收条件 |
|---|---|
| `pending.json` | 正式交付前应为空列表。故障、缺图和未评分须分别核查 |
| `summary.csv`、`per_question.csv` | 每份权重 5 个 Overall 行，各 100 个已计分任务。逐题表共 500 行 |
| `agents.csv`、`returns.csv` | 每份权重 2 行自主行为、4 行返回质量。核对完成数与预期数 |
| `review.csv`、`unknown_facts.json` | 按抽检表匿名复核图片，人工检查无法核实的事实 |
| `costs.csv` | 调用次数、用量及可选估算。与服务商账单核对 |
| `paired.csv` | 写入命令中最后一份运行目录。两组对齐后包含 16 项配对差及置信区间 |

**恢复规则**

- 生图按已完成的 `result.json` 跳过。没有结果且存在 `infra.json` 时先排查网络、运行时或显存，修复后续跑同一运行名。已发出的检索和总结有可能再次计费。
- 图片裁判先独占创建 `image.started`，再保存 `image.reply` 和最终 `image.json`。已有有效结果直接复用。有回复时只重新解析。只有 started 时先核对服务商记录，程序不会盲目重发。勿为提高成绩更换运行名。
- 单图、轨迹和返回质量的记录独立。若回复结构不合格，保留原文并核查，不把裁判异常算成模型错误。`protocol changed` 表示配置、冻结清单、事实库或代码发生变化，恢复原版本继续。每个目录同一时间只运行一个生成进程和一个评分进程。
- 生成目录、浏览器审核文件、真实地址与日志均不纳入 Git。交付时对照[实验设计](EXPERIMENT.md)报告所用提交、权重、题库版本、裁判实际返回的模型名和失败分母。
