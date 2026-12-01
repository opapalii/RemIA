"""Inferencia MiniLM ONNX con media enmascarada y un hilo de CPU."""
import json
import os
from pathlib import Path
import sys


def cargar(ruta):
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer

    tokenizador = Tokenizer.from_file(str(ruta / "tokenizer.json"))
    tokenizador.enable_truncation(max_length=192)
    tokenizador.enable_padding(pad_id=tokenizador.token_to_id("<pad>"), pad_token="<pad>")
    opciones = ort.SessionOptions()
    opciones.intra_op_num_threads = 1
    opciones.inter_op_num_threads = 1
    opciones.enable_cpu_mem_arena = False
    sesion = ort.InferenceSession(str(ruta / "model_quint8_avx2.onnx"), opciones,
                                 providers=["CPUExecutionProvider"])
    entradas = {entrada.name for entrada in sesion.get_inputs()}

    def codificar(textos):
        tokens = tokenizador.encode_batch(textos)
        mascara = np.asarray([t.attention_mask for t in tokens], dtype=np.int64)
        candidatos = {
            "input_ids": np.asarray([t.ids for t in tokens], dtype=np.int64),
            "attention_mask": mascara,
            "token_type_ids": np.asarray([t.type_ids for t in tokens], dtype=np.int64),
        }
        ocultos = sesion.run(None, {k: candidatos[k] for k in entradas})[0]
        return ((ocultos * mascara[..., None]).sum(axis=1) / mascara.sum(axis=1)[:, None]).tolist()

    return codificar


def main():
    try:
        codificar = cargar(Path(sys.argv[1]))
    except Exception as error:
        print(json.dumps({"error": str(error)}), flush=True)
        return
    for linea in sys.stdin.buffer:
        try:
            print(json.dumps({"vectores": codificar(json.loads(linea))}, allow_nan=False), flush=True)
        except Exception as error:
            print(json.dumps({"error": str(error)}), flush=True)


if __name__ == "__main__":
    main()
