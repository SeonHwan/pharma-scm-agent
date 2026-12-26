import json
import sys
from pathlib import Path


def peft_key(name):
    module, side = name.rsplit(".", 1)
    return f"base_model.model.{module}.lora_{side[-1].upper()}.weight"


def peft_config(mlx_config, modules):
    rank, scale = mlx_config["lora_parameters"]["rank"], mlx_config["lora_parameters"]["scale"]
    return {"peft_type": "LORA", "task_type": "CAUSAL_LM", "base_model_name_or_path": mlx_config["model"],
            "r": rank, "lora_alpha": scale * rank, "bias": "none",
            "target_modules": sorted({m.rsplit(".", 1)[-1] for m in modules})}


def main():
    import mlx.core as mx

    src = Path(sys.argv[1])
    out = src.with_name(src.name + "_peft")
    mlx_config = json.loads((src / "adapter_config.json").read_text())
    weights = mx.load(str(src / "adapters.safetensors"))
    out.mkdir(parents=True, exist_ok=True)
    mx.save_safetensors(str(out / "adapter_model.safetensors"),
                        {peft_key(k): v.T
                         for k, v in weights.items()})
    config = peft_config(mlx_config, [k.rsplit(".", 1)[0] for k in weights])
    (out / "adapter_config.json").write_text(json.dumps(config, indent=2))
    print(f"{len(weights)}개 텐서 -> {out}  r={config['r']} alpha={config['lora_alpha']} "
          f"{config['target_modules']}")


if __name__ == "__main__":
    main()
