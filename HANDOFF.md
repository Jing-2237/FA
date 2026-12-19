# Emu3.5 训练交接

## 1. 交付边界

| 项目 | 状态 |
|---|---|
| 任务 | 根据用户问题预测工具调用、绘图描述和目标图视觉 Token |
| 上游版本 | `EMU-Agentic-PostTrain` 提交 `c4a122136a2621070e58cec7ae4ce574f79b7381`，训练所需源码保存在私有目录 |
| 数据 | `candidate_7108`，A 级 4,490 条、B 级 2,618 条，6,453 个不同问题 |
| 已通过 | 私有文件校验、目标图哈希、引用解析、主模型权重结构、IBQ 加载、历史 32 条样本、微型模型损失与输出层梯度比对、1 条真实 CPU 编码 |
| 未验证 | 全量视觉编码、8 卡反向传播与通信、峰值内存、优化器更新、ZeRO-3 权重合并及新权重加载 |
| 恢复点 | 当前只有 Base 权重。无已训练权重、优化器状态或可续训检查点 |

训练直接使用清洗轨迹中已有的文本检索结果与本地参考图。联网检索及评分仅用于独立评测。仓库不含凭据、代理配置、运行记录或训练样本。不要将原机用户目录、隐藏配置目录或整个实验工作区同步到新机。

## 2. 复制私有输入

源端交接目录名为 `FA-migration-20261218/payload/`，完整源路径由项目负责人私下提供。只复制这个子目录。合计约 **76.2 GiB**，含 22,551 个清单条目和清单文件本身，无符号链接。目标端应使用有权限访问数据和模型的私有存储。

以下命令在**新服务器**上执行。使用有权访问原机的 SSH 别名，原机 SSH 私钥留在受信任的设备上。如果新机无法直接登录原机，可经受信任的中转机分两次执行 rsync。

```bash
umask 077
export PROJECT="$HOME/emu-training"
mkdir -p "$PROJECT/payload"
cd "$PROJECT"
git clone https://github.com/Jing-2237/FA.git FA
read -rp '原机 SSH 别名 > ' SOURCE_HOST
read -rp '原机 payload 绝对路径 > ' SOURCE_DIR
rsync -a --no-owner --no-group --partial --info=progress2 \
  "$SOURCE_HOST:${SOURCE_DIR%/}/" "$PROJECT/payload/"
cd "$PROJECT/FA"
bash scripts/check_payload.sh
```

断线后重跑相同 rsync 命令。保留源目录末尾的斜杠。若发生哈希不符，用相同参数增加 `--checksum` 重传，再校验。不要自行更新清单以跳过校验。

| 私有输入 | 内容 |
|---|---|
| `dataset/AB.jsonl`、`dataset/index.csv`、`dataset/SHA256SUMS` | 合并轨迹、原始行号、问题哈希、预计长度与监督数、目标图文件名和哈希 |
| `media/refs/<前两位>/<文件名>` | 15,384 张不同参考图，保留无扩展名的原始文件名 |
| `media/targets/` | 7,108 张目标图，按索引文件名定位 |
| `official/` | 指定提交的 SFT、模型定义、分词器、视觉编解码代码和版本文件 |
| `checkpoints/Emu3.5/` | 15 个 BF16 分片、索引及配置 |
| `checkpoints/Emu3.5-VisionTokenizer/` | 官方 IBQ 使用的 config.yaml 和 model.ckpt |
| `pilot.jsonl` | 原机历史 32 条已编码样本，仅用于预检 |
| `wheels/` | 适配 CPython 3.12、PyTorch 2.8、CUDA 12 的 FlashAttention 2.8.3 wheel |

清单文件的 SHA-256 为 `7d1f89040799fa55cdc3c44cd5e15d34f1005295ed794dc35efac9c9a4821d0a`。脚本先验证清单再验证所有文件。仅从可信来源取得模型和上游代码，加载分词器时会执行其中的 Python 文件。

原数据的参考图分散在多个清洗和补图目录。导出工具 `scripts/export_dataset.py` 将同一行内的检索返回和绘图引用同步改成相对路径，目标图仍按 basename 解析。迁移版 AB 的 SHA-256 为 `79b2831b6fb16a6c3dcab4b5d1d412e5f3a4f15bf4915dca0935a60ef6ab0c4e`。此工具仅用于原机重建数据部分，需要原始清单以及全部原始图片，可在新空目录运行 `python3.12 scripts/export_dataset.py --source "$CANDIDATE" --images "$TARGETS" --root "$EMPTY_DIR"`。日常迁移直接使用已验证的 payload。

## 3. 硬件与环境

- Linux x86_64、Python 3.12、Bash、uv、Git、rsync、GNU coreutils、flock。检查 `nvidia-smi` 和 CUDA 12.8 对应的驱动兼容性。训练配置面向单机 8 张支持 BF16 的 80 GiB 级或更大 GPU。未做多机适配。
- 建议新机至少预留 350 GiB 磁盘用于输入、安装缓存、编码与输出。启动训练时输出分区可用空间需大于 180 GiB，主机 MemAvailable 需大于 300 GiB。两项均为保守入口检查，实际峰值待测。容器还需单独确认内存配额与共享内存。
- `requirements.txt` 固定 87 个包。核心版本为 PyTorch 2.8.0、Transformers 4.55.2、TRL 0.9.6、Accelerate 1.10.1、DeepSpeed 0.17.6、bitsandbytes 0.48.2、datasets 3.6.0。FlashAttention 从私有目录校验安装。其余 Python 依赖需要可访问的软件源或已填充的 uv 缓存。
- 默认目录与 README 一致。使用其他磁盘时，在所有命令前将 `FA_PAYLOAD`、`FA_WORK` 和 `FA_VENV` 分别导出为输入、输出和环境的绝对路径。工作目录需独占。不要跨数据版本复用工作目录。

```bash
cd "$PROJECT/FA"
python3.12 --version
uv --version
nvidia-smi
df -h .
free -h
bash scripts/setup.sh
bash scripts/check.sh
python3.12 -B -m unittest discover -s tests -v
```

`setup.sh` 可重复执行，在新环境中安装依赖并检查冲突。`check.sh` 对子进程隐藏 GPU，不执行优化器更新。预检报告位于 `work/reports/audit.json` 和 `work/reports/preflight.json`，日志位于 `work/logs/preflight.log`。在默认路径下可用 `cat ../work/reports/preflight.json` 查看。

**验收值**　主模型 34,103,460,864 个参数，15 个分片。IBQ 455,336,963 个参数。32 条历史样本通过。微型模型的两次交叉熵应近似相等，原机实测均为 4.8836517。输出层梯度一致，优化器步数为 0。此检查不会把整个 34B 模型载入显存。

## 4. 全量视觉编码

首次执行先确认 GPU 已分配给本任务。命令使用当前机器 `nvidia-smi` 的索引，脚本会解析为 UUID。不要越过调度器分配范围。编码每张卡要求至少 40,000 MiB 空闲显存，利用率不超过 10%。

```bash
# 选一项。单卡与多卡都遍历全部 7108 条。
bash scripts/encode.sh 0,1,2,3,4,5,6,7
# bash scripts/encode.sh 0
```

编码入口切换到 payload 根目录，使用官方 `convert_v2.py`，面积目标 1,048,576，最大序列长度 32,768。冻结 IBQ，每张图转换为词表中的视觉码。问题、工具返回和参考图为上下文，标签为 -100。助手工具调用、绘图描述和最终图片为监督目标。参考图标签屏蔽仍允许模型关注参考图。

- 编码前估算总计 130,245,209 个 Token，监督 32,946,878 个。中位长度 18,980，P95 为 27,779，最长 32,726，仅比上限少 42。原机重新编码第 13 条得到 6,939 个 Token，其中 4,566 个监督位置，含 4,070 个目标视觉码。该条无参考图。
- 日志为 `work/logs/vq-卡数-分片号.log`。状态见 `work/data/vq-卡数/*.progress.json`。中断后用相同卡数重跑。校验成功的完整分片可复用，未完成分片从头编码。改变卡数会另建目录。
- 官方超长策略为 skip。任何缺行都会让外层脚本失败。合并时再检查行号顺序、问题哈希、总长度、监督数、视觉掩码、结束符及分片尾部。出现错误先查看对应分片日志，禁止手动截断、补空行或将失败记录直接移出索引。
- 合并成功后，`work/data/` 下生成 `.ids`、`.jsonl` 和 `.sha256`。行号从 1 开始。验证集按规范化问题分组，按带种子 42 的哈希排序选取约 2% 的问题，避免同题跨集合。

| 名称 | 行数 | 用途 |
|---|---:|---|
| train | 6,970 | 默认训练，6,324 个问题 |
| dev | 138 | 留出 129 个问题，需单独评测 |
| all | 7,108 | 已有独立外部评测集时可用。此时 dev 属于训练数据 |
| longest | 64 | 训练集中预计最长的 64 条，仅做一次优化步的压力测试 |

## 训练验收

**下列命令会实际更新主模型参数。** 先在已分配的 8 卡上逐项验收。每次任务从相同 Base 权重重新初始化，两次单步检查都不保存权重，不影响正式训练。

```bash
export FA_GPUS=0,1,2,3,4,5,6,7
bash scripts/train.sh one-step train
# 确认上一条成功后再执行
bash scripts/train.sh one-step longest
```

检查每次 `work/outputs/<模式>-<划分>-<时间>/job.log` 和 `metrics.json`。要求 8 个 rank 均完成，参数数为 34,103,460,864，loss 和 grad_norm 为有限数，梯度非零，检查每卡 peak_allocated_GiB、主机内存、NCCL 和优化器异常。还应使用 nvidia-smi 观察包含通信缓存的进程峰值。若压测失败，不要直接跑整轮。

```bash
# 两种方案只选一个。默认留出验证集。
bash scripts/train.sh full train
# 已有外部评测集且明确要使用所有轨迹时
# bash scripts/train.sh full all
```

全参数指全部主模型参数可训练，独立 IBQ 冻结。与是否使用 all 数据集分别控制。BF16、TF32、FlashAttention 2、每卡 1 条、累积 8 次、全局批量 64、学习率 1e-5、1 轮。训练脚本不自动运行 dev 评测。最终目录应有模型配置、safetensors 权重及分片索引、分词器和训练参数。正式切换评测前检查分片齐全，在独立进程加载并做固定题试生成。

**保存限制**　目前只在完整一轮结束后保存合并模型，单步不保存。无中间检查点和优化器断点恢复。任务被抢占时需要重跑。不要把本实现用于需要随时抢占恢复的作业，除非先实现并验证恢复逻辑。

## 5. 实现差异与排错

上游 `SFT/sft.sh` 默认 ZeRO-2 与常规 AdamW。这里先构造 DeepSpeed 配置再加载模型，使用 ZeRO-3、8 位 AdamW、解码层梯度检查点与 CPU 激活卸载。8 位仅用于优化器状态。损失只在有效监督位置分块计算，每块最多 512 个位置。所有 rank 同步块数，空块以忽略标签补齐，避免集合通信次序不一致。原机只验证过微型模型数值，未证明正式分布式收敛或内存足够。

| 现象 | 处理 |
|---|---|
| 找不到 REVISION、文件摘要错误 | 查看 FA_PAYLOAD 指向的根目录，确认没有多套一层 payload，重新同步后再验清单 |
| wheel 导入报 undefined symbol | 核对 Python 3.12、Torch 2.8、CUDA 构建和 C++ ABI，换新环境执行 setup.sh |
| 找不到参考图或提示联网 | 从 encode.sh 进入，检查 media/refs、工作目录和 AB 摘要。不可只复制目标图 |
| 校验报行号 i | 对应 0 起分片号为 (i−1) mod 卡数。检查该分片日志与原索引，仅隔离受损分片后重跑 |
| 卡忙或内存检查未通过 | 重新申请空闲资源。默认训练门槛每卡 78,000 MiB。FA_MIN_FREE_MIB 仅控制启动检查，不改变实际用量 |
| 显存溢出或主机 OOM | 先查看最长样本、峰值与主机内存，检查 FlashAttention、ZeRO-3 是否实际启用。每卡批量已是 1，减小梯度累积通常无法降低单条峰值 |
| 8 位优化器或通信报错 | 保存首次异常和各 rank 日志。确认驱动、bitsandbytes、NCCL、GPU 拓扑与可见设备。切换优化器前重新估算显存并重做两次单步验收 |
| 无法获得任务锁 | 同一工作目录仅允许一个写入任务。等待持锁进程结束，避免多个任务交叉覆盖分片 |

## 6. 后续评测

按[评测运行手册](evaluation/README.md)在单独的推理环境中加载 Base 和合并后的 SFT 权重。训练时的 138 条 dev 只用于内部验证。独立评测采用 WISE 原版 100 题，固定题目、种子和图像采样参数，运行 S、F、A1、A2、P。先完成人工审核并冻结清单，再用同一套标准评两份权重。具体比较和异常处理见[评测实验设计](evaluation/EXPERIMENT.md)。
