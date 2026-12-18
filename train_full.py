"""Full-parameter Emu3.5 SFT using upstream trainer/config and loss-equivalent memory adjustments."""

import json
import os
import sys
import types
from pathlib import Path

import sft_agent as sft
import torch
import torch.distributed as dist
from datasets import load_dataset
from torch.utils.checkpoint import checkpoint
from transformers.integrations import is_deepspeed_zero3_enabled
from transformers.modeling_outputs import CausalLMOutputWithPast
from trl import SFTTrainer


def lm_loss(head, h, labels, chunk=512):
    # One device batch. All ranks must gather the same modules the same number of times.
    target = labels[:, 1:].reshape(-1)
    indices = target.ne(-100).nonzero().flatten()
    states = h[:, :-1].reshape(-1, h.shape[-1]).index_select(0, indices)
    gold = target.index_select(0, indices)
    n = gold.numel()
    if n == 0:
        raise ValueError("Empty supervision")
    limit = gold.new_tensor(n)
    if dist.is_initialized():
        dist.all_reduce(limit, op=dist.ReduceOp.MAX)

    def project(x, y):
        return torch.nn.functional.cross_entropy(head(x).float(), y, reduction="sum")

    total = h.new_zeros((), dtype=torch.float32)
    for i in range(0, int(limit), chunk):
        x, y = states[i : i + chunk], gold[i : i + chunk]
        if i >= n:
            x, y = states[:1], gold.new_full((1,), -100)
        total = total + checkpoint(project, x, y, use_reentrant=False, preserve_rng_state=False)
    return total / n


def forward(self, input_ids=None, attention_mask=None, labels=None, position_ids=None):
    h = self.model(
        input_ids=input_ids,
        attention_mask=attention_mask,
        position_ids=position_ids,
        use_cache=False,
        return_dict=True,
    ).last_hidden_state
    return CausalLMOutputWithPast(loss=lm_loss(self.lm_head, h, labels))


def install(model):
    model.forward = types.MethodType(forward, model)

    # Save boundary tensors in host memory while checkpointing the decoder layers.
    def ckpt(f, *args, **kwargs):
        with torch.autograd.graph.save_on_cpu(pin_memory=False):
            return checkpoint(f, *args, use_reentrant=False, **kwargs)

    model.model._gradient_checkpointing_func = ckpt
    model.model.gradient_checkpointing = True


def main():
    if os.environ.get("SFT_EXPLICIT") != "yes" or int(os.environ.get("WORLD_SIZE", "0")) != 8:
        sys.exit("Launch explicitly via scripts/train.sh on 8 assigned GPUs")
    args = sft.parse_args()
    assert not args.lora and args.bf16 and args.deepspeed and args.gradient_checkpointing
    sft.set_seed(args.seed)
    tok = sft.load_emu_tokenizer(args.tokenizer_path)
    cfg = sft.build_sft_config(args, tok)
    cfg.max_seq_length = args.max_seq_length
    assert is_deepspeed_zero3_enabled()
    cfg.gradient_checkpointing = (
        False  # installed on the decoder directly, avoid Trainer replacing ckpt
    )
    cfg.save_only_model = True
    cfg.save_safetensors = True
    cfg.save_strategy = type(cfg.save_strategy)("no")
    model = sft.load_emu_model(args)
    install(model)
    assert all(p.requires_grad for p in model.parameters())
    count = sum(getattr(p, "ds_numel", p.numel()) for p in model.parameters())
    print("trainable parameters", count, flush=True)
    assert count == 34103460864
    with cfg.main_process_first(desc="Load verified data"):
        data = load_dataset("json", data_files=args.train_data, split="train")
    trainer = SFTTrainer(
        model=model,
        args=cfg,
        train_dataset=data,
        tokenizer=tok,
        data_collator=sft.TokenizedSFTCollator(tok, pad_to_multiple_of=8),
    )
    assert model.model.gradient_checkpointing
    torch.cuda.reset_peak_memory_stats()
    outcome = trainer.train()
    peak = torch.cuda.max_memory_allocated() / 2**30
    print(f"rank={dist.get_rank()} peak_allocated_GiB={peak:.2f}", flush=True)
    if trainer.is_world_process_zero():
        Path(args.output_dir, "metrics.json").write_text(json.dumps(outcome.metrics, indent=2))
    if args.max_steps < 0:
        trainer.save_model(args.output_dir)
        if trainer.is_world_process_zero():
            tok.save_pretrained(args.output_dir)
            Path(args.output_dir, "args.json").write_text(json.dumps(vars(args), indent=2))


if __name__ == "__main__":
    main()
