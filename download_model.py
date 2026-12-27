import sys
from pathlib import Path

from typing import Optional

from huggingface_hub import hf_hub_download
from transformers import CLIPTokenizer

import torch
import open_clip
import onnxruntime as ort


def hf_download(destination: Path, repo_id: str, filenames: list[str]):
    destination.mkdir(parents=True, exist_ok=True)

    for name in filenames:
        hf_hub_download(
            repo_id=repo_id,
            filename=name,
            local_dir=destination
        )

    print(f"Model {repo_id} downloaded to {destination}/")

def download(
        destination: Path,
        model_path: Path,
        model_name: str,
        device: str = "cpu",
        clean_cache: bool = True
    ):
    clip_paths = {
        "pretrained_path": model_path,
        "onnx_model_path": destination / "clip_text.onnx",
        "onnx_model_data_path": destination / "clip_text.onnx.data",
        "onnx_model_shapes_path": destination / "clip_shapes.onnx",
        "quant_pre_model_path": destination / "clip_pre_quantized.onnx",
        "quant_model_path": destination / "clip_quantized.onnx",
        "optimized_model_path": destination / "clip_optimized.onnx",
        "preprocess_path": destination / "preprocess.onnx"
    }

    destination.mkdir(parents=True, exist_ok=True)


    print("Loading Clip...")

    class CLIPText(torch.nn.Module):
        def __init__(self, model):
            super().__init__()
            self.transformer = model.transformer
            self.positional_embedding = model.positional_embedding
            self.ln_final = model.ln_final
            self.text_projection = model.text_projection
            self.token_embedding = model.token_embedding
            self.text_pool_type = model.text_pool_type
            self.text_eos_id = model.text_eos_id
            self.register_buffer('attn_mask', model.attn_mask, persistent=False)

        def forward(self, text):
            cast_dtype = self.transformer.get_cast_dtype()

            x = self.token_embedding(text)  # [batch_size, n_ctx, d_model]

            x = x + self.positional_embedding.to(cast_dtype)
            x = self.transformer(x, attn_mask=self.attn_mask)
            x = self.ln_final(x)  # [batch_size, n_ctx, transformer.width]
            x = self.text_global_pool(x, text, self.text_pool_type, eos_token_id=getattr(self, "text_eos_id", None))
            if self.text_projection is not None:
                if isinstance(self.text_projection, torch.nn.Linear):
                    x = self.text_projection(x)
                else:
                    x = x @ self.text_projection

            return x

        def text_global_pool(
                self,
                x: torch.Tensor,
                text: Optional[torch.Tensor] = None,
                pool_type: str = 'argmax',
                eos_token_id: Optional[int] = None,
        ) -> torch.Tensor:
            if pool_type == 'first':
                pooled = x[:, 0]
            elif pool_type == 'last':
                pooled = x[:, -1]
            elif pool_type == 'argmax':
                # take features from the eot embedding (eot_token is the highest number in each sequence)
                assert text is not None
                pooled = x[torch.arange(x.shape[0], device=x.device), text.argmax(dim=-1)]
            elif pool_type == 'eos':
                # take features from tokenizer specific eos
                assert text is not None
                assert eos_token_id is not None
                idx = (text == eos_token_id).int().argmax(dim=-1)
                pooled = x[torch.arange(x.shape[0], device=x.device), idx]
            else:
                pooled = x

            return pooled

    clip_model, _, _ = open_clip.create_model_and_transforms(
        model_name,
        pretrained=str(clip_paths["pretrained_path"]),
        device=device
    )
    tokenizer: CLIPTokenizer = CLIPTokenizer.from_pretrained(destination)
    clip_text = CLIPText(clip_model)
    clip_text.eval()

    print(clip_text)


    print("Exporting model to onnx format...")

    #input_tensor = torch.ones((2, 3, 224, 224), dtype=torch.float32)
    tokens = tokenizer(["some dummy", "text", "and something"], return_tensors='pt', padding="max_length")
    # print("Tokens:")
    # print(tokens)
    #input_tensor = torch.tensor(tokens.get("input_ids"))
    input_tensor = tokens.get("input_ids")

    torch.onnx.export(clip_text,
                  (input_tensor,),
                  clip_paths["onnx_model_path"],
                  input_names = ['text'],
                  output_names = ['embeddings'],
                  dynamic_shapes=({0: torch.export.Dim.DYNAMIC},),
                  external_data=False
                  )


    print("Optimizing onnx model...")

    sess_options = ort.SessionOptions()

    # Set graph optimization level
    sess_options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_EXTENDED

    # To enable model serialization after graph optimization set this
    sess_options.optimized_model_filepath = str(clip_paths["optimized_model_path"])

    session = ort.InferenceSession(clip_paths["onnx_model_path"], sess_options)


    if clean_cache:
        print("Cleaning up...")
        clip_paths["pretrained_path"].unlink()

    clip_paths["onnx_model_data_path"].unlink(missing_ok=True)
    clip_paths["onnx_model_path"].unlink()


    #print(f"Model {clip_script_state["pretrained_path"]} quantized to {destination}/")
    #print(f"Model {clip_paths["pretrained_path"]} onnx exported to {destination}/")
    print(f"Model {clip_paths["pretrained_path"]} onnx optimized to {destination}/")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise ValueError("Destination is missing.")

    clip_destination = Path(sys.argv[1]) / "clip_model"
    clip_filename = "open_clip_model.safetensors"
    clip_model_name = "ViT-B-32"
    hf_download(
        clip_destination,
        f"laion/CLIP-{clip_model_name}-laion2B-s34B-b79K",
        [clip_filename, "tokenizer.json", "tokenizer_config.json", "special_tokens_map.json"]
    )

    clip_model_path = clip_destination / clip_filename
    download(clip_destination, clip_model_path, clip_model_name)
