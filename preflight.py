import importlib.metadata as meta
import json
import math
import os
import sys
from pathlib import Path

import sft_agent as s
import torch
from accelerate import init_empty_weights
from datasets import Dataset
from deepspeed.runtime.zero.config import DeepSpeedZeroConfig
from safetensors import safe_open

from train_full import SFTTrainer, install, lm_loss
from verify import check

assert not torch.cuda.is_available()
torch.manual_seed(42)
p = Path(os.environ["MODEL"])
tok = s.load_emu_tokenizer(os.environ["TOKEN"])
versions = {
    k: meta.version(k)
    for k in [
        "torch",
        "torchvision",
        "transformers",
        "trl",
        "accelerate",
        "deepspeed",
        "datasets",
        "bitsandbytes",
    ]
}
print(versions, flush=True)
zero = DeepSpeedZeroConfig(
    **json.loads(Path(__file__).with_name("zero3.json").read_text())["zero_optimization"]
)
assert zero.stage == 3
cfg = s.Emu3Config.from_pretrained(str(p))
with init_empty_weights():
    m = s.Emu3ForCausalLM(cfg)
params = {k: tuple(x.shape) for k, x in m.named_parameters()}
weights = {}
for shard in sorted(p.glob("model-*.safetensors")):
    with safe_open(str(shard), framework="pt", device="cpu") as f:
        for k in f.keys():
            sl = f.get_slice(k)
            assert sl.get_dtype() == "BF16" and k not in weights, k
            weights[k] = tuple(sl.get_shape())
assert params == weights and all(x.requires_grad for x in m.parameters())
n = sum(math.prod(x) for x in params.values())
print("meta", n, flush=True)
pilot = str(Path(os.environ["FA_PAYLOAD"]) / "pilot.jsonl")
rows = []
details = []
with open(pilot, encoding="utf-8") as f:
    for v in map(json.loads, f):
        details.append(check(v))
        if len(rows) < 2:
            rows.append({k: v[k] for k in ("input_ids", "labels", "attention_mask")})
assert len(details) == 32
coll = s.TokenizedSFTCollator(tok, pad_to_multiple_of=8)
batch = coll(rows)
assert torch.all(batch["labels"][batch["attention_mask"] == 0] == -100)
print("pilot", details[0], flush=True)
sys.argv = [
    "sft_agent.py",
    "--model-path",
    str(p),
    "--train-data",
    pilot,
    "--output-dir",
    "tmp/test",
    "--optim",
    "adamw_bnb_8bit",
    "--report-to",
    "none",
]
args = s.parse_args()
traincfg = s.build_sft_config(args, tok)
traincfg.max_seq_length = 32768
assert traincfg.dataset_kwargs["skip_prepare_dataset"]
tiny = s.Emu3Config(
    vocab_size=128,
    hidden_size=64,
    num_attention_heads=4,
    num_key_value_heads=2,
    head_dim=16,
    intermediate_size=128,
    num_hidden_layers=2,
    max_position_embeddings=128,
    bos_token_id=1,
    eos_token_id=2,
    pad_token_id=0,
    attention_dropout=0.0,
    use_cache=False,
)
tiny._attn_implementation = "eager"
model = s.Emu3ForCausalLM(tiny)
trainer = SFTTrainer(
    model=model,
    args=traincfg,
    tokenizer=tok,
    train_dataset=Dataset.from_list(rows),
    data_collator=coll,
)
assert len(trainer.train_dataset[0]["input_ids"]) == len(rows[0]["input_ids"])
x = torch.randint(1, 127, (1, 32))
y = x.clone()
y[:, :14] = -100
model.train()
with torch.no_grad():
    torch.manual_seed(10)
    ref = model(input_ids=x, labels=y).loss
    install(model)
    torch.manual_seed(10)
    test = model(input_ids=x, labels=y).loss
    torch.testing.assert_close(ref, test)
    torch.manual_seed(10)
    h = model.model(input_ids=x, use_cache=False, return_dict=True).last_hidden_state
    torch.testing.assert_close(ref, lm_loss(model.lm_head, h, y, chunk=5))
# Check gradients as well, without touching the real weights or an optimizer.
model.zero_grad(set_to_none=True)
torch.manual_seed(10)
loss = model(input_ids=x, labels=y).loss
loss.backward()
grad = model.lm_head.weight.grad.detach().clone()
assert torch.isfinite(grad).all() and grad.norm() > 0
model.zero_grad(set_to_none=True)
torch.manual_seed(10)
s.Emu3ForCausalLM.forward(model, input_ids=x, labels=y).loss.backward()
torch.testing.assert_close(grad, model.lm_head.weight.grad)
print("equivalent CE and head gradients", ref.item(), test.item())
from src.vision_tokenizer import build_vision_tokenizer

vq = build_vision_tokenizer(
    "ibq", str(Path(os.environ["FA_PAYLOAD"]) / "checkpoints/Emu3.5-VisionTokenizer"), device="cpu"
)
assert not vq.training

report = dict(
    gradient_check=True,
    vision_parameters=sum(v.numel() for v in vq.parameters()),
    versions=versions,
    parameters=n,
    zero_stage=int(zero.stage),
    shards=len(list(p.glob("model-*.safetensors"))),
    pilot_valid=len(details),
    pilot_first_length_supervised_ref_target=details[0],
    pilot_second_length_supervised_ref_target=details[1],
    trainer_constructed=True,
    cpu_toy_forward_ce=[ref.item(), test.item()],
    optimizer_steps=0,
)
if "--require-flash" in sys.orig_argv:
    import flash_attn
    import flash_attn_2_cuda  # noqa: F401

    report["versions"]["flash-attn"] = flash_attn.__version__
Path("reports/preflight.json").write_text(json.dumps(report, indent=2))
print("OK")
