# FA · Emu3.5 全参数微调与 ToolArtist 评测

[**WISE 同题生图对比**](https://jing-2237.github.io/FA/wise/) · [评测指标与实验结果](docs/metrics.md)

34,103,460,864 个主模型参数，冻结 IBQ。数据为 7,108 条已清洗的图文工具轨迹。

[轨迹网页](https://jing-2237.github.io/FA/) · [文字分析](docs/analysis.md) · [六条完整双语样本](https://jing-2237.github.io/FA/#cases) · [7,108 条发布版原文](https://jing-2237.github.io/FA/#browse)

**2026 年 12 月 21 日实验快照**　已完成四轮全参数微调，共 436 个更新步。评测表收录 Base 至 Epoch 3 的完整结果，Epoch 4 留待补齐。对比页展示 15 道题的 300 张生成图预览及对应轨迹。

[训练交接手册](HANDOFF.md) 包含迁移、验收、训练和排错步骤。数据、图片、上游快照、权重和 FlashAttention 安装包通过私有目录 `payload/` 单独传输。训练无需配置联网搜索服务。

## 独立评测

[评测入口与运行步骤](evaluation/README.md) · [任务、五组设置与评分细则](evaluation/EXPERIMENT.md)

用相同的 100 道 WISE 原版题和配对种子，分别测 Base 与 SFT。每份权重运行 S 直接生图、F 自改写、A1 自主检索加总结、A2 自主检索不总结、P 原题预检索五组，共 500 个任务。每张最终图只盲评一次。工具返回质量和搜索决策另行评分。

评测源码和配置独立放在 `evaluation/`。只做清单审核和模拟测试无需 GPU、训练数据或密钥。GPU 推理使用独立虚拟环境，避免改动训练依赖。

## 训练环境

```text
项目父目录/
├── FA/          本仓库
├── payload/     原服务器提供的只读输入
├── env/         新服务器独立安装的 Python 环境
└── work/        本机生成的编码分片、日志、报告与模型
```

在 `FA/` 内运行。以下命令不会训练模型。

```bash
bash scripts/check_payload.sh
bash scripts/setup.sh
bash scripts/check.sh
python3.12 -B -m unittest discover -s tests -v
```

仅有代码时，最后一条命令可以独立运行。完整 GPU 启动条件见[训练验收](HANDOFF.md#训练验收)。
