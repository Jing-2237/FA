# FA · Emu3.5 全参数微调

单机 8 卡，34,103,460,864 个主模型参数，冻结 IBQ。数据为 7,108 条已清洗的图文工具轨迹。

**当前进度**　已完成私有数据迁移打包、CPU 预检和单条真实视觉编码。下一步在新机器执行全量编码、单步测试和最长样本压力测试。尚未启动正式训练。

[新服务器交接手册](HANDOFF.md) 包含迁移、验收、训练和排错步骤。仓库仅含训练代码。数据、图片、上游快照、权重和 FlashAttention 安装包通过私有目录 `payload/` 单独传输。训练无需配置联网搜索服务。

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
